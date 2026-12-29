'use strict'
const assert = require('node:assert/strict')
const {Account} = require('@ethereumjs/util')
const {id} = require('ethers')
const ETH = 10n ** 18n, CENT = ETH / 100n, WHEN = 1000000
const addr = c => c.address.toString()
function units(x) {
  assert.ok(x >= 0n && x % CENT === 0n && Number.isSafeInteger(Number(x / CENT)))
  return Number(x / CENT)
}
function events(c, op, name) {
  return op.logs.filter(l => l[0].toLowerCase() === addr(c))
    .map(l => c.iface.parseLog({topics:l[1],data:l[2]}))
    .filter(e => e && e.name === name).map(e => e.args)
}
async function init({A,B,C,deploy,call,vm,why,START}) {
  assert.equal(process.env.GITHUB_ACTIONS,'true')
  for (const [user,amount] of [[A,100n],[B,56n]]) {
    await vm.stateManager.putAccount(user,Account.fromAccountData({balance:amount*ETH}))
  }
  const store = await deploy('RPStore'), vault = await deploy('RPVault')
  const upstream = (name,dir) => deploy(name,[addr(store)],'rp/contract/'+dir+'/'+name+'.sol')
  const token = await upstream('RocketTokenRETH','token')
  const queue = await upstream('RocketMinipoolQueue','minipool')
  const register = (name,c) => call(store,C,0,'register',[name,addr(c)])
  for (const key of ['rocketNetworkBalances','rocketDAOProtocolSettingsNetwork',
      'rocketDAOProtocolSettingsDeposit','rocketDAOProtocolSettingsMinipool','addressQueueStorage']) {
    await register(key,store)
  }
  await register('rocketTokenRETH',token)
  await register('rocketVault',vault)
  await register('rocketMinipoolQueue',queue)
  const pool = await upstream('RocketDepositPool','deposit')
  await register('rocketDepositPool',pool)
  await call(vault,C,0,'bind',[addr(pool)])
  const node = await deploy('RPNode',[addr(pool),addr(queue)])
  await register('rocketNodeDeposit',node)
  const read = async (c,t,f,args=[]) => (await call(c,C,t,f,args)).out[0]
  const cash = (who,t) => read(store,t,'cash',[who])
  const join = t => call(node,B,t,'join',[],false,8n*ETH)
  const holder = A.toString(), operator = B.toString()
  const joinEvent = (op,t) => {
    const queued = events(queue,op,'MinipoolEnqueued')
    assert.equal(queued.length,1)
    assert.equal(queued[0][1],id('minipools.available.variable'))
    assert.equal(queued[0][2],START+BigInt(t))
    return queued[0][0].toLowerCase()
  }
  assert.equal(await cash(holder,0),100n*ETH)
  assert.equal(await cash(operator,0),56n*ETH)
  assert.equal(await read(token,0,'totalSupply'),0n)
  assert.equal(await read(token,0,'balanceOf',[holder]),0n)
  assert.equal(await read(store,0,'getTotalETHBalance'),0n)
  assert.equal(await read(store,0,'getTotalRETHSupply'),0n)
  const deposit = await call(pool,A,0,'deposit',[],false,100n*ETH)
  const minted = events(token,deposit,'TokensMinted')[0]
  const issue = events(token,deposit,'Transfer')[0]
  const receipt = events(pool,deposit,'DepositReceived')[0]
  assert.equal(deposit.logs.length,3)
  assert.equal(BigInt(issue[0]),0n)
  assert.equal(issue[1].toLowerCase(),holder)
  assert.equal(issue[2],100n*ETH)
  assert.equal(minted[0].toLowerCase(),holder)
  assert.deepEqual(Array.from(minted).slice(1),[100n*ETH,100n*ETH,START])
  assert.equal(receipt[0].toLowerCase(),holder)
  assert.deepEqual(Array.from(receipt).slice(1),[100n*ETH,START])
  assert.equal(await cash(holder,0),0n)
  assert.equal(await read(token,0,'balanceOf',[holder]),100n*ETH)
  assert.equal(await read(token,0,'totalSupply'),100n*ETH)
  assert.equal(await read(pool,0,'getBalance'),100n*ETH)
  const minis = []
  for (let j=1;j<=4;j++) {
    const op = await join(j)
    const mini = joinEvent(op,j)
    const picked = events(queue,op,'MinipoolDequeued')[0]
    const funded = events(pool,op,'DepositAssigned')[0]
    assert.equal(op.logs.length,3)
    assert.equal(picked[0].toLowerCase(),mini)
    assert.equal(funded[0].toLowerCase(),mini)
    assert.equal(funded[1],31n*ETH)
    assert.equal(await cash(mini,j),32n*ETH)
    assert.equal(await read(pool,j,'getBalance'),BigInt(100-24*j)*ETH)
    assert.equal(await read(pool,j,'getNodeBalance'),0n)
    assert.equal(await read(queue,j,'getLength'),0n)
    minis.push(mini)
  }
  assert.equal(new Set(minis).size,4)
  const settle = await call(node,B,WHEN-2,'settleThree',[addr(token)])
  const paidBack = events(token,settle,'EtherDeposited')
  assert.equal(settle.logs.length,3)
  assert.deepEqual(paidBack.map(v=>v[0].toLowerCase()),minis.slice(0,3))
  assert.deepEqual(paidBack.map(v=>v[1]),[24n*ETH,24n*ETH,24n*ETH])
  for (const [j,mini] of minis.entries()) {
    assert.equal(await cash(mini,WHEN-2),(j===3?32n:8n)*ETH)
  }
  await call(store,C,WHEN-1,'publish')
  assert.equal(await cash(addr(token),WHEN-1),72n*ETH)
  assert.equal(await read(token,WHEN-1,'getCollateralRate'),72n*CENT)
  assert.equal(await read(token,WHEN-1,'getExchangeRate'),ETH)
  assert.equal(await read(store,WHEN-1,'getTotalETHBalance'),100n*ETH)
  assert.equal(await read(store,WHEN-1,'getTotalRETHSupply'),100n*ETH)
  assert.equal(await cash(operator,WHEN-1),24n*ETH)
  const sample = async q => {
    const v = await read(pool,WHEN,'getBalance')
    const nodeBalance = await read(pool,WHEN,'getNodeBalance')
    const capacity = await read(queue,WHEN,'getEffectiveCapacity')
    const liquid = await read(token,WHEN,'getTotalCollateral')
    const direct = await cash(addr(token),WHEN)
    const shares = await read(token,WHEN,'balanceOf',[A.toString()])
    const quote = await read(token,WHEN,'getEthValue',[q])
    const wallet = await cash(A.toString(),WHEN)
    const supply = await read(token,WHEN,'totalSupply')
    assert.equal(wallet,0n)
    assert.equal(shares,100n*ETH)
    assert.equal(supply,shares)
    assert.equal(quote,q)
    assert.equal(await cash(addr(vault),WHEN),v)
    const excess = await read(pool,WHEN,'getExcessBalance')
    assert.equal(direct+excess,liquid)
    const burn = await call(token,A,WHEN,'burn',[q],true)
    const paid = (await cash(A.toString(),WHEN))-wallet
    const left = await read(token,WHEN,'balanceOf',[A.toString()])
    const total = await read(token,WHEN,'totalSupply')
    const current = await cash(addr(token),WHEN)
    const final = await read(pool,WHEN,'getBalance')
    assert.equal(await cash(addr(vault),WHEN),final)
    assert.equal(await read(pool,WHEN,'getNodeBalance'),nodeBalance)
    assert.equal(await read(queue,WHEN,'getEffectiveCapacity'),capacity)
    assert.equal(total,left)
    assert.equal(paid+current+final,direct+v)
    const draw = v-final
    assert.ok(draw>=0n && draw<=excess)
    assert.equal(draw,paid>direct ? paid-direct : 0n)
    if (burn.ok) {
      assert.equal(paid,quote)
      assert.equal(left+q,shares)
      const marked = events(token,burn,'TokensBurned')
      assert.equal(marked.length,1)
      assert.deepEqual(Array.from(marked[0]).map(String).map(s=>s.toLowerCase()),
        [A.toString(),String(q),String(paid),String(START+BigInt(WHEN))])
      const tx = events(token,burn,'Transfer')
      assert.equal(tx.length,1)
      assert.equal(tx[0][0].toLowerCase(),A.toString())
      assert.equal(BigInt(tx[0][1]),0n)
      assert.equal(tx[0][2],q)
      const fromPool = events(pool,burn,'ExcessWithdrawn')
      assert.equal(fromPool.length,Number(draw>0n))
      if (draw>0n) {
        assert.equal(fromPool[0][0].toLowerCase(),addr(token))
        assert.equal(fromPool[0][1],draw)
        assert.equal(events(token,burn,'EtherDeposited')[0][1],draw)
        assert.equal(current,0n)
      }
      assert.equal(burn.logs.length,draw>0n?4:2)
    } else {
      assert.equal(why(burn),'Insufficient ETH balance for exchange')
      assert.equal(burn.logs.length,0)
      assert.equal(paid,0n)
      assert.equal(left,shares)
      assert.equal(draw,0n)
      assert.equal(current,direct)
    }
    return {v,nodeBalance,capacity,liquid,direct,burn,paid,left,draw,current,final}
  }
  const fields = r => [...[r.v,r.nodeBalance,r.capacity,r.liquid].map(units),
    Number(r.burn.ok),...[r.paid,r.left,r.draw].map(units)]
  return async ([n,cents]) => {
    assert.ok(Number.isInteger(n) && n>=0 && n<=3)
    assert.ok(Number.isInteger(cents) && cents>=1 && cents<=10000)
    const q = BigInt(cents)*CENT
    const pending = []
    for (let j=0;j<n;j++) {
      const op = await join(WHEN)
      pending.push(joinEvent(op,WHEN))
      assert.equal(op.logs.length,1)
      assert.equal(events(pool,op,'DepositAssigned').length,0)
    }
    await vm.stateManager.checkpoint()
    const before = await sample(q)
    await vm.stateManager.revert()
    const recycle = await call(token,C,WHEN,'depositExcessCollateral')
    const deposits = events(pool,recycle,'DepositRecycled')
    assert.equal(deposits.length,1)
    assert.equal(deposits[0][0].toLowerCase(),addr(token))
    const transfer = deposits[0][1]
    const dequeued = events(queue,recycle,'MinipoolDequeued')
    const assigned = events(pool,recycle,'DepositAssigned')
    assert.equal(recycle.logs.length,1+2*assigned.length)
    assert.equal(dequeued.length,assigned.length)
    for (let j=0;j<assigned.length;j++) {
      assert.equal(dequeued[j][0],assigned[j][0])
      assert.equal(assigned[j][0].toLowerCase(),pending[j])
      assert.equal(assigned[j][1],31n*ETH)
    }
    const after = await sample(q)
    for (const [j,mini] of pending.entries()) {
      assert.equal(await cash(mini,WHEN),j<assigned.length?32n*ETH:ETH)
    }
    assert.equal(await cash(operator,WHEN),BigInt(24-8*n)*ETH)
    assert.equal(transfer,before.direct-after.direct)
    assert.equal(after.v+31n*ETH*BigInt(assigned.length),before.v+transfer)
    assert.equal(after.capacity+31n*ETH*BigInt(assigned.length),before.capacity)
    return [...fields(before),units(transfer),assigned.length,...fields(after),units(after.current),units(after.final)]
  }
}
module.exports = {init}
