'use strict'
// Pinned EthereumJS engine. This module only accepts source units from sources.json.
const fs = require('node:fs')
const path = require('node:path')
const assert = require('node:assert/strict')
const {createHash} = require('node:crypto')
const {Common,Chain,Hardfork} = require('@ethereumjs/common')
const {VM} = require('@ethereumjs/vm')
const {Block} = require('@ethereumjs/block')
const {Address,hexToBytes,bytesToHex} = require('@ethereumjs/util')
const {Interface,ContractFactory,AbiCoder,id} = require('ethers')
const solc = require('solc0612')
const hash = buf => createHash('sha256').update(buf).digest('hex')
const src = name => fs.readFileSync(path.join(__dirname,name))
const tag = addr => addr.toString().toLowerCase()
const address = label => Address.fromString('0x'+label.padStart(40,'0'))
const A = address('1001'), B = address('1002'), C = address('1003')
const common = new Common({chain:Chain.Mainnet,hardfork:Hardfork.Shanghai})

function build() {
  const compiler = solc.version()
  assert.equal(compiler, '0.6.12+commit.27d51765.Emscripten.clang')
  const compilerFile = 'solc0612/soljson.js'
  const files = {[compilerFile]:hash(fs.readFileSync(require.resolve(compilerFile)))}
  assert.equal(files[compilerFile],'3e1956c550ca48e289044c7c0bd892403081b4b5e17e77ce707c815ce6c4228f')
  for (const local of ['Fixture.sol','adapter.cjs','run.cjs','proposal.json','abi.json']) {
    files['ROLL/'+local] = hash(src(local))
  }
  for (const local of ['package.json','package-lock.json']) files[local] = hash(src('../'+local))
  const abi = JSON.parse(src('abi.json'))
  for (const [signature,selector] of Object.entries(abi)) {
    assert.equal(selector, id(signature).slice(0,/^[A-Z]/.test(signature) ? 66 : 10))
  }
  const upstream = JSON.parse(src('../../sources.json')).filter(s=>/^ROLL[0-9]{2}$/.test(s.id))
  assert.deepEqual(upstream.map(s=>s.id).sort(),Array.from({length:13},(_,i)=>'ROLL'+String(i+1).padStart(2,'0')))
  const sources = {'Fixture.sol':{content:src('Fixture.sol').toString('utf8')}}
  for (const item of upstream) {
    const unit = item.locator
    assert.match(unit,/^(?:@openzeppelin\/contracts\/)?[A-Za-z0-9_/]+\.sol$/)
    assert.ok(!Object.hasOwn(sources,unit))
    const buf = src('upstream/'+unit)
    assert.equal(buf.length,item.bytes)
    assert.equal(hash(buf),item.raw_sha256)
    files['ROLL/upstream/'+unit] = item.raw_sha256
    sources[unit] = {content:buf.toString('utf8')}
  }
  const result = JSON.parse(solc.compile(JSON.stringify({language:'Solidity',sources,
    settings:{optimizer:{enabled:true,runs:200},evmVersion:'istanbul',
      outputSelection:{'*':{'*':['abi','evm.bytecode.object','evm.deployedBytecode.object']}}}})))
  for (const e of result.errors || []) if (e.severity === 'error') throw Error(e.formattedMessage)
  assert.deepEqual(Object.keys(result.sources).sort(),Object.keys(sources).sort())
  return {contracts:result.contracts,compiler,files,source:files['ROLL/Fixture.sol']}
}

async function main() {
  const [family,input,output] = process.argv.slice(2)
  const adapter = require('./adapter.cjs')
  assert.ok(process.env.GITHUB_ACTIONS === 'true' && family === adapter.family)
  const rows = JSON.parse(fs.readFileSync(input,'utf8'))
  assert.ok(Array.isArray(rows) && rows.length === 192)
  const {contracts,compiler,files,source} = build()
  const START = adapter.start
  const vm = await VM.create({common})
  const programs = {}, deployed = {}, raw = []
  let log = []
  function get(name,unit='Fixture.sol') {
    const contract = contracts[unit][name]
    const code = contract.evm.bytecode.object
    assert.match(code,/^(?:[0-9a-f]{2})+$/)
    programs[name] = [hash(hexToBytes('0x'+code)),code.length/2,unit]
    return contract
  }
  async function invoke(to,who,t,data,allowFailure=false) {
    assert.ok(Number.isSafeInteger(t) && t >= 0 && (!log.length || log[log.length-1].t <= t))
    const block = Block.fromBlockData({header:{number:17200000n+BigInt(t),timestamp:START+BigInt(t),
                                               gasLimit:30000000n}},{common})
    const args = {caller:who,origin:who,block,data:hexToBytes(data),gasLimit:18000000n,value:0n}
    if (to) args.to = to
    const r = await vm.evm.runCall(args)
    const u = r.execResult
    const op = {who:tag(who),t,to:to?tag(to):'CREATE',data,ok:!u.exceptionError,
                ret:bytesToHex(u.returnValue),gas:String(u.executionGasUsed),
                logs:(u.logs || []).map(([a,ts,d])=>[bytesToHex(a),ts.map(b=>bytesToHex(b)),bytesToHex(d)])}
    if (!to && r.createdAddress) op.created = tag(r.createdAddress)
    log.push(op)
    if (!op.ok && !allowFailure) throw Error('EVM '+u.exceptionError.error+' '+data.slice(0,10)+' '+op.ret.slice(0,210))
    return {...op,created:r.createdAddress}
  }
  async function deploy(name,args=[],unit='Fixture.sol') {
    const c = get(name,unit)
    const tx = await new ContractFactory(c.abi,'0x'+c.evm.bytecode.object).getDeployTransaction(...args)
    const a = (await invoke(null,C,0,tx.data)).created
    assert.ok(a)
    const code = await vm.stateManager.getContractCode(a)
    assert.ok(code.length > 0 && code.length <= 24576)
    deployed[tag(a)] = [name,hash(code)]
    return {address:a,iface:new Interface(c.abi)}
  }
  async function installToken(hex) {
    assert.equal(family,'ROLL')
    assert.equal(hex.toLowerCase(),'0x4e3fbd56cd56c3e72c1403e103b45db9da5b9d2b')
    const c = get('RollToken'), a = Address.fromString(hex)
    const code = hexToBytes('0x'+c.evm.deployedBytecode.object)
    await vm.stateManager.putContractCode(a,code)
    assert.deepEqual(await vm.stateManager.getContractCode(a),code)
    deployed[tag(a)] = ['RollToken',hash(code)]
    return {address:a,iface:new Interface(c.abi)}
  }
  async function call(c,who,t,sig,args=[],allowFailure=false) {
    const r = await invoke(c.address,who,t,c.iface.encodeFunctionData(sig,args),allowFailure)
    r.out = r.ok ? Array.from(c.iface.decodeFunctionResult(sig,r.ret)) : []
    return r
  }
  function why(op) {
    assert.equal(op.ret.slice(0,10),'0x08c379a0')
    return AbiCoder.defaultAbiCoder().decode(['string'],'0x'+op.ret.slice(10))[0]
  }
  const run = await adapter.setup({A,B,C,tag,START,deploy,installToken,call,why})
  const setup = log
  for (const row of rows) {
    log = []
    await vm.stateManager.checkpoint()
    try {
      const result = await run(row)
      assert.ok(result.length === 15 && result.every(Number.isSafeInteger))
      raw.push({row,result,log})
    } finally {
      await vm.stateManager.revert()
    }
  }
  fs.writeFileSync(output,JSON.stringify({family,compiler,files,source,programs,deployed,
                                        fork:'shanghai',target:'istanbul',optimizerRuns:200,epoch:String(START),setup,raw}))
}
main().catch(e=>{console.error(String(e.stack).slice(0,1800));process.exitCode=1})
