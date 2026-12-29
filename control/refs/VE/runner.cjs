'use strict'
const fs = require('node:fs')
const path = require('node:path')
const assert = require('node:assert/strict')
const {createHash} = require('node:crypto')
const {execFileSync} = require('node:child_process')
const {Common,Chain,Hardfork} = require('@ethereumjs/common')
const {VM} = require('@ethereumjs/vm')
const {Block} = require('@ethereumjs/block')
const {Address,hexToBytes,bytesToHex} = require('@ethereumjs/util')
const {Interface,ContractFactory} = require('ethers')
const solc = require('solc')
const hash = buf => createHash('sha256').update(buf).digest('hex')
const src = name => fs.readFileSync(path.join(__dirname,name))
const tag = addr => addr.toString().toLowerCase()
const address = label => Address.fromString('0x'+label.padStart(40,'0'))
const A = address('1001'), B = address('1002'), C = address('1003')
const common = new Common({chain:Chain.Mainnet,hardfork:Hardfork.Shanghai})

function build() {
  const upstream = JSON.parse(src('sources.json'))
  assert.deepEqual(upstream.map(x=>x.id),['VEEXP01','VEEXP02','VEEXP03'])
  const local = ['Fixture.sol','adapter.cjs','runner.cjs','package-lock.json','package.json',
                 'sources.json','bootstrap.py','environment.json','vyper024.txt','vyper0212.txt']
  const files = Object.fromEntries(local.map(name=>[name,hash(src(name))]))
  const root = path.join(process.env.RUNNER_TEMP,'ve-build')
  assert.ok(path.isAbsolute(root))
  const lock = JSON.parse(src('environment.json'))
  const artifacts = JSON.parse(fs.readFileSync(path.join(root,'artifacts.json')))
  assert.deepEqual(artifacts,{python:lock.python.sha256,
     wheels:Object.fromEntries(Object.entries(lock.wheels).map(([k,w])=>[k,w.sha256]))})
  const compiler = {solc:solc.version(), target:'istanbul', optimizerRuns:200,
                    python:lock.python.version, artifacts}
  assert.equal(compiler.solc,'0.6.12+commit.27d51765.Emscripten.clang')
  const vyper = {}
  for (const item of upstream) {
    const unit = item.locator
    assert.ok(['gauges/LiquidityGaugeV3.vy','Minter.vy','VotingEscrow.vy'].includes(unit) && !files[unit])
    const buf = src('upstream/'+unit)
    assert.equal(buf.length,item.bytes)
    files[unit] = hash(buf)
    assert.equal(files[unit],item.raw_sha256)
    const key = unit === 'gauges/LiquidityGaugeV3.vy' ? 'vyper0212' : 'vyper024'
    const cli = 'import sys; sys.path[0]=sys.argv.pop(1); from vyper.cli.vyper_compile import _parse_cli_args; _parse_cli_args()'
    const exe = path.join(root,'python/bin/python3.8')
    const run = args => execFileSync(exe,['-B','-sS','-c',cli,path.join(root,key),...args],
      {cwd:__dirname,timeout:120000,maxBuffer:4*1024*1024,
       encoding:'utf8',env:{PYTHONHASHSEED:'0',LC_ALL:'C.UTF-8'}}).trim()
    const actual = run(['--version'])
    assert.equal(actual,lock.identity[key])
    compiler[unit] = actual
    const output = run(['--evm-version','istanbul','-f','abi,bytecode','upstream/'+unit]).split(/\r?\n/)
    assert.equal(output.length,2)
    const abi = JSON.parse(output[0]), bytecode = output[1]
    assert.ok(Array.isArray(abi) && /^0x(?:[a-fA-F0-9]{2})+$/.test(bytecode))
    vyper[unit] = {[path.basename(unit,'.vy')]:{abi,evm:{bytecode:{object:bytecode.slice(2)}}}}
  }
  const sources = {'Fixture.sol':{content:src('Fixture.sol').toString('utf8')}}
  const result = JSON.parse(solc.compile(JSON.stringify({language:'Solidity',sources,
    settings:{optimizer:{enabled:true,runs:200},evmVersion:'istanbul',
      outputSelection:{'*':{'*':['abi','evm.bytecode.object']}}}})))
  for (const e of result.errors || []) if (e.severity === 'error') throw Error(e.formattedMessage)
  return {contracts:{...result.contracts,...vyper},compiler,files,source:files['Fixture.sol']}
}

async function main() {
  const [family,input,output] = process.argv.slice(2)
  const adapter = require('./adapter.cjs')
  assert.ok(process.env.GITHUB_ACTIONS === 'true' && family === 'VE' && family === adapter.family)
  const rows = JSON.parse(fs.readFileSync(input,'utf8'))
  assert.ok(Array.isArray(rows) && rows.length > 0)
  const {contracts,compiler,files,source} = build()
  const START = adapter.start
  const vm = await VM.create({common})
  const programs = {}, deployed = {}, raw = []
  let log = []
  async function invoke(to,who,t,data,allowFailure=false) {
    assert.ok(Number.isSafeInteger(t) && t >= 0 && (!log.length || log[log.length-1].t <= t))
    const block = Block.fromBlockData({header:{number:17200000n+BigInt(t),timestamp:START+BigInt(t),
                                               gasLimit:30000000n}},{common})
    const args = {caller:who,origin:who,block,data:hexToBytes(data),gasLimit:18000000n,value:0n}
    if (to) args.to = to
    const r = await vm.evm.runCall(args)
    const u = r.execResult
    const op = {who:tag(who),origin:tag(args.origin),t,time:String(block.header.timestamp),
                block:String(block.header.number),value:String(args.value),to:to?tag(to):'CREATE',
                data,ok:!u.exceptionError,error:u.exceptionError ? u.exceptionError.error : null,
                ret:bytesToHex(u.returnValue),gas:String(u.executionGasUsed),
                logs:(u.logs || []).map(([a,ts,d])=>[bytesToHex(a),ts.map(b=>bytesToHex(b)),bytesToHex(d)])}
    if (!to && r.createdAddress) op.created = tag(r.createdAddress)
    log.push(op)
    if (!op.ok && !allowFailure) throw Error('EVM '+op.error+' '+data.slice(0,10)+' '+op.ret.slice(0,210))
    return {...op,created:r.createdAddress}
  }
  async function deploy(name,args=[],unit='Fixture.sol') {
    const c = contracts[unit][name]
    const code = '0x'+c.evm.bytecode.object
    const tx = await new ContractFactory(c.abi,code).getDeployTransaction(...args)
    const a = (await invoke(null,C,0,tx.data)).created
    assert.ok(a && !programs[name])
    const runtime = await vm.stateManager.getContractCode(a)
    assert.ok(runtime.length > 0)
    deployed[tag(a)] = [name,hash(runtime)]
    programs[name] = {unit,init:hash(hexToBytes(code)),size:hexToBytes(code).length,runtime:hash(runtime)}
    return {address:a,iface:new Interface(c.abi)}
  }
  async function call(c,who,t,sig,args=[],allowFailure=false) {
    const r = await invoke(c.address,who,t,c.iface.encodeFunctionData(sig,args),allowFailure)
    r.out = r.ok ? Array.from(c.iface.decodeFunctionResult(sig,r.ret)) : []
    return r
  }
  const run = await adapter.setup({A,B,C,tag,START,deploy,call})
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
                                        fork:'shanghai',epoch:String(START),setup,raw}))
}
main().catch(e=>{console.error(String(e.stack).slice(0,1800));process.exitCode=1})
