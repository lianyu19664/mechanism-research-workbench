'use strict'
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto')
const [family,input,output]=process.argv.slice(2)
if(family!=='RP'||process.env.GITHUB_ACTIONS!=='true')throw Error('remote reference only')
const registry=require('./rp-imports.json')
const solc=require('solc')
assert.equal(registry.family,family)
assert.equal(registry.claim,'RP-BURN')
assert.equal(registry.formalizes,'RP-SWEEP')
assert.ok(solc.version().startsWith(registry.version+'+'))
const {VM}=require('@ethereumjs/vm'),{Common,Chain,Hardfork}=require('@ethereumjs/common')
const {Address,hexToBytes,bytesToHex}=require('@ethereumjs/util'),{Block}=require('@ethereumjs/block')
const {Interface,ContractFactory,AbiCoder,id}=require('ethers')
const sha=x=>crypto.createHash('sha256').update(x).digest('hex')

const files={},context={},emitters=new Map()
function registered(o) {
 const p=path.resolve(__dirname,o.path)
 assert.ok(p.startsWith(__dirname+path.sep))
 const bytes=fs.readFileSync(p)
 assert.equal(bytes.length,o.bytes)
 assert.equal(sha(bytes),o.sha256)
 return bytes.toString('utf8')
}
for(const license of registry.licenses)registered(license)
for(const [key,record] of Object.entries(registry.context)) {
 registered(record)
 context[key]=record.sha256
}
const registryDigest=sha(fs.readFileSync(path.join(__dirname,'rp-imports.json')))
const code=registered(registry.sources[registry.entry])
const contracts=JSON.parse(solc.compile(JSON.stringify({language:'Solidity',sources:{'Fixture.sol':{content:code}},settings:{optimizer:{enabled:true,runs:200},evmVersion:'istanbul',outputSelection:{'*':{'*':['abi','evm.bytecode.object','evm.deployedBytecode.object']}}}}),{import:f=>{

 if(f===registry.entry||!Object.hasOwn(registry.sources,f))return {error:'unregistered dependency'}
 const contents=registered(registry.sources[f])
 files[f]=sha(contents)
 return {contents}
}}))
for(const e of contracts.errors||[])if(e.severity==='error')throw Error(e.formattedMessage)
assert.deepEqual(Object.keys(files).sort(),Object.keys(registry.sources).filter(s=>s!==registry.entry).sort())
const common=new Common({chain:Chain.Mainnet,hardfork:Hardfork.Shanghai})
const A=Address.fromString('0x0000000000000000000000000000000000001001')
const B=Address.fromString('0x0000000000000000000000000000000000001002')
const C=Address.fromString('0x0000000000000000000000000000000000001003')
const START=1700000000n
const programs={},raw=[],tag=addr=>addr.toString()
let vm,log
function get(name,src='Fixture.sol'){
 const c=contracts.contracts[src][name];programs[name]=sha(c.evm.bytecode.object);return c
}
function block(t){return Block.fromBlockData({header:{timestamp:START+BigInt(t),number:17200000n+BigInt(t),gasLimit:30000000n}},{common})}
async function invoke(to,who,t,data,fail=false,value=0n){
 const args={caller:who,origin:who,block:block(t),data:hexToBytes(data),gasLimit:18000000n,value}
 if(to)args.to=to
 const r=await vm.evm.runCall(args),u=r.execResult
 const ret=bytesToHex(u.returnValue),logs=(u.logs||[]).map(([address,topics,body])=>[bytesToHex(address),topics.map(v=>bytesToHex(v)),bytesToHex(body)])
 const op={who:tag(who),t,value:String(value),to:to?tag(to):'CREATE',data,ok:!u.exceptionError,ret,logs,gas:String(u.executionGasUsed)}
 log.push(op)
 if(u.exceptionError&&!fail)throw Error('reference '+u.exceptionError.error+' '+data.slice(0,10)+' '+ret.slice(0,210))
 return {ret,ok:op.ok,logs,created:r.createdAddress}
}
async function deploy(name,args=[],src='Fixture.sol'){
 const c=get(name,src),factory=new ContractFactory(c.abi,'0x'+c.evm.bytecode.object)
 const d=await factory.getDeployTransaction(...args)
 const a=(await invoke(null,C,0,d.data)).created
 assert.ok(a)
 const iface=new Interface(c.abi)
 emitters.set(tag(a),iface)
 Object.assign(log.at(-1),{created:tag(a),program:name})
 return {address:a,iface}
}
async function call(c,who,t,f,args=[],fail=false,value=0n){
 const r=await invoke(c.address,who,t,c.iface.encodeFunctionData(f,args),fail,value)
 const op=log.at(-1)
 op.method=c.iface.getFunction(f).format('sighash')
 assert.equal(op.data.slice(0,10),id(op.method).slice(0,10))
 op.events=r.logs.map(([address,topics,data])=>{
  const parsed=emitters.get(address).parseLog({topics,data})
  const signature=parsed.fragment.format('sighash')
  assert.equal(topics[0],id(signature))
  return signature
 })
 r.out=r.ok?Array.from(c.iface.decodeFunctionResult(f,r.ret)):[];return r
}
function why(r){
 assert.equal(r.ret.slice(0,10),'0x08c379a0')
 return AbiCoder.defaultAbiCoder().decode(['string'],'0x'+r.ret.slice(10))[0]
}
async function main(){
 vm=await VM.create({common});log=[]
 const exec=await require('./rp-reference.cjs').init({A,B,C,deploy,call,vm,why,START})
 const setup=log,all=JSON.parse(fs.readFileSync(input,'utf8'))
 for(const row of all){
  log=[];await vm.stateManager.checkpoint()
  const result=await exec(row)
  await vm.stateManager.revert()
  raw.push({row,result,log})
 }
 fs.writeFileSync(output,JSON.stringify({compiler:solc.version(),fork:'shanghai',programs,files,context,registryDigest,source:sha(code),setup,raw}))
}
main().catch(e=>{console.error(String(e.stack).slice(0,1650));process.exitCode=1})
