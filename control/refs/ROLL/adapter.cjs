'use strict'
const assert = require('node:assert/strict')
const day = 86400, week = 7*day, open = 16*week, due = 17*week
const unit = 10n**18n, tick = 10n**12n, reward = 86400n*tick
const part = 100n*unit
const scaled = (x,q) => {
  assert.ok(x >= 0n && x%q === 0n && x/q <= 10000n)
  return Number(x/q)
}
module.exports = {family:'ROLL',start:2800n*604800n,setup}

async function setup({A,B,C,tag,START,deploy,installToken,call,why}) {
  const a = tag(A), b = tag(B), c = tag(C)
  const l = await deploy('CvxLockerV2',[],'CvxLockerV2.sol')
  const locker = tag(l.address)
  const token = (await call(l,C,0,'stakingToken')).out[0]
  const cvx = await installToken(token)
  const r = await deploy('RollToken'), rewardToken = tag(r.address)
  const proxy = await deploy('RollProxy',[locker,token])
  const lens = await deploy('RollRead',[locker,rewardToken,a,b])
  const stamp = offset => START+BigInt(offset)
  const read = async at => {
    const m = Array.from((await call(lens,C,at,'readState')).out[0])
    assert.equal(m.length,28)
    assert.equal(m[6]+m[7],part)
    assert.equal(m[16]+m[17],m[18])
    assert.equal(m[18],m[19])
    assert.equal(m[7]+m[20],m[18])
    assert.equal(m[24],m[7])
    assert.equal(m[25],m[20])
    assert.equal(m[20],part)
    assert.equal(m[21],part)
    assert.equal(m[12]+m[13]+m[14]+m[15],196n*reward)
    return m
  }
  function events(op,names) {
    const es = op.logs.map(([addr,topics,data])=>{
      assert.equal(addr.toLowerCase(),locker)
      const e = l.iface.parseLog({topics,data})
      assert.ok(e)
      return e
    })
    assert.deepEqual(es.map(e=>e.name),names)
    return es
  }
  async function notify(at,n) {
    const op = await call(l,C,at,'notifyRewardAmount',[rewardToken,n])
    const [e] = events(op,['RewardAdded'])
    assert.equal(e.args[0].toLowerCase(),rewardToken)
    assert.equal(e.args[1],n)
  }
  async function enter(who,at) {
    const op = await call(l,who,at,'lock',[tag(who),part,0])
    const [e] = events(op,['Staked'])
    assert.equal(e.args[0].toLowerCase(),tag(who))
    assert.deepEqual(Array.from(e.args.slice(1)),[stamp(at+week),part,part,part])
  }
  async function process(at,relock) {
    const op = await call(l,A,at,'processExpiredLocks',[relock])
    const [e,newLock] = events(op,relock?['Withdrawn','Staked']:['Withdrawn'])
    assert.equal(e.args[0].toLowerCase(),a)
    assert.equal(e.args[1],part)
    assert.equal(e.args[2],relock)
    if (relock) {
      assert.equal(newLock.args[0].toLowerCase(),a)
      assert.deepEqual(Array.from(newLock.args.slice(1)),[stamp(at),part,part,part])
    }
  }
  async function claim(who,at) {
    const op = await call(l,who,at,'getReward(address,bool)',[tag(who),false])
    if (op.logs.length === 0) return 0n
    const [e] = events(op,['RewardPaid'])
    assert.equal(e.args[0].toLowerCase(),tag(who))
    assert.equal(e.args[1].toLowerCase(),rewardToken)
    return e.args[2]
  }
  await call(l,C,0,'setStakingContract',[tag(proxy.address)])
  await call(l,C,0,'addReward',[rewardToken,c,false])
  for (const who of [A,B]) {
    await call(cvx,C,0,'seed',[tag(who),part])
    await call(cvx,who,0,'approve',[locker,2n*part])
  }
  await call(r,C,0,'seed',[c,196n*reward])
  await call(r,C,0,'approve',[locker,196n*reward])
  await enter(A,0)
  await enter(B,week)
  assert.equal((await call(l,C,week,'userLocks',[a,0])).out[2],stamp(due))
  assert.equal((await call(l,C,week,'userLocks',[b,0])).out[2],stamp(due+week))
  await notify(open,98n*reward)
  const init = await read(open)
  assert.equal(init[0],stamp(due))
  assert.equal(init[1],14n*tick)
  assert.equal(init[11],stamp(due))
  assert.deepEqual(init.slice(12,16),[0n,0n,98n*reward,98n*reward])
  return async row => {
    assert.ok(row.length === 2 && row.every(Number.isInteger))
    const [t,s] = row
    assert.ok(1 <= t && t <= 6 && 0 <= s && s < 32)
    const k = s%8, mode = Math.floor(s/8)
    if (k > 0) await notify(open+t*day,14n*BigInt(k)*reward)
    const before = await read(due-1)
    const rejected = await call(l,A,due-1,'processExpiredLocks',[false],true)
    assert.equal(rejected.ok,false)
    assert.equal(why(rejected),'no exp locks')
    assert.deepEqual(rejected.logs,[])
    assert.deepEqual(await read(due-1),before)
    const maturity = await read(due)
    assert.equal(maturity[8],0n)
    assert.equal(maturity[10],part)
    if (mode !== 1) await process(due,mode === 2)
    if (mode === 3) await enter(A,due)
    const first = await claim(A,due)
    const mid = await read(due)
    assert.equal(mid[12],first)
    assert.equal(first,maturity[26])
    assert.equal(mid[26],0n)
    assert.equal(mid[4],mid[3])
    const finish = Number(mid[0]-START)
    assert.ok(finish >= due && finish < due+week)
    if (mode === 1) await process(finish,false)
    const late = await claim(A,finish)
    const other = await claim(B,finish)
    const end = await read(finish)
    assert.equal(end[12],first+late)
    assert.equal(end[13],other)
    assert.deepEqual([end[5],end[23],end[26],end[27]],[0n,0n,0n,0n])
    assert.equal(end[2],end[0])
    assert.equal(end[0],mid[0])
    assert.equal(end[14],0n)
    const term = mid[11] > stamp(due) ? mid[11]-stamp(due) : 0n
    return [Number(!rejected.ok),scaled(mid[1],tick),scaled(mid[0]-stamp(open),BigInt(day)),
            scaled(mid[12],reward),...mid.slice(6,11).map(x=>scaled(x,unit)),scaled(term,BigInt(week)),
            scaled(end[12]-mid[12],reward),scaled(end[12],reward),scaled(end[13],reward),
            scaled(end[6],unit),scaled(end[14],reward)]
  }
}
