'use strict'
const fs = require('node:fs')
const path = require('node:path')
const assert = require('node:assert/strict')
const crypto = require('node:crypto')
const {VM} = require('@ethereumjs/vm')
const {Common,Chain,Hardfork} = require('@ethereumjs/common')
const {Address,hexToBytes,bytesToHex} = require('@ethereumjs/util')
const {Block} = require('@ethereumjs/block')
const {Interface,id,AbiCoder} = require('ethers')
const solc = require('solc')
const sha = x => crypto.createHash('sha256').update(x).digest('hex')
const addr = n => '0x'+n.toString(16).padStart(40,'0')
const pool = n => '0x'+n.toString(16).padStart(64,'0')
const E = 1700000000
const TIMES = [259200,259201,518400,518401]
const ACTOR = [0x1001,0x1002,0x1002,0x1003]
const OWNER = 0x1004, OTHER = 0x1005
const SCALED = 10n**16n
async function main(){
  const [family,input,output]=process.argv.slice(2)
  assert.equal(process.env.GITHUB_ACTIONS,'true','remote reference only')
  assert.equal(family,'DVS')
  assert.ok(input && output && process.argv.length===5)
  assert.match(solc.version(),/^0\.7\.6\+commit\.7338295f\./)
  const files={}
  for (const meta of require('./sources.json')) {
    const bytes=fs.readFileSync(path.join(__dirname,path.basename(meta.url)+'.src'))
    assert.equal(bytes.length,meta.bytes)
    assert.equal(sha(bytes),meta.raw_sha256)
    assert.equal(files[meta.id],undefined)
    files[meta.id]=meta.raw_sha256
  }
  const code=require('./reference.cjs').compileSource()
  const settings={optimizer:{enabled:true,runs:200},evmVersion:'istanbul',
    outputSelection:{'*':{'*':['abi','evm.bytecode.object','evm.deployedBytecode.object']}}}
  const artifacts=JSON.parse(solc.compile(JSON.stringify({
    language:'Solidity',sources:{'Fixture.sol':{content:code}},settings
  })))
  for(const e of artifacts.errors||[]) if(e.severity==='error') throw Error(e.formattedMessage)
  const entry='ReportPairRef',c=artifacts.contracts['Fixture.sol'][entry]
  const creation=c.evm.bytecode.object,runtime=c.evm.deployedBytecode.object
  const iface=new Interface(c.abi)
  const methods={confirm:'confirm(bytes32,uint256)',redeem:'redeem(bytes32,address)',summary:'summary(uint256,uint256)'}
  const selectors={}
  for(const [method,sig] of Object.entries(methods)){
    selectors[method]=id(sig).slice(0,10)
    assert.equal(iface.getFunction(method).selector,selectors[method])
  }
  const topics={}
  const events={
    StatusChanged:'StatusChanged(uint8,address,bytes32,uint256)',
    FeeClaimAllocated:'FeeClaimAllocated(bytes32,address,uint256)',
    ReservedClaimAllocated:'ReservedClaimAllocated(bytes32,address,uint256)',
    PositionTokenRedeemed:'PositionTokenRedeemed(bytes32,address,uint256,uint256,address)'
  }
  for(const [event,sig] of Object.entries(events)){
    topics[event]=id(sig)
    assert.equal(iface.getEvent(event).topicHash,topics[event])
  }
  const common=new Common({chain:Chain.Mainnet,hardfork:Hardfork.Shanghai})
  const vm=await VM.create({common})
  let log=[],target
  async function invoke(who,t,method,args=[],reason=null){
    const caller=Address.fromString(addr(who))
    const block=Block.fromBlockData({header:{timestamp:BigInt(E+t),number:17200000n+BigInt(t),gasLimit:30000000n}},{common})
    const data=method ? iface.encodeFunctionData(method,args) : '0x'+creation
    if(method) assert.equal(data.slice(0,10),selectors[method])
    const params={caller,origin:caller,block,data:hexToBytes(data),gasLimit:18000000n,value:0n}
    if(method) params.to=target
    const response=await vm.evm.runCall(params), u=response.execResult
    const ret=bytesToHex(u.returnValue)
    const logs=(u.logs||[]).map(([a,ts,b])=>[bytesToHex(a),ts.map(v=>bytesToHex(v)),bytesToHex(b)])
    const op={method:method || 'CREATE',who:addr(who),t,timestamp:E+t,block:17200000+t,to:method?target.toString():'CREATE',data,
              ok:!u.exceptionError,ret,logs,gas:String(u.executionGasUsed)}
    log.push(op)
    if(reason){
      assert.equal(op.ok,false)
      assert.equal(ret.slice(0,10),'0x08c379a0')
      assert.equal(AbiCoder.defaultAbiCoder().decode(['string'],'0x'+ret.slice(10))[0],reason)
      assert.deepEqual(logs,[])
      return
    }
    if(!op.ok) throw Error('reference '+String(method)+' '+u.exceptionError.error+' '+ret.slice(0,210))
    if(!method){
      target=response.createdAddress
      assert.ok(target)
      op.created=target.toString()
      assert.equal(ret,'0x'+runtime)
      assert.deepEqual(logs,[])
      return
    }
    const names=logs.map(([where,ts,body])=>{
      assert.equal(where,target.toString())
      const event=iface.parseLog({topics:ts,data:body})
      assert.equal(ts[0],topics[event.name])
      return event.name
    })
    assert.deepEqual(names,method==='confirm' ?
      ['StatusChanged','FeeClaimAllocated','FeeClaimAllocated','ReservedClaimAllocated'] :
      method==='redeem' ? ['PositionTokenRedeemed'] : [])
    const result=iface.decodeFunctionResult(method,ret)
    assert.equal(iface.encodeFunctionResult(method,result),ret)
    return result[0]
  }
  await invoke(0x1003,-86400,null)
  const setup=log,raw=[],seen=new Set()
  const inputs=JSON.parse(fs.readFileSync(input,'utf8'))
  assert.ok(Array.isArray(inputs) && inputs.length>0)
  for(const row of inputs){
    assert.ok(Array.isArray(row) && row.length===2 && row.every(Number.isSafeInteger))
    assert.ok(!seen.has(JSON.stringify(row)))
    seen.add(JSON.stringify(row))
    const [m,x]=row
    assert.ok(m>=0 && m<16 && x>=0 && x<=25000)
    log=[]
    await vm.stateManager.checkpoint()
    try {
      await invoke(OWNER,0,'redeem',[pool(1),addr(0x2101)],'FinalReferenceValueNotSet')
      const actions=[[1,Math.floor(m/4)],[2,m%4]].sort((a,b)=>a[1]-b[1]||a[0]-b[0])
      for(const [key,k] of actions){
        const t=TIMES[k],args=[pool(key),BigInt(x)*SCALED]
        if(k===3){
          await invoke(OWNER,t,'redeem',[pool(key),addr(key===1?0x2101:0x2202)],'FinalReferenceValueNotSet')
        }else{
          await invoke(k===0?0x1002:0x1001,t,'confirm',args,k===0?'NotDataProvider':'NotFallbackDataProvider')
        }
        await invoke(ACTOR[k],t,'confirm',args)
        await invoke(ACTOR[k],t,'confirm',args,'AlreadySubmittedOrConfirmed')
      }
      for(const [who,key,token] of [[OWNER,1,0x2101],[OWNER,2,0x2202],[OTHER,1,0x2102],[OTHER,2,0x2201]])
        await invoke(who,518402,'redeem',[pool(key),addr(token)])
      const out=await invoke(0x1003,518402,'summary',row)
      assert.equal(out.length,20)
      const result=Array.from(out,v=>{
        assert.ok(v>=0n && v<9007199254740992n)
        return Number(v)
      })
      assert.equal(log.length,12)
      raw.push({row,result,log})
    } finally {
      await vm.stateManager.revert()
    }
  }
  fs.writeFileSync(output,JSON.stringify({family,entry,compiler:solc.version(),fork:'shanghai',
    programs:{[entry]:sha(creation)},files,source:sha(code),fixture:code,
    assembler:sha(fs.readFileSync(path.join(__dirname,'reference.cjs'))),
    runner:sha(fs.readFileSync(__filename)),selectors,topics,expiry:E,setup,raw}))
}
main().catch(e=>{console.error(String(e.stack).slice(0,1650));process.exitCode=1})
