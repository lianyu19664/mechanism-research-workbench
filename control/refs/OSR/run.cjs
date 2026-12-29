'use strict';
const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
const {createHash} = require('node:crypto');
const bytes = name => fs.readFileSync(path.join(__dirname,name));
const read = name => JSON.parse(bytes(name));
const hash = name => createHash('sha256').update(bytes(name)).digest('hex');
const spec = read('OSR01.json').terms;
const guide = read('OSR02.json').terms;
const cfg = read('setup.json');
assert.equal(spec.buyer, 'USDT');
assert.equal(spec.seller, 'physical');
assert.equal(guide.extraFee, 0);
assert.equal(guide.pledge, 'full');

function payCents(perCoin, count) {
  const n = cfg.priceScale * perCoin * spec.baseHundredths * count;
  assert(Number.isSafeInteger(n) && n % cfg.btcSubunits === 0);
  return n / cfg.btcSubunits;
}

// All quotations and the commercial obligation are explicit fixture inputs.
function openPosition(b, index, count, side) {
  assert(Number.isSafeInteger(count) && count >= spec.minContracts);
  const k = cfg.strikes[index];
  const put = side % 2 === 1;
  const writer = side >= 2;
  const ask = (cfg.calls[index] ?? b) + (put ? k - cfg.spot : 0);
  const premium = payCents(ask-(writer ? cfg.spread : 0), count);
  const lockedCash = writer && put ? payCents(k,count) : 0;
  const lockedBTC = writer && !put ? spec.baseHundredths*count : 0;
  const outlay = lockedCash + cfg.spot * lockedBTC + (writer ? -premium : premium);
  return {index,count,side,k,premium,lockedCash,lockedBTC,outlay};
}

function settle(position, s) {
  const {k,side,count,lockedCash,lockedBTC} = position;
  const put = side % 2 === 1;
  const exercised = put ? (s < k || (guide.putAtEquality && s === k))
                        : (s > k || (guide.callAtEquality && s === k));
  let cash = lockedCash, coin = lockedBTC;
  // Opening premiums have already entered outlay, never terminal receipts.
  if (exercised) {
    if (side < 2) cash += payCents(Math.abs(s-k),count);
    else if (put) {
      cash -= payCents(k,count);
      coin += count * spec.baseHundredths;
    } else {
      coin -= count * spec.baseHundredths;
      cash += payCents(k,count);
    }
  }
  assert(cash >= 0 && coin >= 0);
  return {exercised:Number(exercised),cash,coin,mark:cash+s*coin};
}

function openCalls(b, positions) {
  const legs = positions.map(([j,q]) => openPosition(b,j,q,0));
  return {legs, cost:legs.reduce((c,o) => c+o.outlay,0),
    count:legs.reduce((n,o)=>n+o.count,0)};
}

function settleOsr(row) {
  assert(row.length === 2 && row.every(n=>Number.isSafeInteger(n) && n>=0 && n<100000));
  const [a,s] = row, b = a % 1000, probeId = Math.floor(a / 1000);
  assert(b>=cfg.quoteRange[0] && b<=cfg.quoteRange[1] && probeId<16);
  const alternatives = cfg.twoStrikeCandidates.map(legs => openCalls(b,legs));
  // Select on cost then number of contracts, before taking any settlement input.
  alternatives.sort((l,r)=>l.cost-r.cost || l.count-r.count);
  const choice = alternatives[0], single = openCalls(b,cfg.singleStrikeCandidate);
  const leg = openPosition(b,probeId%4,1,Math.floor(probeId/4));
  const payout = choice.legs.map(o=>settle(o,s));
  const control = single.legs.map(o=>settle(o,s));
  const delivered = settle(leg,s);
  let bill = 0;
  for (const [level,amount] of cfg.liabilities) if (s >= level) bill = amount * cfg.priceScale;
  const gross = payout.reduce((n,v)=>n+v.cash,0);
  const remaining = gross - bill;
  const singleCash = control.reduce((n,v)=>n+v.cash,0);
  assert(remaining>=0 && singleCash>=bill);
  const log = [
    {phase:'QUOTES',alternatives,single,leg},
    {phase:'EXPIRY',s,payout,control,delivered},
    {phase:'PAYMENT',bill,remaining}
  ];
  return {row,log,result:[bill,choice.cost,gross,remaining,Number(gross>=10*choice.cost),
    Number(remaining<choice.cost),single.cost,singleCash,leg.k,leg.premium,leg.lockedCash,
    leg.lockedBTC,leg.outlay,delivered.exercised,delivered.cash,delivered.coin,delivered.mark]};
}

if (process.env.GITHUB_ACTIONS !== 'true') throw Error('REMOTE_ONLY');
const [family,input,output] = process.argv.slice(2);
assert.equal(family,'OSR');
const files = Object.fromEntries(['OSR01.json','OSR02.json','setup.json','known.json'].map(n=>[n,hash(n)]));
const source = hash('run.cjs');
const raw = JSON.parse(fs.readFileSync(input)).map(settleOsr);
const programs = {settleOsr:source,listing:files['OSR01.json'],guide:files['OSR02.json']};
fs.writeFileSync(output, JSON.stringify({fork:'okx-simple-btc',compiler:'Node '+process.version,
  source,files,programs,setup:cfg,raw}));
