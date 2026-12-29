'use strict';
const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
const {createHash} = require('node:crypto');
const file = name => fs.readFileSync(path.join(__dirname, name));
const digest = bytes => createHash('sha256').update(bytes).digest('hex');
const tableBytes = file('rules.json');
const table = JSON.parse(tableBytes);
const S = table.synthetic;
const fee = amount => {
  const units = amount * S.feePerThousand;
  assert.equal(units % 1000, 0);
  return units / 1000;
};

// Only the filters and time-in-force semantics are public rules.
// The two residual bids, priority, releases, and exact fills are synthetic.
function settleSpot(row) {
  assert.equal(row.length, 2);
  const [a, b] = row;
  assert(row.every(n => Number.isSafeInteger(n) && n >= 0 && n < 100000));
  const [tick, mode, book, release, priceIndex] = String(b).padStart(5, '0').split('').map(Number);
  const retry = Math.floor(a / 2000), request = a % 2000;
  const venue = Math.floor(mode / 2), automatic = venue === 1 || venue === 2;
  assert(tick <= 5 && book <= 1 && priceIndex < S.feeChoices.length);
  assert(retry < S.backup.length && request <= 1001 && (!automatic || request === 0));
  const quote = new Map([[S.bidHigh, S.resting[0] - S.externalHigh[book]],
                         [S.bidLow, S.resting[1] - S.externalLow]]);
  const log = [];
  const oldHeld = venue === 1 ? S.existing : 0;
  let free = S.existing - oldHeld, frozen = oldHeld, earned = 0, oldFee = 0;
  const valid = (p, q) => p >= S.bidLow && p <= S.bidHigh && q > 0 &&
    q % S.lotStep === 0 && p * q >= S.minTicks;
  const firstPrice = S.bidLow + tick;
  const strict = venue === 4;
  // Strict OTO is the external pre-funding alternative. It cannot acquire
  // the first leg when the initial X balance cannot cover a qualified sale.
  const prefailed = strict && (!valid(firstPrice, request) || free < request);
  let purchase = 0, debited = 0, proceeds = 0;
  if (!prefailed) {
    purchase = S.buyQty;
    debited = purchase * S.buyPrice * S.priceTickAtoms;
    assert.equal(debited, S.startQuote);
    const buyFee = fee(purchase);
    if (automatic && free >= buyFee) {
      oldFee = buyFee;
      free -= oldFee;
    }
    proceeds = purchase - (buyFee - oldFee);
    free += proceeds;
  }
  const lot = automatic ? proceeds : request;
  log.push({phase:'BUY', venue, purchase, paid:debited, oldFee, proceeds, oldHeld,
    credit:[free,frozen], first:[firstPrice,lot,mode % 2], bids:[...quote]});

  function attempt(phase, p, q, fok, late) {
    const before = [free, frozen, earned];
    const executions = [];
    let state = 1, sold = 0;
    if (valid(p,q) && q <= free) {
      free -= q;
      frozen += q;
      let room = 0;
      for (const [bid, size] of quote) if (bid >= p) room += size;
      if (fok && room < q) {
        state = 2;
        // With a late first expiry the submitted lot is still unavailable.
        if (!late) { free += q; frozen -= q; }
      } else {
        for (const [bid, size] of quote) {
          if (bid < p || sold === q) break;
          const volume = Math.min(size, q - sold);
          if (volume === 0) continue;
          const gross = bid * volume * S.priceTickAtoms;
          const commission = fee(gross);
          earned += gross - commission;
          frozen -= volume;
          sold += volume;
          quote.set(bid, size - volume);
          executions.push([bid,volume,gross,commission]);
        }
        state = q === sold ? 4 : 3;
        frozen -= q - sold;
        free += q - sold;
      }
    }
    log.push({phase, order:[p,q,Number(fok)], before, executions, state,
      after:[free,frozen,earned], bids:[...quote]});
    return [state,sold];
  }

  const [state, sold] = prefailed ? [0,0] :
    attempt('FIRST',firstPrice,lot,mode % 2 === 1,release > S.cutoff);
  const rest = [...quote.values()], released = free;
  let retryState = 0, retrySold = 0, due = 0;
  if (state === 2 && sold === 0 && release <= S.cutoff && retry !== 0) {
    const [offset, size, all] = S.backup[retry];
    due = S.feeChoices[priceIndex];
    [retryState,retrySold] = attempt('RETRY', S.bidLow + offset, size, all, false);
  }
  const total = free + frozen;
  const joint = Number(purchase === S.buyQty && total >= S.existing && earned - due >= S.target);
  log.push({phase:'CLOSE',time:[release,S.cutoff],assets:[free,frozen,S.startQuote-debited],
    earned,due,joint});
  return {row,log,result:[purchase,oldFee,oldHeld,lot,state,sold,...rest,released,retryState,
    retrySold,total,free,earned,due,joint]};
}

if (process.env.GITHUB_ACTIONS !== 'true') throw Error('REMOTE_ONLY');
const [family, input, output] = process.argv.slice(2);
assert.equal(family, 'OPO');
assert.equal(table.entry, 'settleSpot');
const source = digest(file('run.cjs')), facts = digest(tableBytes);
const inputs = JSON.parse(fs.readFileSync(input));
const report = {fork:'spot-rules', compiler:'Node '+process.version, source,
  programs:{settleSpot:source,ruleTable:facts}, files:{'rules.json':facts},
  setup:S,raw:inputs.map(settleSpot)};
fs.writeFileSync(output, JSON.stringify(report));
