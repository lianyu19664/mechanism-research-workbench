'use strict'
const fs = require('node:fs')
const assert = require('node:assert/strict')
const crypto = require('node:crypto')
const path = require('node:path')
const [family,input,output] = process.argv.slice(2)
assert.equal(process.env.GITHUB_ACTIONS,'true')
assert.equal(family,'DFX')
const file = name => fs.readFileSync(path.join(__dirname,name))
const read = name => JSON.parse(file(name))
const hash = name => crypto.createHash('sha256').update(file(name)).digest('hex')
const lock = read('lock.json'), files = {'lock.json':hash('lock.json')}
for (const key of Object.keys(lock.files)) {
  files[key] = hash(key)
  assert.equal(files[key],lock.files[key])
}
const table = read('rules.json')
const t = table.synthetic
const [linear,inverse,fixing] = table.facts.map(f=>f.parameters)
const whole = n => { assert(Number.isSafeInteger(n)); return n===0 ? 0 : n }
function settleTrack(row) {
  const [s,p] = row
  assert(row.length===2 && row.every(Number.isSafeInteger))
  assert(500<=s && s<=1600 && 16*s<=p && p<=25*s)
  const S=s*t.priceUnits[0], P=p*t.priceUnits[1]
  const log=[['fix',fixing.startUtc,fixing.endUtc,fixing.sampleSeconds,S]]
  const legs=[]
  // Generated futures enter at strike. Keep quantities in 0.1 BTC for
  // linear futures exposures and in whole USD for inverse futures.
  for (const inv of [false,true]) {
    const qty=inv ? t.inverseTenths : t.linearTenths
    const spec=inv ? inverse : linear
    for (const [j,K] of t.strikes.entries()) {
      const amount=qty[j]*(inv ? spec.btcMultiplier : spec.multiplier)
      assert(Math.abs(amount)*10>=spec.minHundredths)
      const itm=S>K
      const position=whole(itm ? (inv ? amount*K/10 : amount) : 0)
      // Inverse PnL is USD notional times (1/K - 1/S) BTC.
      // Report in 10s units per BTC, so the denominator S cancels.
      const payoff=whole(inv ? position*(S-K)*10/(K*100) : position*(S-K)/5)
      log.push([spec.currency,K,amount,itm,position,payoff])
      legs.push(payoff)
    }
  }
  const cash=2*t.startUSDC+legs[0]+legs[1], coin=legs[2]+legs[3]
  assert(cash>=0 && coin>=0)
  log.push(['credited',cash,coin])
  const sale=whole(coin*P/5)
  const total=cash*s+sale
  log.push(['sellAll',P,sale,total])
  const due=whole(Math.max(2*t.floorUSDC,t.participationTenths*P/5))
  const gap=total-s*due
  log.push(['obligation',due,gap])
  // Relaxed benchmarks use both endpoints to fund a fixed cash or coin leg.
  const cash82=4500000
  const buyLow=whole((82*t.floorUSDC-cash82)*p/16)
  const buyHigh=whole(41*t.participationTenths*s*p-cash82*p/25)
  const invGap=cash82*s+Math.max(buyLow,buyHigh)-41*due*s
  const fixedB=6
  const held=Math.max(2*t.floorUSDC-fixedB*16*s,(t.participationTenths-fixedB)*25*s)
  const linGap=held+fixedB*p-due
  log.push(['benchmarks',invGap,linGap])
  return {row,log,result:[...legs,cash,coin,due,total,gap,invGap,linGap].map(whole)}
}
const known=read('known.json')
const raw=JSON.parse(fs.readFileSync(input)).map(settleTrack)
assert.deepEqual(raw.slice(0,known.witness.length).map(x=>x.row),known.witness)
for (const point of known.cases) {
  const r=raw.find(x=>x.row[0]===point.input[0] && x.row[1]===point.input[1])
  assert.deepEqual(r.result,point.expect)
}
const source=files['run.cjs']
const programs={settleTrack:source,ruleTable:files['rules.json']}
fs.writeFileSync(output,JSON.stringify({raw,setup:t,programs,source,files,
  compiler:'Node '+process.version,fork:'deribit-fixed-then-sold'}))
