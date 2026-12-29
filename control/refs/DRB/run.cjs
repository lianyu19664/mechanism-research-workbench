'use strict'
const fs = require('node:fs')
const assert = require('node:assert/strict')
const crypto = require('node:crypto')
const path = require('node:path')
const [family, input, output] = process.argv.slice(2)
assert.equal(process.env.GITHUB_ACTIONS, 'true')
assert.equal(family, 'DRB')
const bytes = name => fs.readFileSync(path.join(__dirname, name))
const read = name => JSON.parse(bytes(name))
const sha = name => crypto.createHash('sha256').update(bytes(name)).digest('hex')
const lock = read('lock.json')
const files = {'lock.json':sha('lock.json')}
for (const [name,digest] of Object.entries(lock.files)) {
  files[name] = sha(name)
  assert.equal(files[name], digest)
}
const params = n => read('DRB0' + n + '.json').parameters
const rule = params(4)
const K = 75000
const lot = params(2).usdPerContract
const unit = K / lot
const k = 10000
const setup = {
  K, k, unit, expiryRule:params(1).fromExpiry, fixing:params(3),
  settlement:'aggregate conversions, then clip to old position',
  denominator:'7500*s', transmitted:false
}
assert.equal(params(5).distinctExpiries, true)
// Positive amounts are sales. Futures are USD short, cash is BTC paid.
const strategies = [
  [4,0,0,0,0,0], [2,2,0,0,150000,0], [2,2,1,-1,0,1],
  [3,1,0,0,75000,0], [2,2,2,-2,-150000,2]
]
const safe = x => { assert(Number.isSafeInteger(x)); return x }
function run(row) {
  const [s, tag] = row
  assert.equal(row.length,2)
  assert(Number.isSafeInteger(s) && s > 0 && s <= 40000)
  assert(Number.isSafeInteger(tag) && tag >= 0 && tag < 100000)
  const [c,p,u,v,usd,cash] = strategies[Math.floor(tag % 10 / 2)]
  assert([c,p,u,v].reduce((t,n) => t+Math.max(n,0),0) <= params(6).optionShortLimitBtc)
  assert(Math.abs(usd) <= params(2).standardLimitUsd)
  const original = safe(usd / lot)
  const premium = (u || v) && tag >= 10 ? 10000 + Math.floor(tag / 10) : 0
  const log = []
  let converted = 0, gross = original * (s-k) + cash * unit * s
  const fees = [0,0]
  for (const [j,side,sales] of [[1,'C',c],[1,'P',p],[2,'C',u],[2,'P',v]]) {
    const direction = side === 'C' ? 1 : -1
    const gain = direction * (s-j*k)
    const itm = gain > 0
    const qty = sales * params(1).btcMultiplier
    const lots = itm ? safe(direction * qty * (j*K) / lot) : 0
    const pay = safe(lots * (s-j*k) / j)
    const fee = itm ? safe(Math.min(rule.optionSats*s, rule.valueCapPerBtc*gain) * unit * Math.abs(qty)) : 0
    log.push([side,j*K,sales,itm,lots,pay,fee])
    gross += pay
    converted += lots
    fees[j-1] += fee
  }
  // Conversions on an existing opposite position extinguish old lots first.
  const crossed = Math.sign(original)*Math.sign(converted) < 0
  const retained = Math.abs(original) - (crossed ? Math.min(Math.abs(original),Math.abs(converted)) : 0)
  const isQuarter = tag % 2 === 1
  const futureFee = retained * (isQuarter ? rule.quarterSats : rule.weeklySats) * k
  log.push(['expiry',isQuarter,original,cash,converted,retained,futureFee,premium])
  const total = fees[0] + fees[1] + futureFee + premium*unit*s
  return {row,log,result:[gross,converted,retained,...fees,futureFee,premium,total].map(safe)}
}
const raw = JSON.parse(fs.readFileSync(input)).map(run)
const known = read('known.json')
assert.deepEqual(raw.slice(0,known.witness.length).map(r=>r.row),known.witness)
for (const v of known.cases) {
  const receipt = raw.find(r => r.row[0]===v.input[0] && r.row[1]===v.input[1])
  assert.deepEqual(receipt.result,v.expect)
}
const programs = {DrbInverseRules:files['run.cjs']}
fs.writeFileSync(output,JSON.stringify({raw,files,programs,setup,source:files['DRB01.json'],
  fork:'deribit-inverse-20260801',compiler:'Node '+process.version}))
