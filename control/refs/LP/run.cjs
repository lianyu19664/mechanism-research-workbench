'use strict'
const [family, input, output] = process.argv.slice(2)
if (family !== 'LP' || process.env.GITHUB_ACTIONS !== 'true') throw Error('remote LP reference only')

const assert = require('node:assert/strict')
const crypto = require('node:crypto')
const fs = require('node:fs')
const path = require('node:path')
const solc = require('solc')
const { VM } = require('@ethereumjs/vm')
const { Common, Chain, Hardfork } = require('@ethereumjs/common')
const { Block } = require('@ethereumjs/block')
const { Address, bytesToHex, hexToBytes } = require('@ethereumjs/util')
const { Interface } = require('ethers')
const manifest = require('./sources.json')

const sha = data => crypto.createHash('sha256').update(data).digest('hex')
function read(name, digest, size) {
  const data = fs.readFileSync(path.join(__dirname, name))
  if (size !== undefined) assert.equal(data.length, size, name)
  assert.equal(sha(data), digest, name)
  return data.toString('utf8')
}

function compile() {
  assert.match(solc.version(), /^0\.7\.6\+/)
  const code = read('LPFixture.sol', manifest.fixture_sha256)
  const abi = JSON.parse(read('LPJoint.abi.json', manifest.abi_sha256))
  const files = {}
  const deps = new Map()
  for (const entry of manifest.files) {
    assert.match(entry.path, /^lp\/[A-Za-z0-9]+\.sol$/)
    assert.ok(!deps.has(entry.path))
    deps.set(entry.path, read(entry.path, entry.raw_sha256, entry.bytes))
  }
  assert.equal(deps.size, 7)
  const source = {
    language: 'Solidity',
    sources: { 'LPFixture.sol': { content: code } },
    settings: {
      optimizer: { enabled: true, runs: 200 },
      evmVersion: 'istanbul',
      outputSelection: { '*': { '*': ['abi', 'evm.bytecode.object', 'evm.deployedBytecode.object'] } }
    }
  }
  const compiled = JSON.parse(solc.compile(JSON.stringify(source), {
    import(name) {
      if (!deps.has(name)) return { error: 'unexpected LP import ' + name }
      const contents = deps.get(name)
      files[name] = sha(contents)
      return { contents }
    }
  }))
  for (const e of compiled.errors || []) if (e.severity === 'error') throw Error(e.formattedMessage)
  assert.deepEqual(Object.keys(files).sort(), [...deps.keys()].sort())
  const fixture = compiled.contracts['LPFixture.sol'].LPJoint
  assert.deepEqual(fixture.abi, abi)
  return { fixture, files, source: sha(code) }
}

async function main() {
  const { fixture, files, source } = compile()
  const common = new Common({ chain: Chain.Mainnet, hardfork: Hardfork.Shanghai })
  const vm = await VM.create({ common })
  const caller = Address.fromString('0x0000000000000000000000000000000000001003')
  const block = Block.fromBlockData({
    header: { timestamp: 1700000000n, number: 17200000n, gasLimit: 30000000n }
  }, { common })
  const iface = new Interface(fixture.abi)
  const init = fixture.evm.bytecode.object
  const programs = { LPJoint: sha(init) }

  async function invoke(to, data) {
    const args = { caller, origin: caller, block, data: hexToBytes(data), gasLimit: 18000000n, value: 0n }
    if (to) args.to = to
    const result = await vm.evm.runCall(args)
    const u = result.execResult
    if (u.exceptionError) throw Error('LP reference ' + u.exceptionError.error + ' ' + data.slice(0,10))
    assert.equal((u.logs || []).length, 0)
    const op = {
      who: caller.toString(), t: 0, to: to ? to.toString() : 'CREATE', data,
      ok: true, ret: bytesToHex(u.returnValue), logs: [], gas: String(u.executionGasUsed)
    }
    return { address: result.createdAddress, op }
  }

  const deployment = await invoke(null, '0x' + init)
  assert.ok(deployment.address)
  assert.equal(deployment.op.ret, '0x' + fixture.evm.deployedBytecode.object)
  const setup = [deployment.op]
  const raw = []
  const rows = JSON.parse(fs.readFileSync(input, 'utf8'))
  for (const row of rows) {
    assert.ok(Array.isArray(row) && row.length === 2 && row.every(v => Number.isSafeInteger(v) && v >= 0))
    const data = iface.encodeFunctionData('measure', row)
    await vm.stateManager.checkpoint()
    try {
      const { op } = await invoke(deployment.address, data)
      assert.equal(op.ret.length, 2 + 6 * 64)
      const words = iface.decodeFunctionResult('measure', op.ret)
      assert.equal(words.length, 6)
      const result = Array.from(words, word => {
        assert.ok(word >= 0n && word <= BigInt(Number.MAX_SAFE_INTEGER))
        return Number(word)
      })
      const edges=[]
      if(row[0]>=1 && row[0]<=4 && row[1]<16) {
        const path=[2,row[0],1+Math.floor(row[1]/4),1+row[1]%4,2]
        for(let i=1;i<5;i++)
          edges.push((await invoke(deployment.address,iface.encodeFunctionData('trace',path.slice(i-1,i+1)))).op)
      }
      raw.push({row,result,log:[op],edges})
    } finally {
      await vm.stateManager.revert()
    }
  }
  fs.writeFileSync(output, JSON.stringify({
    compiler: solc.version(), fork: 'shanghai', programs, files, source, setup, raw
  }))
}

main().catch(e => { console.error(String(e.stack).slice(0,1650)); process.exitCode = 1 })
