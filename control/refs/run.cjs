'use strict'
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto')
const solc=require(['VEST','VPR'].includes(process.argv[2])?'solc0612':process.argv[2]==='WQ'?'solc089':process.argv[2]==='RT'?'solc066':'solc')
const {VM}=require('@ethereumjs/vm'),{Common,Chain,Hardfork}=require('@ethereumjs/common')
const {Address,hexToBytes,bytesToHex}=require('@ethereumjs/util'),{Block}=require('@ethereumjs/block')
const {Interface,ContractFactory,AbiCoder,keccak256,id}=require('ethers')
const {WQ03_SHA256,withdrawalQueue,withdrawalExecutor}=require('./wq.cjs')
const {funding,liquidation}=require('./adapters.cjs')
const sha=x=>crypto.createHash('sha256').update(x).digest('hex')
const [family,input,output]=process.argv.slice(2)
const yrd=family==='YRD'?require('./yearn.cjs'):null
if(!['ST','RT','PF','LQ','BA','WQ','YRD','VEST','VPR','LFO'].includes(family)||process.env.GITHUB_ACTIONS!=='true')throw Error('remote reference only')
const files={}
if(family==='WQ')files['WQ03.sol']=WQ03_SHA256
const code=family==='LFO'?require('./LFO/lfo-run.cjs').fixture(files,solc):family==='VPR'?require('./VPR/vpr-run.cjs').fixture(files,solc):family==='VEST'?require('./VEST/vest-run.cjs').fixture(files,solc):yrd?fs.readFileSync('YRD.sol','utf8'):family==='WQ'?withdrawalQueue():family==='BA'?require('./extract-ba.cjs').fixture(files):family==='PF'?funding():family==='LQ'?liquidation():fs.readFileSync(family==='RT'?'Router.sol':'Fixture.sol','utf8')
const contracts=JSON.parse(solc.compile(JSON.stringify({language:'Solidity',sources:{'Fixture.sol':{content:code}},settings:{optimizer:{enabled:true,runs:200},evmVersion:'istanbul',outputSelection:{'*':{'*':['abi','evm.bytecode.object','evm.deployedBytecode.object']}}}}),{import:f=>{
 const p=path.resolve(f.startsWith('@')?'node_modules':'.',f)
 if(!p.startsWith(process.cwd()+'/')||!p.endsWith('.sol'))return {error:'unregistered dependency'}
 const contents=fs.readFileSync(p,'utf8');files[f]=sha(contents);return {contents}
}}))
for(const e of contracts.errors||[])if(e.severity==='error')throw Error(e.formattedMessage)
const yrdVersion=yrd&&yrd.registerVault({contracts,files,sha})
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
async function invoke(to,who,t,data,fail=false){
 const args={caller:who,origin:who,block:block(t),data:hexToBytes(data),gasLimit:18000000n,value:0n}
 if(to)args.to=to
 const r=await vm.evm.runCall(args),u=r.execResult
 const ret=bytesToHex(u.returnValue),logs=(u.logs||[]).map(([address,topics,body])=>[bytesToHex(address),topics.map(v=>bytesToHex(v)),bytesToHex(body)])
 const op={who:tag(who),t,to:to?tag(to):'CREATE',data,ok:!u.exceptionError,ret,logs,gas:String(u.executionGasUsed)}
 log.push(op)
 if(u.exceptionError&&!fail)throw Error('reference '+u.exceptionError.error+' '+data.slice(0,10)+' '+ret.slice(0,210))
 return {ret,ok:op.ok,logs,created:r.createdAddress}
}
async function deploy(name,args=[],src='Fixture.sol'){
 const c=get(name,src),factory=new ContractFactory(c.abi,'0x'+c.evm.bytecode.object)
 const d=await factory.getDeployTransaction(...args)
 const a=(await invoke(null,C,0,d.data)).created
 assert.ok(a)
 return {address:a,iface:new Interface(c.abi)}
}
async function call(c,who,t,f,args=[],fail=false){
 const r=await invoke(c.address,who,t,c.iface.encodeFunctionData(f,args),fail)
 r.out=r.ok?Array.from(c.iface.decodeFunctionResult(f,r.ret)):[];return r
}
function why(r){
 assert.equal(r.ret.slice(0,10),'0x08c379a0')
 return AbiCoder.defaultAbiCoder().decode(['string'],'0x'+r.ret.slice(10))[0]
}
async function staking(){
 const m=await deploy('Fixture'),pool=Address.fromString((await call(m,C,0,'pool')).out[0])
 await vm.stateManager.putContractCode(pool,hexToBytes('0x'+get('FlatPool').evm.deployedBytecode.object))
 const s=await deploy('UniswapV3Staker',[tag(m.address),tag(m.address),1000,10000],'staker/UniswapV3Staker.sol')
 const key=[tag(m.address),tag(pool),START,START+2880n,tag(C)]
 const iid=keccak256(AbiCoder.defaultAbiCoder().encode(['tuple(address,address,uint256,uint256,address)'],[key]))
 await call(s,C,0,'createIncentive',[key,96])
 for(const [who,no,t] of [[B,2,0],[A,1,960]]){
  await call(m,who,t,'deposit',[tag(s.address),no]);await call(s,who,t,'stakeToken',[key,no])
 }
 const read=async(t,f,args)=>(await call(s,C,t,f,args)).out
 const observe=async t=>{
  const [u,q,n]=await read(t,'incentives',[iid]),[a]=await read(t,'rewards',[key[0],tag(A)]),[b]=await read(t,'rewards',[key[0],tag(B)])
  const depA=await read(t,'deposits',[1]),depB=await read(t,'deposits',[2])
  const stA=await read(t,'stakes',[1,iid]),stB=await read(t,'stakes',[2,iid])
  assert.equal(depA[0].toLowerCase(),tag(A));assert.equal(depB[0].toLowerCase(),tag(B))
  assert.equal(n,depA[1]+depB[1]);assert.equal(stA[1],depA[1]*3n);assert.equal(stB[1],depB[1]*4n)
  assert.equal(q%(1n<<125n),0n);assert.equal(u+a+b,96n)
  assert.equal((await call(m,C,t,'balanceOf',[tag(s.address)])).out[0],96n)
  return [a,b,u,q>>125n,n,depA[1],depB[1]].map(Number)
 }
 const initial=await observe(960);assert.deepEqual(initial,[0,0,96,0,2,1,1])
 return async ([first,x,y,third,veto])=>{
  if(veto){
   const r=await call(s,C,2879,'unstakeToken',[key,first],true)
   assert.equal(r.ok,false);assert.equal(r.logs.length,0)
   assert.match(why(r),/only owner can withdraw token before incentive end time/)
   assert.deepEqual(await observe(2879),initial)
  }
  let result=[veto]
  for(const [i,t] of [[first,x],[3-first,y]]){
   const who=third?C:(i===1?A:B)
   const u=await call(s,who,t,'unstakeToken',[key,i])
   assert.equal(u.logs.length,1)
   const ev=s.iface.parseLog({topics:u.logs[0][1],data:u.logs[0][2]})
   assert.equal(ev.name,'TokenUnstaked');assert.equal(ev.args[1],iid)
   result.push(Number(ev.args[0]),...(await observe(t)))
  }
  const repeated=await call(s,C,y,'unstakeToken',[key,first],true)
  assert.equal(repeated.ok,false);assert.match(why(repeated),/stake does not exist/)
  assert.deepEqual(await observe(y),result.slice(-7))
  const [refund]=(await call(s,C,y,'endIncentive',[key])).out
  assert.equal(Number(refund),result.at(-5));result.push(Number(refund))
  return result
 }
}
async function main(){
 vm=await VM.create({common});log=[]
 let exec
 if(family==='LFO')exec=await require('./LFO/lfo-run.cjs').executor({deploy,get,call,why,C,vm,log,programs})
 if(family==='VPR')exec=await require('./VPR/vpr-run.cjs').executor({deploy,get,call,why,C,START,vm,log,programs})
 if(family==='VEST')exec=await require('./VEST/vest-run.cjs').executor({deploy,get,call,why,C,START,vm,log,programs})
 if(yrd)exec=await yrd.yearn({deploy,call,why,tag,A,B,C})
 if(family==='ST')exec=await staking()
 if(family==='WQ')exec=await withdrawalExecutor({deploy,call,C})
 if(family==='BA'){
  assert.ok(solc.version().startsWith('0.7.6+'))
  const c=await deploy('FairAuction')
  exec=async ([T,ref])=>{
   const r=await call(c,C,0,'measure',[T,ref])
   assert.equal(r.logs.length,0)
   assert.equal(r.ret.length,2+13*64)
   const row=Array.from(r.out[0],Number)
   assert.equal(row.length,13)
   assert.ok(row.every(Number.isSafeInteger))
   return row
  }
 }
 if(family==='LQ'){
  const c=await deploy('Liquid');exec=async ([d,z])=>{
   const r=await call(c,C,0,'exit',[d,z],true)
   if(!r.ok){const e=why(r);assert.ok(e==='CAP'||e==='DUST');return [e==='CAP'?2:1,0,0,0,0,0]}
   return [0,...r.out.map(Number)]
  }
 }
 if(family==='PF'){
  const c=await deploy('Funding');exec=async ([s,p])=>(await call(c,C,0,'paths',[s,p])).out.map(Number)
 }
 if(family==='RT'){
  const c=await deploy('Router');exec=async ([q,x])=>{
   const [out]=(await call(c,C,0,'out',[x])).out
   const y=q-x,fees=Number(x>0)*45+Number(y>0)*10
   return [Number(out),y,fees,Math.max(0,Number(out)+y-fees),Number(y<=350&&x<=q)]
  }
 }
 const setup=log,all=JSON.parse(fs.readFileSync(input,'utf8'))
 for(const row of all){
  log=[];await vm.stateManager.checkpoint()
  const result=await exec(row)
  await vm.stateManager.revert()
  raw.push({row,result,log})
 }
 fs.writeFileSync(output,JSON.stringify({compiler:solc.version()+(yrd?' / vyper '+yrdVersion:''),...(yrd?{yrd:yrd.context}:{}),fork:'shanghai',programs,files,source:sha(code),setup,raw}))
}
main().catch(e=>{console.error(String(e.stack).slice(0,1650));process.exitCode=1})
