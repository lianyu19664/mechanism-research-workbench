'use strict'
const fs = require('node:fs')
const path = require('node:path')
const {createHash} = require('node:crypto')
const ensure = (v, msg) => { if (!v) throw new Error('BGT_' + msg) }
const [family,input,output] = process.argv.slice(2)
ensure(process.env.GITHUB_ACTIONS === 'true' && family === 'BGT' && input && output, 'REMOTE_ARGS')
const read = n => fs.readFileSync(path.join(__dirname,n))
const digest = data => createHash('sha256').update(data).digest('hex')
const names = ['run.cjs','projection.py','known.json','rules.json','sources.json','proposal.json']
const files = Object.fromEntries(names.map(n => ['BGT/'+n,digest(read(n))]))
const rules = JSON.parse(read('rules.json'))
const sourceIDs = JSON.parse(read('sources.json')).map(s => s.id)
ensure(rules.schema === 'bitget-dogs-inventory/1' &&
       rules.translation.every(([id]) => sourceIDs.includes(id)),'RULES')
const P = rules.published, D = rules.conditional
const mapped = P.points * P.mapNumerator / P.mapDenominator
const invoice = P.points * P.pointPriceCents / 100
ensure(Number.isSafeInteger(mapped) && mapped === D.upper[1] && invoice === P.orderUSDT &&
       invoice * 100 === mapped * P.coinPriceCents && P.premarketBuyEligible === false &&
       Date.parse(P.deliveryUTC)-Date.parse(P.spotUTC) === 14400000,'HISTORY')

// Enumerate each mapping and both arrival states. For a fixed allocation k,
// moving one coin increases A and decreases B by exactly one. A state allows
// an interval of k if aggregate inventory suffices. Only early notice permits
// a different k in the two intervals. Intersect all resulting default ranges.
function window(H, early, K, r) {
  let left = 0, right = K
  for (let x=D.lo; x<=H; ++x) {
    let jointLow = 0, jointHigh = K
    for (let z=0; z<2; ++z) {
      const a = D.a - (z ? 0 : D.s)
      const b = x - (z ? D.s : 0)
      if (a+b+K < x+D.b) return null
      const low = Math.max(0,x-a-D.q)
      const high = Math.min(K,b+K-D.b)
      if (low > high) return null
      if (early) {
        left = Math.max(left,low-r)
        right = Math.min(right,high+r)
      } else {
        jointLow = Math.max(jointLow,low)
        jointHigh = Math.min(jointHigh,high)
      }
    }
    if (!early) {
      if (jointLow > jointHigh) return null
      left = Math.max(left,jointLow-r)
      right = Math.min(right,jointHigh+r)
    }
    if (left > right) return null
  }
  return [left,right]
}
function firstTrue(high, test) {
  let low = -1
  ensure(test(high),'UPPER')
  while (low+1 < high) {
    const mid = Math.floor((low+high)/2)
    if (test(mid)) high = mid
    else low = mid
  }
  return high
}
const cache = new Map()
function prices(H,r) {
  const key = String(H)+'/'+r
  if (cache.has(key)) return cache.get(key)
  const price = early => firstTrue(H+D.b, K => window(H,early,K,r) !== null)
  const blind=price(false), early=price(true)
  const u = window(H,false,blind,r)[0]
  ensure(window(H,true,early,r)[0] === u && early <= blind,'DEFAULT')
  cache.set(key,[blind,early,u])
  return [blind,early,u]
}
function reach(H,K) {
  // Only the endpoint rerouting cut. Static solvency is checked separately.
  const demandA = Math.max(0,H-(D.a-D.s)-D.q)
  const demandB = Math.max(0,D.b-(D.lo-D.s))
  return firstTrue(H+D.b, r => demandA-r <= K-demandB+r)
}
function ledger(row) {
  ensure(Array.isArray(row) && row.length===2 && row.every(Number.isSafeInteger),'PAIR')
  const [u,v] = row
  const tag = Math.floor(u/D.pathRadix)
  const H = D.upper[tag>>2], x = D.lo + u%D.pathRadix
  const K = D.budgets[Math.floor(v/D.rightsRadix)], r = v%D.rightsRadix
  ensure(u>=0 && tag<8 && x<=H && v>=0 && Number.isSafeInteger(K),'DOMAIN')
  const z=tag&1, early=!!(tag&2), signal=early ? z : -1
  const [blind,known,ideal] = prices(H,r), radius = reach(H,K)
  const start = Math.min(K,ideal)
  const log = [['map',P.points,x,invoice,P.depositUSDT,D.pendingBuy,0],
               ['reserve',H,K,r,start,K-start]]
  let proposal = Math.max(0,ideal-r)
  for (const state of (early ? [signal] : [0,1])) {
    const incoming = D.a - (state===0 ? D.s : 0)
    proposal = Math.max(proposal,x-incoming-D.q)
  }
  const k = Math.min(proposal,K)
  ensure(k>=0 && Math.abs(k-start)<=r,'DISPATCH')
  log.push(['dispatch',signal,k,K-k])
  const i = z ? 0 : D.s, j = D.s-i
  let A=D.a-i+k, B=x-j+(K-k), t=0
  log.push(['arrival',i,j,A,B])
  while (A<x && B>D.b && t<D.q) {
    ++A
    --B
    ++t
  }
  ensure(A+B===D.a+x-D.s+K,'CONSERVATION')
  const covered = K >= (early ? known : blind)
  ensure(!covered || (A>=x && B>=D.b),'COVER')
  const status = A<x ? 0 : B<D.b ? 1 : !covered ? 2 : 3
  log.push(['transfer',t,A,B],['due',x,D.b,A>=x,B>=D.b],
           ['cover',blind,known,radius,status])
  const result = [x,K,r,invoice,P.depositUSDT,blind,known,radius,start,k,t,A,B,status]
  ensure(result.every(Number.isSafeInteger),'INTEGER')
  return {row,log,result}
}
const rows = JSON.parse(fs.readFileSync(input,'utf8'))
ensure(Array.isArray(rows) && rows.length>0 && rows.length<=4096,'COUNT')
const setup = {historical:[P.points,mapped,invoice,P.depositUSDT],eligiblePending:0,
               spot:P.spotUTC,delivery:P.deliveryUTC}
const raw = rows.map(ledger)
fs.writeFileSync(output,JSON.stringify({family,fork:'bitget-dogs/1',compiler:'node:interval-ledger/1',
  files,programs:{BGT:files['BGT/run.cjs']},source:files['BGT/rules.json'],setup,raw}))
