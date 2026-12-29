'use strict'
// Exact static-array calls on an isolated remote EVM using control/refs/package-lock.json.
const assert = require('node:assert/strict')
const fs = require('node:fs')
const path = require('node:path')
const crypto = require('node:crypto')
const {VM} = require('@ethereumjs/vm')
const {Common, Chain, Hardfork} = require('@ethereumjs/common')
const {Block} = require('@ethereumjs/block')
const {Address, bytesToHex, hexToBytes} = require('@ethereumjs/util')
const {Interface, id} = require('ethers')
const solc = require('solc')
const sha = bytes => crypto.createHash('sha256').update(bytes).digest('hex')

async function run(config) {
  const [family, input, output] = process.argv.slice(2)
  assert.equal(process.env.GITHUB_ACTIONS, 'true', 'remote reference only')
  assert.equal(family, config.family)
  assert.ok(input && output && process.argv.length === 5)
  assert.match(solc.version(), /^0\.7\.6\+commit\.7338295f\./)
  const files = {}
  for (const item of config.metadata) {
    const bytes = fs.readFileSync(path.join(config.folder, path.basename(item.url) + '.src'))
    assert.equal(bytes.length, item.bytes)
    assert.equal(sha(bytes), item.raw_sha256)
    assert.equal(files[item.id], undefined)
    files[item.id] = item.raw_sha256
  }
  const code = config.compileSource()
  const settings = {
    optimizer: {enabled:true, runs:200}, evmVersion:'istanbul',
    outputSelection:{'*':{'*':['abi','evm.bytecode.object','evm.deployedBytecode.object']}}
  }
  const artifacts = JSON.parse(solc.compile(JSON.stringify({
    language:'Solidity', sources:{'Fixture.sol':{content:code}}, settings
  })))
  for (const msg of artifacts.errors || []) if (msg.severity === 'error') throw Error(msg.formattedMessage)
  const compiled = artifacts.contracts['Fixture.sol'][config.entry]
  const creation = compiled.evm.bytecode.object
  const runtime = compiled.evm.deployedBytecode.object
  assert.ok(creation && runtime)
  const iface = new Interface(compiled.abi)
  const signature = config.signature
  const method = iface.getFunction(signature)
  const selector = id(signature).slice(0,10)
  assert.equal(method.selector, selector)
  assert.equal(method.outputs.length, 1)
  assert.equal(method.outputs[0].type, 'uint256['+config.width+']')
  const topics = {}
  for (const sig of config.eventSignatures) {
    const event = iface.getEvent(sig)
    assert.equal(event.format('sighash'),sig)
    assert.equal(event.topicHash,id(sig))
    topics[sig] = event.topicHash
  }
  const common = new Common({chain:Chain.Mainnet,hardfork:Hardfork.Shanghai})
  const caller = Address.fromString('0x0000000000000000000000000000000000001003')
  const timestamp = config.timestamp
  const block = Block.fromBlockData({
    header:{timestamp:BigInt(timestamp),number:17200000n,gasLimit:30000000n}
  },{common})
  const vm = await VM.create({common})
  const invoke = async (to,data) => {
    const args = {caller,origin:caller,block,data:hexToBytes(data),gasLimit:18000000n,value:0n}
    if (to) args.to = to
    const response = await vm.evm.runCall(args)
    const u = response.execResult
    if (u.exceptionError) throw Error('unexpected revert ' + u.exceptionError.error + ' ' + data.slice(0,138))
    const logs = (u.logs || []).map(([addr,topics,body]) =>
      [bytesToHex(addr),topics.map(t => bytesToHex(t)),bytesToHex(body)])
    const op = {
      who:caller.toString(),t:0,timestamp,to:to ? to.toString() : 'CREATE',data,ok:true,
      ret:bytesToHex(u.returnValue),logs,gas:String(u.executionGasUsed)
    }
    if (!to) {
      assert.ok(response.createdAddress)
      op.created = response.createdAddress.toString()
    }
    return op
  }
  const deployed = await invoke(null,'0x'+creation)
  assert.equal(deployed.ret,'0x'+runtime)
  assert.deepEqual(deployed.logs,[])
  const address = Address.fromString(deployed.created)
  const rows = JSON.parse(fs.readFileSync(input,'utf8'))
  assert.ok(Array.isArray(rows) && rows.length > 0)
  const raw = []
  const seen = new Set()
  for (const row of rows) {
    assert.ok(Array.isArray(row) && row.length === 2)
    assert.ok(row.every(v => Number.isSafeInteger(v) && Math.abs(v) < 100000))
    assert.ok(!seen.has(JSON.stringify(row)))
    seen.add(JSON.stringify(row))
    config.validate(row)
    await vm.stateManager.checkpoint()
    try {
      const data = iface.encodeFunctionData(method,row)
      assert.equal(data.slice(0,10),selector)
      assert.equal(data.length,138)
      const op = await invoke(address,data)
      assert.equal(op.ret.length,2+64*config.width)
      const [words] = iface.decodeFunctionResult(method,op.ret)
      assert.equal(words.length,config.width)
      assert.equal(iface.encodeFunctionResult(method,[words]),op.ret)
      const result = Array.from(words, x => {
        assert.ok(x >= 0n && x < 9007199254740992n)
        return Number(x)
      })
      if (config.events) config.events(op,result,iface)
      else assert.deepEqual(op.logs,[])
      raw.push({row,result,log:[op]})
    } finally {
      await vm.stateManager.revert()
    }
  }
  const record = {
    compiler:solc.version(),fork:'shanghai',programs:{[config.entry]:sha(creation)},files,
    source:sha(code),sourceText:code,runtime:sha(runtime),topics,family,entry:config.entry,signature,selector,timestamp,setup:[deployed],raw
  }
  fs.writeFileSync(output, JSON.stringify(record))
}
module.exports = {run}
