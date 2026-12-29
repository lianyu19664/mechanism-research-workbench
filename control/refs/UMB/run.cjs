'use strict'
const fs = require('node:fs')
const path = require('node:path')
const assert = require('node:assert/strict')
const crypto = require('node:crypto')
const [family,input,output] = process.argv.slice(2)
assert.equal(process.env.GITHUB_ACTIONS,'true')
assert.equal(family,'UMB')
const bytes = f => fs.readFileSync(path.join(__dirname,f))
const read = f => JSON.parse(bytes(f))
const sha = f => crypto.createHash('sha256').update(bytes(f)).digest('hex')
const lock = read('lock.json')
const files = {'lock.json':sha('lock.json')}
for (const [f,pin] of Object.entries(lock.files)) {
  files[f] = sha(f)
  assert.equal(files[f],pin)
}
const params = n => read('UMB0'+n+'.json').parameters
const rule = params(1), sample = params(3), know = read('known.json')
const S = know.setup
assert.deepEqual(rule,{sellTest:'LE',protectTest:'LE',addType:1})
assert.equal(params(2).executionAssured,false)
assert.equal(params(4).wallet,'isolated')
assert.equal(params(5).touchUnsafe,true)
assert.equal(params(6).quote,'USDT')
assert.equal(sample.window,S.basisSeconds)
assert.equal(sample.interval,1)
assert.equal(S.fundingBps,0)

// One prehistory of zero basis. Last trade precedes each restored book.
// Every observation appends a zero basis and therefore preserves the window.
function point([index,last]) {
  const bid = index-1, ask = index+1
  const basis = (bid+ask)/2-index
  const average = ((sample.window-1)*0+basis)/sample.window
  const price1 = index, price2 = index+average
  const mark = [last,price1,price2].sort((a,b)=>a-b)[1]
  const equity = S.isolatedCents+S.preTradeBTC*100*(mark-S.entryUSDT)
  const margin = S.preTradeBTC*mark*100*S.maintenanceBps/10000-S.cumCents
  assert([basis,mark,equity,margin].every(Number.isSafeInteger))
  const band = Math.abs(mark-last)*10000 <= S.protectionBps*last
  return {index,bid,ask,last,price1,price2,mark,equity,margin,band}
}
const normal = S.normal.map(point)
const modes = []
for (const guard of [false,true]) for (const source of ['mark','last']) {
  const fires = (q,s) => q[source] <= s && (!guard || q.band)
  let stop = normal[0][source]
  while (stop>0 && normal.some(q => fires(q,stop))) stop -= S.tickUSDT
  assert(stop>0)
  modes.push({guard,source,stop,next:normal.map(q=>fires(q,stop+S.tickUSDT)),hit:q=>fires(q,stop)})
}
function isolatedTrigger(row) {
  assert.equal(row.length,2)
  const [mark,encoded] = row
  assert(row.every(x=>Number.isSafeInteger(x) && x>=0 && x<100000))
  const last = encoded%10000, kind = Math.floor(encoded/10000)
  assert([mark,last].every(p=>p>=9400 && p<=9700))
  const first = point([mark,last]), end = point(kind<5?[9500,9500]:[9550,9550])
  const shape = kind%5
  const stress = [[first,end]]
  if (shape===4) stress[0].splice(1,0,point([9640,9640]))
  if (shape>0 && shape<4) {
    const start = [[9640,9640],[9619,9650],[9650,9619]][shape-1]
    stress.push([point(start),end])
  }
  const log = [{normal,stress}]
  const danger = (seq,x) => seq.findIndex(q=>q.equity+100*x<=q.margin)
  // Directly scan deposits in whole USDT and compare first-event times.
  const firstPass = ok => {
    for (let x=0;x<=200;x+=S.topUpUSDT) if (ok(x)) return x
    throw Error('UMB_RANGE')
  }
  const need = firstPass(x=>danger([first],x)<0)
  const expenses = []
  for (const {guard,source,stop,next,hit} of modes) {
    assert(!normal.some(hit) && next.some(Boolean))
    const at = stress.map(seq=>seq.findIndex(hit))
    const meets = x => danger(normal,x)<0 && stress.every((seq,i)=>{
      const alarm = danger(seq,x)
      return alarm<0 || (at[i]>=0 && at[i]<alarm)
    })
    const x = firstPass(meets)
    const crossings = stress.map(seq=>[danger(seq,x),x?danger(seq,x-1):null])
    log.push({guard,source,stop,next,at,x,crossings})
    expenses.push(x)
  }
  const off = Math.min(...expenses.slice(0,2)), choice = Math.min(...expenses)
  const result = [Number(first.band),...modes.map(m=>Number(m.hit(first))),need,
                  ...expenses,off,choice,off-choice]
  return {row,log,result}
}
const inputs = JSON.parse(fs.readFileSync(input))
assert.deepEqual(inputs.slice(0,know.witness.length),know.witness)
const raw = inputs.map(isolatedTrigger)
for (const test of know.decisions) {
  const [a,b] = test.input
  const r = raw.find(z=>z.row[0]===a && z.row[1]===b)
  assert.deepEqual(r.result.slice(6,10),test.reserve)
  assert.equal(r.result[12],test.saving)
}
fs.writeFileSync(output,JSON.stringify({fork:'binance-um-trigger-v1',compiler:'Node '+process.version,
  files,source:files['UMB01.json'],programs:{isolatedTrigger:files['run.cjs']},setup:S,raw}))
