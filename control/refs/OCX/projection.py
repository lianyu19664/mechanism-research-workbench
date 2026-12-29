"""OCX-BANDS arithmetic projection, mandatory replay and observed stratum checks."""
from pathlib import Path
from random import Random
import hashlib
import re
from common import h as digest, load, require

HERE = Path(__file__).resolve().parent
UNIT = 10**18
RADIX = 10**9
BASE = 10**8
PRICE_MIN, PRICE_MAX = BASE, 300 * BASE
LIMIT = 3 * 10**17
LOCK_A, LOCK_B = 4 * 10**17, 2 * 10**17
CALLER = '0x0000000000000000000000000000000000001003'
TIME = 1700000000
STRIKES = (60*BASE, 100*BASE, 160*BASE, 200*BASE)
ENDS = (8571428572, 13333333333, 17142857143, 26666666666)
MUTANTS = ('SHARED_FLOOR CEIL WRITER_NET STRIKE SPLIT_PRICE OMIT_A '
           'TARGET_COST SWAP_LEGS LEG_FIRST HI_ONLY MARGIN')
FIELDS = ['price8','buyerAHi','buyerALo','buyerBHi','buyerBLo','jointHi','jointLo',
          'writerAHi','writerALo','writerBHi','writerBLo','residueAtoms','meetsTenfold']


def encode(p):
    require(type(p) is int and PRICE_MIN <= p <= PRICE_MAX, 'OCX_PRICE')
    a, b = divmod(p - 15999920000, 160000)
    return a, b-80000


def decode(w):
    require(type(w) in (list,tuple) and len(w) == 2 and all(type(x) is int for x in w), 'OCX_INPUT')
    a, b = w
    require(-99375 <= a <= 87500 and -80000 <= b < 80000, 'OCX_DIGITS')
    p = 16000000000 + 160000*a + b
    require(encode(p) == (a,b), 'OCX_CANONICAL')
    return p


def inside(p):
    lo, hi, lo2, hi2 = ENDS
    return lo <= p <= hi or lo2 <= p <= hi2


def _bucket(w):
    p = decode(w)
    if any(abs(p-e) <= 40 for e in (*STRIKES,*ENDS,PRICE_MIN,PRICE_MAX)):
        return 1
    if w[1] in (-80000,79999):
        return 3
    return 0 if inside(p) else 2


def _anchors(dom):
    rows = [tuple(w) for w in dom['witness']]
    p = [decode(w) for w in rows]
    required = {PRICE_MIN,PRICE_MAX,240*BASE,180*BASE}
    required.update(s+t for s in STRIKES for t in (-1,0,1))
    required.update(s+t for s, offsets in zip(ENDS,((-1,0),(0,1),(-1,0),(0,1)), strict=True) for t in offsets)
    require(len(p) == len(set(p)) and required.issubset(p), 'OCX_REQUIRED')
    require(p[:4] == [100*BASE,160*BASE,200*BASE,240*BASE], 'OCX_ORDER')
    require(dom['observations'] == FIELDS, 'OCX_FIELDS')
    return rows


def generated(seed, dom):
    """Disjoint fresh rows. Keep the mandatory prefix stable for prior-seed replay."""
    rng = Random(int(seed, 16))
    anchors = _anchors(dom)
    seen = set(anchors)
    groups = [[] for _ in range(4)]
    for g in range(4):
        for _ in range(15000):
            if len(groups[g]) == 32:
                break
            if g == 0:
                a, b = rng.choice(((87,132),(172,265)))
                proposed = [encode(rng.randint(a*BASE,b*BASE))]
            elif g == 1:
                centre = rng.choice((*STRIKES,*ENDS))
                proposed = [encode(centre+rng.randint(-40,40))]
            elif g == 2:
                a, b = rng.choice(((2,59),(62,85),(134,159),(161,170),(268,299)))
                proposed = [encode(rng.randint(a*BASE,b*BASE))]
            else:
                # One-tick neighbors straddling the signed low-digit carry.
                hi = rng.randint(-99375,87499)
                proposed = [(hi,79999),(hi+1,-80000)]
            if any(w in seen or _bucket(w) != g for w in proposed):
                continue
            groups[g].extend(proposed)
            seen.update(proposed)
        require(len(groups[g]) == 32, 'OCX_STRATUM_BUDGET')
    rows = anchors + [w for group in groups for w in group]
    require(len(set(rows)) == len(rows), 'OCX_DUPLICATE')
    return rows, [sum(_bucket(w) == i for w in rows) for i in range(4)]


def predict(w, mut=''):
    """Compute buyer floor and writer residue via a single quote-amount divmod."""
    require(mut == '' or mut in MUTANTS.split(), 'OCX_MUTANT')
    p = decode(w)

    def pair(price, lo, hi, margin):
        delta = min(hi-lo, max(0,price-lo))
        gross = delta * UNIT
        buyer, rem = divmod(gross, price)
        tail = int(rem*RADIX >= price)
        refund = margin - buyer - (0 if mut == 'WRITER_NET' else tail)
        if mut == 'CEIL':
            buyer += tail
        if mut == 'LEG_FIRST':
            buyer = max(0,price-lo)*UNIT//price - max(0,price-hi)*UNIT//price
        return buyer, refund, gross

    a, ra, ga = pair(p, (61 if mut == 'STRIKE' else 60)*BASE, 100*BASE, LOCK_A)
    b, rb, gb = pair(200*BASE if mut == 'SPLIT_PRICE' else p,
                     160*BASE,200*BASE,LOCK_B+(1 if mut == 'MARGIN' else 0))
    if mut == 'OMIT_A':
        a = 0
    if mut == 'SWAP_LEGS':
        a, b = b, a
    joint = (ga+gb)//p if mut == 'SHARED_FLOOR' else a+b
    if mut == 'HI_ONLY':
        joint -= joint % RADIX
    fee_limit = 4*10**17 if mut == 'TARGET_COST' else LIMIT
    return [p, *(d for x in (a,b,joint,ra,rb) for d in divmod(x,RADIX)),
            LOCK_A+LOCK_B-joint-ra-rb, int(joint >= fee_limit)]


def _hex(s, n):
    return type(s) is str and re.fullmatch('0x[0-9a-f]{'+str(2*n)+'}',s) is not None


def check_envelope(raw):
    pins = load(HERE/'lock.json')
    files = {x['id']:x['raw_sha256'] for x in pins}
    require(len(files) == len(pins) == 9 and raw['files'] == files, 'OCX_SOURCES')
    for x in pins:
        body = (HERE.parent/(x['id']+'.sol')).read_bytes()
        require(len(body) == x['bytes'] and digest(body) == x['raw_sha256'], 'OCX_SOURCE_BYTES')
    require(raw['family'] == 'OCX' and raw['entry'] == 'OptionBandsRef' and
            raw['signature'] == 'settle(int256,int256)' and _hex(raw['selector'],4), 'OCX_ENTRY')
    require(raw['fork'] == 'shanghai' and raw['timestamp'] == TIME and
            raw['compiler'].startswith('0.7.6+commit.7338295f.') and _hex('0x'+raw['source'],32),
            'OCX_ENGINE')
    require(len(raw['setup']) == 1, 'OCX_SETUP_COUNT')
    z = raw['setup'][0]
    require(z['who'] == CALLER and z['to'] == 'CREATE' and z['ok'] is True and
            z['t'] == 0 and z['timestamp'] == TIME and z['logs'] == [] and
            0 < int(z['gas']) <= 18000000 and _hex(z['created'],20), 'OCX_SETUP')
    require(all(re.fullmatch(r'0x(?:[0-9a-f]{2})+', z[t]) for t in ('data','ret')) and
            raw['programs'] == {'OptionBandsRef':hashlib.sha256(z['data'][2:].encode()).hexdigest()},
            'OCX_CREATION')
    for r in raw['raw']:
        require(len(r['log']) == 1 and r['log'][0]['to'] == z['created'] and
                r['log'][0]['data'][:10] == raw['selector'], 'OCX_CALL_TARGET')


def check_reference(w,row):
    p = decode(w)
    require(row['row'] == w and len(row['log']) == 1, 'OCX_TRACE')
    z = row['log'][0]
    require(z['who'] == CALLER and z['t'] == 0 and z['timestamp'] == TIME and
            _hex(z['to'],20) and z['ok'] is True and z['logs'] == [] and
            0 < int(z['gas']) <= 18000000, 'OCX_CALL')
    require(_hex(z['data'],68) and _hex(z['ret'],416), 'OCX_ABI_SIZE')
    require(bytes.fromhex(z['data'][10:]) == b''.join(x.to_bytes(32,'big',signed=True) for x in w),
            'OCX_ABI_INPUT')
    out = [int(z['ret'][i:i+64],16) for i in range(2,len(z['ret']),64)]
    require(type(row['result']) is list and all(type(x) is int for x in row['result']) and
            row['result'] == out and len(out) == 13 and all(x < 2**53 for x in out),
            'OCX_ABI_OUTPUT')
    require(out[0] == p and all(x < RADIX for x in out[1:11]), 'OCX_LIMBS')
    a,b,joint,ra,rb = (out[k]*RADIX+out[k+1] for k in (1,3,5,7,9))
    dust_a, dust_b = LOCK_A-a-ra, LOCK_B-b-rb
    require(dust_a in (0,1) and dust_b in (0,1) and out[11] == dust_a+dust_b,
            'OCX_WRITER')
    require(a+b == joint and out[12] == int(joint >= LIMIT) == int(inside(p)), 'OCX_BANDS')
    require(joint <= LOCK_A and (joint == LOCK_A) == (p in (100*BASE,200*BASE)), 'OCX_PEAKS')


def coverage(rows,outs):
    """Recount after seed replay, deduplication and candidate extras."""
    require(len(rows) == len(outs) >= 128 and len(set(map(tuple,rows))) == len(rows), 'OCX_CENSUS')
    prices = {}
    counts = [0]*4
    for w,o in zip(rows,outs,strict=True):
        p = decode(w)
        require(p == o[0] and p not in prices, 'OCX_PRICE_DUPLICATE')
        prices[p] = o
        g = _bucket(w)
        if g == 0:
            require(o[12] == 1, 'OCX_NORMAL')
        if g == 2:
            require(o[12] == 0, 'OCX_NEGATIVE_CONTROL')
        counts[g] += 1
    pairs = sum(encode(p)[1] == 79999 and p+1 in prices for p in prices)
    require(min(counts) >= 32 and sum(counts) == len(rows) and pairs >= 16, 'OCX_OBSERVED_GROUPS')
    require({o[11] for o in outs} == {0,1,2}, 'OCX_DUST_PROFILE')
    for e,flags in zip(ENDS,((0,1),(1,0),(0,1),(1,0)),strict=True):
        start = e-1 if flags[0] == 0 else e
        require(tuple(prices[start+k][12] for k in (0,1)) == flags, 'OCX_ONE_TICK')
    require([prices[v*BASE][5:7] for v in (100,160,200,240)] ==
            [[400000000,0],[250000000,0],[400000000,0],[333333333,333333332]],
            'OCX_PEAK_VALLEY_ROUNDING')
    return counts


def verify_release(meta,dom,raw,evidence):
    """Called from the W2 seal stage, with candidate and source metadata already bound."""
    lead = load(HERE/'lead.json')
    require(meta['id'] == 'OCX-BANDS' and meta['family'] == 'OCX' and meta['root'] == 'ROOT-OCX'
            and meta['formalizes'] == lead['id'] == 'OCX' and meta['lead_digest'] == digest(lead),
            'OCX_LEAD')
    sources = {s['id']:s for s in load(HERE.parents[1]/'sources.json')}
    require([sources[key] for key in dom['anchors']] == load(HERE/'lock.json'), 'OCX_ANCHORS')
    check_envelope(raw)
    require(coverage(evidence['rows'],evidence['expected']) == evidence['coverage'], 'OCX_COVERAGE')
    anchors = _anchors(dom)
    require(evidence['rows'][:len(anchors)] == [list(w) for w in anchors], 'OCX_PREFIX')
    for w,r,out in zip(evidence['rows'],raw['raw'],evidence['expected'],strict=True):
        check_reference(w,r)
        require(predict(w) == r['result'] == out, 'OCX_RECHECK')
