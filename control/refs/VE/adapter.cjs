'use strict'
const assert = require('node:assert/strict')
const hour = 3600, expiry = 10*hour, end = expiry+100*hour
const W = 10n**18n, U = BigInt(hour)*10n**12n
const scaled = (x,q) => {
  assert.ok(x >= 0n && x%q === 0n && x/q <= 10000n)
  return Number(x/q)
}
module.exports = {family:'VE',start:2800n*604800n-BigInt(expiry),setup}

async function setup({A,B,C,tag,START,deploy,call}) {
  const a = tag(A), b = tag(B), c = tag(C)
  const lp = await deploy('VeAsset'), r = await deploy('VeReward')
  const v = await deploy('VotingEscrow',[tag(r.address),'Vote','ve','1'],'VotingEscrow.vy')
  const controller = await deploy('VeController',[tag(v.address)])
  const m = await deploy('Minter',[tag(r.address),tag(controller.address)],'Minter.vy')
  const g = await deploy('LiquidityGaugeV3',[tag(lp.address),tag(m.address),c],'gauges/LiquidityGaugeV3.vy')
  const gauge = tag(g.address), minter = tag(m.address)
  const lens = await deploy('VeRead',[gauge,minter,tag(v.address),tag(r.address),tag(lp.address),a,b])
  const stamp = t => START+BigInt(t)
  await call(controller,C,0,'add',[gauge])
  await call(r,C,0,'setMinter',[minter])
  await call(r,C,0,'seed',[a,W])
  await call(r,A,0,'approve',[tag(v.address),W])
  await call(v,A,0,'create_lock',[W,stamp(expiry)])
  assert.equal((await call(v,C,0,'locked__end',[a])).out[0],stamp(expiry))
  const point = (await call(v,C,0,'user_point_epoch',[a])).out[0]
  assert.equal(point,1n)
  assert.equal((await call(v,C,0,'user_point_history__ts',[a,point])).out[0],START)
  for (const [user,n] of [[B,1000n*W],[A,100n*W]]) {
    await call(lp,C,0,'seed',[tag(user),n])
    await call(lp,user,0,'approve',[gauge,n])
    await call(g,user,0,'deposit(uint256)',[n])
  }
  const read = async at => {
    const z = Array.from((await call(lens,C,at,'readState')).out[0])
    assert.equal(z.length,21)
    assert.equal(z[0],z[1])
    assert.equal(z[2]+z[3],z[4])
    assert.equal(z[3],400n*W)
    assert.deepEqual(z.slice(14,17),[100n*W,1000n*W,1100n*W])
    assert.equal(z[12],W)
    assert.equal(z[8],z[10])
    assert.equal(z[9],z[11])
    assert.equal(z[10]+z[11]+z[12],z[13])
    assert.ok(z[6] >= z[8] && z[7] >= z[9])
    return z
  }
  const opening = await read(0)
  assert.ok(opening[0] > 0n)
  assert.equal(opening[2],100n*W)
  assert.equal(opening[5],START)
  assert.equal(opening[13],W)
  function parse(log,contract,name) {
    const [addr,topics,data] = log
    assert.equal(addr.toLowerCase(),tag(contract.address))
    const e = contract.iface.parseLog({topics,data})
    assert.ok(e && e.name === name)
    return e.args
  }
  function checkRefresh(op,who,z) {
    const f = parse(op.logs[0],g,'UpdateLiquidityLimit')
    const i = who === A ? 0 : 1
    assert.equal(f[0].toLowerCase(),tag(who))
    assert.deepEqual(Array.from(f.slice(1)),[z[14+i],z[16],z[2+i],z[4]])
  }
  const mint = async (who,at,old) => {
    const op = await call(m,who,at,'mint',[gauge])
    const z = await read(at)
    const i = who === A ? 0 : 1
    const paid = z[10+i]-old[10+i]
    assert.equal(z[6+i],z[8+i])
    assert.equal(z[5+15*i],stamp(at))
    assert.ok(paid >= 0n)
    checkRefresh(op,who,z)
    assert.equal(op.logs.length,paid > 0n ? 2 : 1)
    if (paid > 0n) {
      const e = parse(op.logs[1],m,'Minted')
      assert.equal(e[0].toLowerCase(),tag(who))
      assert.equal(e[1].toLowerCase(),gauge)
      assert.equal(e[2],z[8+i])
    }
    return z
  }
  return async row => {
    assert.ok(row.length === 2 && row.every(x=>Number.isInteger(x) && x >= 0 && x <= 100))
    const [claim,kick] = row
    const before = await read(expiry-1)
    assert.ok(before[0] > 0n)
    const early = await call(g,C,expiry-1,'kick',[a],true)
    assert.equal(early.ok,false)
    assert.equal(early.error,'revert')
    assert.deepEqual(early.logs,[])
    assert.deepEqual(await read(expiry-1),before)
    const quote = await call(g,C,expiry,'claimable_tokens',[a])
    const atExpiry = await read(expiry)
    assert.deepEqual(quote.logs,[])
    assert.equal(quote.out[0],atExpiry[6]-atExpiry[8])
    assert.equal(quote.out[0],110n*U)
    assert.equal(atExpiry[0],0n)
    assert.equal(atExpiry[5],stamp(expiry))
    assert.deepEqual(atExpiry.slice(2,5),before.slice(2,5))
    let first, reset, kickOp, last = atExpiry
    const order = kick <= claim ? ['kick','mint'] : ['mint','kick']
    for (const action of order) {
      if (action === 'mint') {
        first = await mint(A,expiry+hour*claim,last)
        last = first
      } else {
        const at = expiry+hour*kick
        kickOp = await call(g,C,at,'kick',[a],true)
        const after = await read(at)
        if (kickOp.ok) {
          assert.equal(kickOp.logs.length,1)
          checkRefresh(kickOp,A,after)
          assert.equal(after[5],stamp(at))
          assert.equal(after[10],last[10])
        } else {
          assert.equal(kickOp.error,'revert')
          assert.deepEqual(kickOp.logs,[])
          assert.deepEqual(after,last)
        }
        last = after
      }
      if (!reset && last[2] < atExpiry[2]) reset = last
    }
    assert.ok(reset)
    const closing = await mint(A,end,last)
    const both = await mint(B,end,closing)
    const remainder = await call(g,C,end,'claimable_tokens',[a])
    const final = await read(end)
    assert.deepEqual(remainder.logs,[])
    assert.equal(remainder.out[0],final[6]-final[8])
    assert.equal(final[17],final[18])
    assert.equal(final[10],both[10])
    assert.equal(final[11],both[11])
    assert.equal(final[10]+final[11],BigInt(end)*55n*10n**12n)
    return [Number(!early.ok),scaled(atExpiry[10],U),scaled(atExpiry[2],W),scaled(atExpiry[4],W),
            Number(kickOp.ok),scaled(reset[5]-stamp(expiry),BigInt(hour)),scaled(reset[6],U),
            scaled(reset[2],W),scaled(reset[4],W),scaled(first[10],U),scaled(final[10]-first[10],U),
            scaled(final[10],U),scaled(final[11],U),scaled(final[8],U),scaled(remainder.out[0],U)]
  }
}
