'use strict'
const fs = require('node:fs')
const path = require('node:path')
const {createHash} = require('node:crypto')
const check = (ok,why) => { if (!ok) throw new Error('OIF_' + why) }
const hash = data => createHash('sha256').update(data).digest('hex')
const read = name => fs.readFileSync(path.join(__dirname,name))
const [family,input,output] = process.argv.slice(2)
check(family === 'OIF' && input && output, 'ARGS')
const names = ['rules.json','sources.json','proposal.json','known.json','run.cjs','projection.py']
const files = Object.fromEntries(names.map(n => ['OIF/'+n,hash(read(n))]))
const table = JSON.parse(read('rules.json'))
const sources = JSON.parse(read('sources.json'))
check(table.schema === 'oif-public-rules/1' && sources.length === 4,'RULES')
for (const [id] of table.translation) check(sources.some(s => s.id === id),'ANCHOR')
const P = table.conditional
const width = P.maxMark - P.minMark + 1
const stride = width * (2 * P.absRateBp + 1)
function exact(n,d) {
  check(Number.isSafeInteger(n) && Number.isSafeInteger(d) && d > 0 && n % d === 0,'CENT_GRID')
  return n/d
}
function decode(n) {
  const p = n % stride
  return [P.minMark + p % width, Math.floor(p/width) - P.absRateBp]
}
function unfold(u,v) {
  const a = decode(u), b = decode(v)
  const [m,r] = a, [n,s] = b
  const mid = Math.floor((m+n)/2)
  switch (Math.floor(u/stride)) {
    case 0: return [a,b,[n,-s],[m,-r]]
    case 1: return [a,b,[m,-r],[n,-s]]
    case 2: return [a,[m,-r],b,[n,-s]]
    case 3: return [a,b,[mid,-r],[m+n-mid,-s]]
    case 4: return [a,b,[m,-s],[n,-r]]
    case 5: return [a,a,b,[n,s+1]]
    default: throw new Error('OIF_LAYOUT')
  }
}
function value(price) {
  return price * P.baseUnits * P.multiplier * P.centPerUSDT
}
function book(row) {
  check(Array.isArray(row) && row.length === 2 && row.every(Number.isSafeInteger),'INPUT')
  const [u,v] = row
  check(0 <= u && u < 6*stride && 0 <= v && v < 8*stride,'RANGE')
  const ticks = unfold(u,v)
  const [x,y] = P.depositsCent[Math.floor(v/stride)]
  const bills = []
  const paid = []
  let net = 0, rates = 0, bad = 0
  for (const [m,r] of ticks) {
    if (m < P.minMark || m > P.maxMark || Math.abs(r) > P.absRateBp) bad++
    const fee = exact(value(m*P.markUnitUSDT)*r,P.bpDenominator)
    net += fee
    rates += r
    paid.push(net)
    bills.push(fee)
  }
  const prefix = [x,y,rates,net,...paid.slice(0,3)]
  if (bad || rates || net) {
    return {row,ticks,log:[['X',bad,rates,net]],result:[...prefix,0,0,0,0,0]}
  }
  const opening = exact(value(P.entryUSDT),P.leverage)
  let left = opening+x, right = opening+y
  function observe(m) {
    const price = m*P.markUnitUSDT
    const notional = value(price)
    const maintenance = exact(notional*P.maintenanceBp,P.bpDenominator)
    const reserve = exact(notional*P.feeBp,P.bpDenominator)
    const change = value(price-P.entryUSDT)
    return [price,notional,maintenance,reserve,change,left,right,
            left+change-maintenance-reserve,right-change-maintenance-reserve]
  }
  const log = []
  let p = Infinity, q = Infinity, l = Infinity, s = Infinity
  for (let k=0;k<ticks.length;k++) {
    const [m,r] = ticks[k]
    const before = observe(m)
    left -= bills[k]
    right += bills[k]
    const after = observe(m)
    check(left+right === 2*opening+x+y,'CONSERVATION')
    log.push(['B',k+1,m,r,bills[k],before,after])
    p = Math.min(p,before[7],after[7])
    q = Math.min(q,before[8],after[8])
    if (k === 3) continue
    const strip = []
    let gl = Infinity, gs = Infinity
    for (let mark=P.minMark;mark<=P.maxMark;mark++) {
      const obs = observe(mark)
      gl = Math.min(gl,obs[7])
      gs = Math.min(gs,obs[8])
      strip.push(obs)
    }
    l = Math.min(l,gl)
    s = Math.min(s,gs)
    log.push(['G',k+1,strip.length,strip[0],strip[strip.length-1],gl,gs,hash(JSON.stringify(strip))])
  }
  check(left === opening+x && right === opening+y,'CLOSE_BALANCE')
  l = Math.min(p,l)
  s = Math.min(q,s)
  const status = Math.min(p,q) <= 0 ? 1 : Math.min(l,s) <= 0 ? 2 : 3
  return {row,ticks,log,result:[...prefix,p,q,l,s,status]}
}
const rows = JSON.parse(fs.readFileSync(input))
check(Array.isArray(rows) && rows.length > 0 && rows.length <= 4096,'COUNT')
const raw = rows.map(book)
const envelope = {family,fork:'okx-rulebook/1',compiler:'node:integer-rule-projection/1',
  programs:{OIF:files['OIF/run.cjs']},files,source:files['OIF/rules.json'],raw}
fs.writeFileSync(output,JSON.stringify(envelope))
