'use strict'
const fs = require('node:fs')
const path = require('node:path')
const assert = require('node:assert/strict')
const {createHash} = require('node:crypto')
const {Address,bytesToHex} = require('@ethereumjs/util')
const {Interface,getCreateAddress} = require('ethers')
const read = p => fs.readFileSync(path.join(__dirname,p))
const sha = b => createHash('sha256').update(b).digest('hex')
const L = 66716160n, N = L * 16n, Q = 1n << 96n
const stop = i => Q - Q / 512n * BigInt(i)
const pathFactory = 'LFO/v3/UniswapV3Factory.sol'
const pathPool = 'LFO/v3/UniswapV3Pool.sol'
const account = t => t.address.toString()

function fixture(files, solc) {
  assert.equal(process.env.GITHUB_ACTIONS,'true')
  assert.match(solc.version(),/^0\.7\.6\+commit\.7338295f\./)
  const sources = JSON.parse(read('../../sources.json')).filter(s => /^LFO[0-9]{2}$/.test(s.id))
  assert.equal(sources.length,33)
  for (const s of sources) {
    assert.match(s.locator,/^[A-Za-z0-9_/]+\.sol$/)
    const b = read('v3/'+s.locator)
    assert.equal(sha(b),s.raw_sha256)
    assert.equal(b.length,s.bytes)
  }
  for (const name of ['Fixture.sol','lead.json','lfo-run.cjs','v3/LICENSE']) files['LFO/'+name] = sha(read(name))
  return read('Fixture.sol').toString('utf8')
}

async function executor({deploy,get,call,why,C,vm,log,programs}) {
  const factory = await deploy('UniswapV3Factory',[],pathFactory)
  const coins = [await deploy('LfoCoin'),await deploy('LfoCoin')]
  coins.sort((a,b) => account(a)<account(b)?-1:1)
  const [a,b] = coins.map(account)
  const poolABI = new Interface(get('UniswapV3Pool',pathPool).abi)
  async function create(fee) {
    const p = await call(factory,C,0,'createPool',[a,b,fee])
    const t = {address:Address.fromString(p.out[0]),iface:poolABI}
    await call(t,C,0,'initialize',[Q])
    return t
  }
  const m = await create(3000), s = await create(500)
  const pair = [account(m),account(s)]
  const maker = await deploy('LfoAccount',[...pair,false])
  const holder = await deploy('LfoAccount',[...pair,true])
  const roles = {factory:account(factory),a,b,main:account(m),side:account(s),
    maker:account(maker),holder:account(holder)}
  assert.equal(roles.factory,getCreateAddress({from:C.toString(),nonce:0}).toLowerCase())
  assert.equal(new Set(Object.values(roles)).size,7)
  const types = {createPool:factory.iface,initialize:poolABI,deposit:holder.iface,
    pull:holder.iface,trade:holder.iface,snapshot:holder.iface}
  const selectors = Object.fromEntries(Object.entries(types).map(([name,iface]) =>
    [name,iface.getFunction(name).selector]))
  const events = Object.fromEntries(['Mint','Burn','Collect','Swap','Initialize','PoolCreated','Transfer'].map(
    name=>[name,(name==='PoolCreated'?factory.iface:name==='Transfer'?coins[0].iface:poolABI).getEvent(name).topicHash]))
  log[0].lfo = {roles,selectors,events}
  for(const [name,t] of Object.entries({Factory:factory,Main:m,Side:s,Coin0:coins[0],Coin1:coins[1],Holder:holder,Maker:maker})){
    const code = bytesToHex(await vm.stateManager.getContractCode(t.address))
    assert.ok(code.length > 100)
    programs['lfoRuntime'+name] = sha(code.slice(2))
  }
  const readState = async t=>Array.from((await call(holder,C,t,'snapshot')).out[0])
  await call(maker,C,1,'deposit',[false,L])
  await call(maker,C,1,'deposit',[true,L])
  await call(holder,C,1,'deposit',[false,N])
  await call(maker,C,2,'trade',[false,true,stop(1)])
  await call(maker,C,3,'trade',[false,false,Q])
  const poke = await call(holder,C,4,'pull',[0])
  assert.ok(poke.out[0]===0n && poke.out[1]===0n && poke.out[2]>0n && poke.out[3]>0n)
  const start = await readState(4)
  assert.deepEqual(start.slice(2,7),[3000n,Q,Q,L+N,L])
  await vm.stateManager.checkpoint()
  const baseline = (await call(holder,C,5,'pull',[N])).out
  const wallet = await readState(5)
  await vm.stateManager.revert()
  assert.deepEqual(await readState(4),start)
  return async ([u,k]) => {
    assert.ok(Number.isSafeInteger(u) && Number.isSafeInteger(k) && u>=0 && u<100000 && k>=0 && k<36)
    const r = u<=16 ? BigInt(u)*L : u%2===0 ? BigInt((u-16)/2) : N-BigInt((u-15)/2)
    const i = Math.floor(k%9/3), j=k%3, first=Math.floor(k/9)%2
    const fail = k>=18
    if(fail){
      const f = await call(holder,C,5,'pull',[N+1n],true)
      assert.equal(f.ok,false)
      assert.equal(why(f),'LS')
      assert.equal(f.logs.length,0)
      assert.deepEqual(await readState(5),start)
    }
    let p0=0n,p1=0n,earned=0n
    async function take(z){
      if(z===0n) return
      const [x,y,c,d] = (await call(holder,C,5,'pull',[z])).out
      assert.ok(c>=x && d===y)
      p0+=x; p1+=y; earned+=c-x
    }
    async function sell(second,level){
      if(!level) return [0n,0n]
      return (await call(holder,C,5,'trade',[second,true,stop(level)])).out
    }
    let other
    if(first) other=await sell(true,j)
    await take(N-r)
    const own=await sell(false,i)
    await take(r)
    if(!first) other=await sell(true,j)
    const end=await readState(5)
    assert.deepEqual(end.slice(5,7),[L,L])
    assert.equal(end[11]+end[14]+end[15],0n)
    assert.equal(end[0],start[0]+p0+earned-own[0]-other[0])
    assert.equal(end[1],start[1]+p1+own[1]+other[1]-(end[2]-start[2]))
    const result=[Number(fail),first,r,...own,...other,earned,
      p0+1n-baseline[0],baseline[1]-p1,wallet[0]-end[0],end[1]+4002n-wallet[1],
      (end[2]-start[2])/1000n].map(Number)
    assert.ok(result.every(x=>Number.isSafeInteger(x)&&x>=0))
    return result
  }
}
module.exports={fixture,executor}
