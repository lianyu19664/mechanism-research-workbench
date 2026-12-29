'use strict'
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto')
const [family,input,output]=process.argv.slice(2)
if(family!=='CT'||process.env.GITHUB_ACTIONS!=='true')throw Error('remote reference only')
const registry=require('./ct-imports.json')
const solc=require('solc0810')
assert.equal(registry.family,family)
assert.equal(registry.claim,'CT-LIQ')
assert.equal(registry.solc,'solc0810')
assert.equal(registry.version,'0.8.10')
assert.ok(solc.version().startsWith('0.8.10+commit.fc410830.'))
const {VM}=require('@ethereumjs/vm'),{Common,Chain,Hardfork}=require('@ethereumjs/common')
const {Address,hexToBytes,bytesToHex}=require('@ethereumjs/util'),{Block}=require('@ethereumjs/block')
const {Interface,ContractFactory,id}=require('ethers')
const sha=x=>crypto.createHash('sha256').update(x).digest('hex')

for(const [signature,digest] of Object.entries(require('./ct-abi.json'))) assert.equal(id(signature).slice(0,digest.length),digest)
const files={}
function registered(o) {
 const p=path.resolve(__dirname,o.path)
 assert.ok(p.startsWith(__dirname+path.sep))
 const bytes=fs.readFileSync(p)
 assert.equal(bytes.length,o.bytes)
 assert.equal(sha(bytes),o.sha256)
 return bytes.toString('utf8')
}
for(const license of registry.licenses)registered(license)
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
const programs={},runtime={},raw=[],tag=addr=>addr.toString()
let vm,log
function get(name,src='Fixture.sol'){
 const c=contracts.contracts[src][name]
 programs[name]=sha(c.evm.bytecode.object)
 runtime[name]=sha(c.evm.deployedBytecode.object)
 return c
}
function block(t){return Block.fromBlockData({header:{timestamp:START+12n*BigInt(t),number:17200000n+BigInt(t),gasLimit:30000000n}},{common})}
async function invoke(to,who,t,data,fail=false,value=0n){
 const args={caller:who,origin:who,block:block(t),data:hexToBytes(data),gasLimit:18000000n,value}
 if(to)args.to=to
 const r=await vm.evm.runCall(args),u=r.execResult
 const ret=bytesToHex(u.returnValue),logs=(u.logs||[]).map(([address,topics,body])=>[bytesToHex(address),topics.map(v=>bytesToHex(v)),bytesToHex(body)])
 const op={who:tag(who),t,value:String(value),to:to?tag(to):'CREATE',data,ok:!u.exceptionError,ret,logs,
   gas:String(u.executionGasUsed),height:String(args.block.header.number),timestamp:String(args.block.header.timestamp)}
 if(!to&&r.createdAddress)op.created=tag(r.createdAddress)
 log.push(op)
 if(u.exceptionError&&!fail)throw Error('reference '+u.exceptionError.error+' '+data.slice(0,10)+' '+ret.slice(0,210))
 return {ret,ok:op.ok,logs,created:r.createdAddress}
}
async function deploy(name,args=[],src='Fixture.sol'){
 const c=get(name,src),factory=new ContractFactory(c.abi,'0x'+c.evm.bytecode.object)
 const d=await factory.getDeployTransaction(...args)
 const deployed=await invoke(null,C,0,d.data)
 const a=deployed.created
 assert.ok(a)
 assert.equal(sha(deployed.ret.slice(2)),runtime[name])
 return {address:a,iface:new Interface(c.abi)}
}
async function call(c,who,t,f,args=[],fail=false,value=0n){
 const r=await invoke(c.address,who,t,c.iface.encodeFunctionData(f,args),fail,value)
 r.out=r.ok?Array.from(c.iface.decodeFunctionResult(f,r.ret)):[];return r
}
async function main(){
 vm=await VM.create({common});log=[]
 const exec=await require('./ct-reference.cjs').init({A,B,C,deploy,call})
 const setup=log,all=JSON.parse(fs.readFileSync(input,'utf8'))
 for(const row of all){
  assert.ok(Array.isArray(row)&&row.length===2&&row.every(Number.isSafeInteger))
  log=[]
  await vm.stateManager.checkpoint()
  try {
   const result=await exec(row)
   assert.equal(log.length,20)
   raw.push({row,result,log})
  } finally {await vm.stateManager.revert()}
 }
 fs.writeFileSync(output,JSON.stringify({compiler:solc.version(),fork:'shanghai',programs,runtime,files,source:sha(code),setup,raw}))
}
main().catch(e=>{console.error(String(e.stack).slice(0,1650));process.exitCode=1})
