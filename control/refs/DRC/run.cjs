'use strict';
const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
const {createHash} = require('node:crypto');
const [family, input, output] = process.argv.slice(2);
assert.equal(process.env.GITHUB_ACTIONS, 'true');
assert.equal(family, 'DRC');
const body = file => fs.readFileSync(path.join(__dirname,file));
const read = file => JSON.parse(body(file));
const sha = file => createHash('sha256').update(body(file)).digest('hex');
const lock = read('lock.json');
const files = {'lock.json':sha('lock.json')};
for (const [file,expected] of Object.entries(lock.files)) {
  files[file] = sha(file);
  assert.equal(files[file],expected);
}
const par = i => read('DRC0' + i + '.json').parameters;
const s = read('scenario.json');
const rules = par(1), combo = par(4), fees = par(7);
assert(s.transmitted === false && s.scope === 'LEDGER_ONLY' && s.assumeApprovedReductions);
assert(!par(2).optionMarkCredit && par(3).checkEveryFill && par(3).checkBetweenWindows);
assert(combo.sameExpiry && par(5).atomic && par(5).limit && !par(6).fullFillGuaranteed);
assert(s.bothComboLegsAboveCapBreakpoint && s.equalFeesOneSideOnly && fees.comboWaivesOneSide);
const lot = 100000000 / s.atomsPerUnit / rules.lotsPerContract;
assert.equal(lot,10000);
const basis = bps => lot * bps / 10000;
const im = s.markedPerLot[0] + basis(Math.max(rules.imMinBps,rules.imBaseBps - s.otmBps));
const mm = index => s.markedPerLot[index] + basis(rules.mmBps);
const fee = (gross,type) => {
  const normal = basis(fees.standardBps);
  // Both allocated combo leg premiums clear the cap breakpoint by assumption.
  if (type === 2) return Math.max(normal*combo.buyLow,normal*combo.sellHigh);
  const charge = Math.min(normal,gross*fees.capBpsOfPremium/10000);
  assert(Number.isSafeInteger(charge));
  return charge;
};

function closeVertical(row) {
  assert(row.length === 2 && row.every(n => Number.isSafeInteger(n) && n >= 0 && n < 100000));
  const [x,y] = row;
  let code = x;
  const next = () => { const q=code%11; code=Math.floor(code/11); return q; };
  const buy=next(), sell=next(), pairs=next(), a=next(), mode=code;
  const z = Math.floor(y/2500), b=y%2500, f=z%11, kind=Math.floor(z/11);
  assert(mode < 4 && kind < s.caps.length);
  const limit = mode%2, cap=s.caps[kind];
  const initial = s.openingCash + b;
  assert(initial >= im*s.initialShort);
  const log = [['OPEN',initial,im*s.initialShort,limit,cap]];
  const head = {short:s.initialShort,long:s.initialLong,cash:initial,
    depth:[...s.depthsPerWindow],paid:0,credit:0};
  let peak=0;
  // Each pre-approved full order is replayed one lot at a time. Every record
  // beyond a failed risk gate is a counterfactual planning record only.
  function trade(book,window,type,amount) {
    assert(Number.isInteger(amount) && amount>=0 && amount<=book.depth[type]);
    for (let q=0; q<amount; q++) {
      const price = s.grossQuotesPerLot[window][type];
      const charge = fee(price,type);
      book.depth[type] -= rules.minLots;
      if (type===0 || type===2) book.short -= type===2 ? combo.buyLow : 1;
      if (type===1 || type===2) book.long -= type===2 ? combo.sellHigh : 1;
      if (type===1) book.credit += price-charge;
      else book.paid += price+charge;
      book.cash += (type===1 ? price : -price) - charge;
      const due = mm(window===0 ? 0 : window+1)*book.short;
      assert(book.short>=0 && book.long>=0 && book.cash>=due);
      peak=Math.max(peak,book.short-book.long);
      log.push(['FILL',window,type,price,charge,book.depth[type],book.short,book.long,book.cash,due,peak]);
    }
  }
  if (mode>=2) trade(head,0,1,sell);
  trade(head,0,2,pairs);
  trade(head,0,0,buy);
  if (mode<2) trade(head,0,1,sell);
  const demand = s.stress[kind] ? mm(s.stressIndex)*head.short : 0;
  const needed = Math.max(0,demand-(head.cash-b));
  const blocked = peak>limit ? 1 : head.cash<demand ? 2 : 0;
  log.push(['GATE',head.cash,demand,needed,blocked]);
  const branch = (window,cover) => {
    const book={...head,depth:[...s.depthsPerWindow]};
    const due=mm(window+1)*book.short;
    assert(book.cash>=due);
    log.push(['BRANCH',window,blocked!==0,book.cash,due,cover]);
    // Both endpoints are independent continuations of the same first ledger.
    trade(book,window,0,book.short-cover);
    trade(book,window,2,cover);
    trade(book,window,1,book.long);
    assert.equal(book.short+book.long,0);
    assert.equal(book.cash,initial-book.paid+book.credit);
    log.push(['FLAT',window,book.paid,book.credit,book.cash]);
    return initial-book.cash;
  };
  const A=branch(1,a), B=branch(2,f);
  const worst=Math.max(A,B), status=blocked || (worst>cap ? 3 : 0);
  log.push(['END',worst,status]);
  return {row,log,result:[peak,head.short,head.long,head.paid,head.credit,needed,A,B,worst,status]};
}

const raw=JSON.parse(fs.readFileSync(input)).map(closeVertical);
const known=read('known.json');
assert.deepEqual(raw.slice(0,known.witness.length).map(r=>r.row),known.witness);
for (const [index,test] of known.cases.entries()) {
  assert.deepEqual(raw[index].row,test.input);
  assert.deepEqual(raw[index].result,test.expect);
}
const programs={closeVertical:files['run.cjs']};
fs.writeFileSync(output,JSON.stringify({raw,files,programs,setup:s,source:files['scenario.json'],
  fork:'deribit-ssm-close-v1',compiler:'Node '+process.version}));
