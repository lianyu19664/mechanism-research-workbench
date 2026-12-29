"""Separate integer projection of the two-book exercise. No live queries."""
import random
from common import C, h, load, require

BASE = C / 'refs' / 'OPO'
FIELDS = ['bought','oldFee','oldHeld','firstQty','firstStatus','firstSold','highLeft','lowLeft',
          'retryFree','retryStatus','retrySold','totalX','freeX','netBeforeRetryFee','retryFee','joint']
ANCHORS = ['OPO01','OPO02','OPO03','OPO04','OPO05','OPO06']
MUTANTS = ('PRECHECK OLD_SOURCE LOCKED MIN_DROP TICK_DOWN FOK_IOC LOW_ABSENT ACTUAL_MIN '
           'STALE_FUNDS EARLY RETRY_REJECT REPEAT_FEE FLAT_PRICE GROSS IGNORE_STOCK')
COST = (0,5194909,5194910,5194911,9890099,9890100,9890101)
# Retry id to (lots, index, fill-or-kill).
BACK = ((0,0,False),(1000,0,False),(1000,0,True),(999,5,False),(999,0,False),(1000,5,False))
WITNESS = ((999,50000),(999,50100),(1000,0),(1000,100),(998,50000),(999,0),(999,40000),
           (1001,50000),(999,51020),(2999,51020),(2999,51022),(2999,51122),(2999,51032),
           (2999,51023),(2999,51024),(2999,51025),(2999,51026),(2000,53020),(2000,53120),
           (2000,55020),(2000,55120),(2999,57020),(2999,59020),(4999,51020),(6999,51020),
           (8999,51020),(2999,41020),(2999,50020),(0,52000),(2000,53030),(1000,40100),(2999,51010))

def decode(w):
    a, b = w
    require(type(a) is int and type(b) is int and 0 <= a < 12000 and 0 <= b < 60000, 'OPO_DOMAIN')
    follow, q = divmod(a,2000)
    idx, rem = divmod(b,10000)
    mode, rem = divmod(rem,1000)
    side, rem = divmod(rem,100)
    t, j = divmod(rem,10)
    kind, f = divmod(mode,2)
    require(side <= 1 and j < len(COST) and q <= 1001 and (kind not in (1,2) or q == 0),'OPO_FIELDS')
    return idx, kind, bool(f), side, t, j, q, follow

def predict(w, mut=''):
    p, channel, fok, side, t, j, q, retry = decode(w)
    blocked = channel == 4 and mut != 'PRECHECK'
    held = int(channel == 1)
    used = int(channel == 2 and mut != 'OLD_SOURCE')
    if channel in (1,2):
        q = 999 + used
    wallet = 1 if blocked else 1000 - (0 if mut == 'LOCKED' else held)
    high = 998 + side

    # Solve the legal quantity intervals analytically, independent of the
    # notional multiplication in the rule interpreter.
    def outcome(qty, price, all_or_none, balance):
        threshold = 999 if price >= (4 if mut == 'TICK_DOWN' else 5) else 1000
        if qty > balance or qty < (1 if mut == 'MIN_DROP' else threshold):
            return 1, 0
        room = high + int(price == 0 and mut != 'LOW_ABSENT')
        if qty <= room:
            return 4, qty
        if all_or_none and mut != 'FOK_IOC':
            return 2, 0
        return (1,0) if mut == 'ACTUAL_MIN' and room < threshold else (3,room)

    s, n = (0,0) if blocked else outcome(q,p,fok,wallet)
    free = wallet - n - (q if s == 2 and t > 2 and mut != 'STALE_FUNDS' else 0)
    timely = t <= (1 if mut == 'EARLY' else 2)
    # Only a zero-fill first attempt permits another order. Its available
    # depth is exactly the unaltered initial book.
    sent = bool(retry) and timely and (s == 2 or (mut == 'RETRY_REJECT' and s == 1))
    z, m = outcome(*BACK[retry],free) if sent else (0,0)
    due = COST[j] if sent or mut == 'REPEAT_FEE' else 0
    total = wallet + held - n - m
    cash = 9895095 * (n + m) - (0 if mut == 'FLAT_PRICE' else 4995 * max(n+m-high,0))
    if mut == 'GROSS':
        cash = cash // 999 * 1000
    ok = not blocked and (total > 0 or mut == 'IGNORE_STOCK') and cash >= 9880000000 + due
    return [0 if blocked else 1000,used,held,q,s,n,max(0,high-n),1-int(n>high),free,z,m,
            total,free-m,cash,due,int(ok)]

def shape(w):
    """Input-side strata. Rechecked independently from observed status pairs."""
    p, kind, kill, side, t, _, q, retry = decode(w)
    if kind in (1,2):
        q = 998 + kind
    if kind == 4 or (9900+p)*q < 9895000 or q > 1000:
        return 2
    if q <= 998+side+int(p==0):
        return 0
    if not kill or t>2 or not retry:
        return 1
    if retry==4 or (kind==1 and retry!=3):
        return 2
    return 3

def generated(seed, dom):
    require(tuple(map(tuple,dom['witness'])) == WITNESS and dom['observations'] == FIELDS,'OPO_BINDING')
    rng = random.Random(int(seed,16))
    rows = list(WITNESS)
    # Every ordinary completion on book B has a paired replay on A. Retry
    # tags vary even when execution should suppress the follow-up.
    for mode in range(8):
        p = 0 if mode in (4,5) else 5
        q = 0 if mode in (2,3,4,5) else 999
        for retry in range(6):
            rows.append((2000*retry+q,10000*p+1000*mode+100+10*rng.randrange(3)+rng.randrange(7)))
    for p in range(1,6):
        for mode in (0,1,6,7):
            for side in (0,1):
                rows.append((1000,10000*p+1000*mode+100*side+10*rng.randrange(10)+rng.randrange(7)))
    # Boundary-adjacent and arbitrary ineligible sizes. These are order
    # controls, not successful executions contributing to a cash floor.
    for q in [0,1,997,998,999,1001] + rng.sample(range(2,997),18):
        rows.append((q+2000,10000*rng.randrange(5)+1000+20))
    options = [(j,t,k) for j in range(7) for t in range(3) for k in (1,2,3,5)]
    for j,t,k in rng.sample(options,40):
        rows.append((999+2000*k,51000+10*t+j))
    unique = dict.fromkeys(rows + [(a,b+100 if b//100%10 == 0 else b-100) for a,b in rows])
    sizes = [0]*4
    for w in unique:
        sizes[shape(w)] += 1
    require(min(sizes)>=32 and sum(sizes)==len(unique),'OPO_INPUT_STRATA')
    return list(unique), sizes

def check_reference(w, row):
    p, channel, fok, side, t, j, q, retry = decode(w)
    require(row['row']==w and set(row)=={'row','log','result'},'OPO_RAW')
    events = row['log']
    require(2 <= len(events) <= 4,'OPO_LOG_LENGTH')
    buy, close = events[0], events[-1]
    strict = channel == 4
    purchased = 0 if strict else 1000
    old = int(channel == 2)
    held = int(channel == 1)
    receipt = purchased - purchased//1000 + old
    if channel in (1,2):
        q = receipt
    free, frozen, earned = 1-held-old+receipt, held, 0
    hi, lo = 998+side, 1
    first = [9900+p,q,int(fok)]
    require(buy == dict(phase='BUY',venue=channel,purchase=purchased,paid=purchased*10000000,
                        oldFee=old,proceeds=receipt,oldHeld=held,credit=[free,frozen],
                        first=first,bids=[[9905,hi],[9900,lo]]),'OPO_PURCHASE')
    def reconcile(event, order, phase):
        nonlocal hi, lo, free, frozen, earned
        price, size, kill = order
        require(event['phase']==phase and event['order']==order and
                event['before']==[free,frozen,earned],'OPO_ORDER')
        valid = size <= free and size * price >= 9895000
        available = hi + (lo if price == 9900 else 0)
        state = 1 if not valid else 4 if size<=available else 2 if kill else 3
        executed = size if state==4 else available if state==3 else 0
        upper = min(executed,hi)
        lower = executed - upper
        fills = []
        for bid, volume in ((9905,upper),(9900,lower)):
            if volume:
                require(bid >= price,'OPO_PRICE')
                fills.append([bid,volume,1000*bid*volume,bid*volume])
        require(event['state']==state and event['executions']==fills,'OPO_TRADE')
        earned += sum(gross-cost for _,_,gross,cost in fills)
        hi -= upper
        lo -= lower
        free -= executed
        if phase == 'FIRST' and state == 2 and t > 2:
            free -= size
            frozen += size
        require(min(hi,lo,free,frozen)>=0 and event['after']==[free,frozen,earned]
                and event['bids']==[[9905,hi],[9900,lo]],'OPO_SETTLE')
        return state,executed

    s,n = (0,0) if strict else reconcile(events[1],first,'FIRST')
    before = [hi,lo,free]
    send = s == 2 and t <= 2 and retry != 0
    require(len(events)==2+int(not strict)+int(send),'OPO_TRIGGER')
    z,m,due = 0,0,0
    if send:
        amount,tick,all_qty = BACK[retry]
        z,m = reconcile(events[2],[9900+tick,amount,int(all_qty)],'RETRY')
        due = COST[j]
    total = free + frozen
    require(total+n+m == (1 if strict else 1000),'OPO_CONSERVATION')
    joint = int(not strict and total>=1 and earned >= 9880000000+due)
    require(close==dict(phase='CLOSE',time=[t,2],assets=[free,frozen,10000000000-buy['paid']],
                        earned=earned,due=due,joint=joint),'OPO_CLOSE')
    expected = [purchased,old,held,q,s,n,*before,z,m,total,free,earned,due,joint]
    require(all(type(x) is int for x in row['result']) and expected==row['result'],'OPO_ALL_FIELDS')

def coverage(rows, outputs):
    data = dict(zip(map(tuple,rows),outputs,strict=True))
    require(len(data)==len(rows) and tuple(data)[:len(WITNESS)]==WITNESS,'OPO_ORDERING')
    bands = [0]*4
    for (a,b), y in data.items():
        other = data.get((a,b+100 if b//100%10 == 0 else b-100))
        require(other is not None and y[:4]==other[:4],'OPO_PAIR')
        if y[4] in (0,1) or y[9]==1:
            band = 2
        elif y[9]>=2:
            require(y[4:6]==[2,0] and y[6:8]==[998+b//100%10,1],'OPO_ZERO_BRANCH')
            band = 3
        elif y[4]==4:
            band = 0
        else:
            require(y[4] in (2,3),'OPO_BOUNDARY')
            band = 1
        require(band==shape((a,b)),'OPO_STRATUM_MISMATCH')
        bands[band] += 1
    require(min(bands)>=32,'OPO_COVERAGE')
    require(data[2999,51022][-3:]==[9885194910,5194910,1] and
            data[2999,51023][-3:]==[9885194910,5194911,0] and
            data[2999,51122][-3:]==[9885199905,0,1],'OPO_CASH_EDGE')
    require(data[2999,51032][8:13]==[1,0,0,1000,1] and
            data[2000,53020][8:13]==[999,1,0,1000,999],'OPO_NO_RELEASE')
    for tag,delta in ((4,1),(5,0),(6,-1)):
        row = data[2999,51020+tag]
        require(row[13]-row[14]-data[999,50000][13]==delta,'OPO_VALUE_EDGE')
    return bands

def paired(rows):
    return [(a,b+100 if b//100%10 == 0 else b-100) for a,b in rows]

def check_source(item, raw):
    rules = load(BASE/'rules.json')
    fact = next(x for x in rules['facts'] if x['id']==item['id'])
    require(item['url']==fact['url'] and item['raw_sha256']==fact['body'] and
            fact['heading'] in item['locator'] and fact['regions'] and
            all(0 < lo <= hi and len(pin)==64 for lo,hi,pin in fact['regions']) and
            raw['files']['rules.json']==h((BASE/'rules.json').read_bytes()),'OPO_RULE')

def check_setup(raw, dom):
    require(raw['fork']=='spot-rules' and raw['compiler'].startswith('Node v') and
            dom['name']=='Opo' and dom['entry']=='settleSpot' and dom['anchors']==ANCHORS and
            dom['observations']==FIELDS,'OPO_SETUP')
    lock = load(BASE/'lock.json')
    files = {name:h((BASE/name).read_bytes()) for name in ('rules.json','run.cjs','projection.py')}
    require(lock['files']==files and lock['version']==dom['versions'],'OPO_PIN')
    require(raw['source']==files['run.cjs'] and raw['files']=={'rules.json':files['rules.json']} and
            raw['programs']=={'settleSpot':raw['source'],'ruleTable':files['rules.json']},'OPO_PROGRAM')
    rules = load(BASE/'rules.json')
    sources = {s['id']:s for s in load(C/'sources.json')}
    require(lock['anchors']==h([sources[i] for i in ANCHORS]),'OPO_SOURCE_LIST')
    require(rules['entry']==dom['entry'] and raw['setup']==rules['synthetic'] and
            [f['id'] for f in rules['facts']]==ANCHORS,'OPO_PARAMETER')
    for name in ANCHORS:
        check_source(sources[name], raw)

def vector_reference(source, raw, dom, pins):
    lock = pins['control/refs/OPO/lock.json']
    provenance = h([source,raw['programs'],raw['files'],raw['source'],lock,
                    pins['control/refs/OPO/projection.py'],pins['control/diff.py']])
    return dict(mode='VECTORS',source_digest=source,artifact_digest=h(raw['programs']),
                build_lock=lock,fixture_digest=h(raw['setup']),evm_fork=None,
                reference_entry=dom['entry'],vector_provenance=provenance)

def manifest(diff):
    for layer, tag in zip(diff['strata'],('FILLED','EXPIRY_OR_PART','REJECT','RESUBMIT'),strict=True):
        layer['obligations'].append(tag)
    for item in diff['mutants']:
        item['expected'] = ('TIME' if item['id'] in ('EARLY','STALE_FUNDS') else
                            'AMOUNT' if item['id'] in ('GROSS','FLAT_PRICE','REPEAT_FEE') else 'STATE')
