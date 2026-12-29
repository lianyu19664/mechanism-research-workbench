"""Rule-based vector adapter for OSR. All RFQ prices and the extra payment are synthetic."""
import random
from common import C, h, load, require

FORK = 'okx-simple-btc'
BASE = C/'refs'/'OSR'
ANCHORS = ['OSR01','OSR02']
FIELDS = ['invoice','capital','gross','residual','tenfold','capitalLoss','soloCost','soloGross',
          'strike','premium','lockedCash','lockedBTC','netInput','exercise','cashReturn',
          'coinReturn','markedReturn']
MUTANTS = ('BILL_SUM BILL_STRICT SWITCH TIE MULTIPLIER STRIKE3 WRONG_SIGN ATM_WRITER '
           'NO_BID NO_PLEDGE CASH_ONLY PAY_TWICE SOLO TEN_STRICT IGNORE_BILL')
KEYS = (60000,62000,64000,68000)
WITNESS = ((200,0),(200,61599),(200,61600),(1200,62000),(1200,63600),(2200,66999),
           (2200,67000),(2200,68000),(2200,68399),(2200,68400),(3200,67999),(3200,68000),
           (4200,0),(5200,61999),(6200,62000),(7200,68000),(8200,59999),(8200,60000),
           (9200,62000),(10200,64000),(11200,67999),(12200,60000),(13200,62001),
           (14200,64000),(15200,68000),(2150,68000),(2299,64000),(2300,64000),
           (2301,64000),(2320,64000),(2300,67666),(2300,67667))

def decode(row):
    a,s = row
    require(type(a) is int and type(s) is int and 0 <= a < 16000 and 0 <= s < 100000,'OSR_DOMAIN')
    instrument,b = divmod(a,1000)
    require(150 <= b <= 320,'OSR_QUOTE')
    kind,index = divmod(instrument,4)
    return b,kind,index,s

def predict(w, mut=''):
    b, kind, j, s = decode(w)
    use64 = b < 300
    if mut == 'SWITCH':
        use64 = not use64
    if mut == 'TIE' and b == 300:
        use64 = True
    premium = 100000 + (300*b if use64 else 90000)
    # Piecewise linear evaluation at whole-USDT settlement prices.
    kink, slope = (64000,400) if use64 else (62000,300)
    gross = 100*max(0,min(kink,s)-60000)+slope*max(0,s-kink)
    if mut == 'MULTIPLIER':
        gross *= 100
    upper = s >= (68001 if mut == 'BILL_STRICT' else 68000)
    due = (2200000 if mut == 'BILL_SUM' else 2000000) if upper else 200000 if s>=62000 else 0
    single = 249 if mut == 'SOLO' else 250
    k = 66000 if mut == 'STRIKE3' and j == 3 else KEYS[j]
    ask = (1000,450,b,80)[j]
    put = kind in (1,3)
    sold = kind > 1
    unit = ask + (k-60000 if put else 0) - (20 if sold and mut != 'NO_BID' else 0)
    frozen_y = k if kind==3 and mut != 'NO_PLEDGE' else 0
    frozen_b = int(kind==2 and mut != 'NO_PLEDGE')
    entry = (frozen_y+60000*frozen_b-unit) if sold else unit
    inner = (k-s if put else s-k) * (-1 if mut == 'WRONG_SIGN' else 1)
    itm = inner > 0 if sold and mut == 'ATM_WRITER' else inner >= 0
    if sold:
        coin = int(put==itm)
        usd = k*(1-coin)
        if mut == 'CASH_ONLY':
            usd,coin = min(k,s),0
        if mut == 'PAY_TWICE':
            usd += unit
    else:
        usd,coin = max(0,inner),0
    ten = gross > 10*premium if mut == 'TEN_STRICT' else gross >= 10*premium
    loss = gross < premium+(0 if mut == 'IGNORE_BILL' else due)
    return [due,premium,gross,max(gross-due,0),int(ten),int(loss),single*1000,
            single*max(0,s-60000),k,unit,frozen_y,frozen_b,entry,int(itm),usd,coin,usd+coin*s]

def band(w):
    b,kind,j,s = decode(w)
    strike = KEYS[j]
    active = s>=strike if kind%2==0 else s<=strike
    if kind>=2 and active:
        return 3
    if not active:
        return 2
    if s==strike or s in (61999,62000,62001,67999,68000,68001) or b in (299,300,301):
        return 1
    return 0

def generated(seed,dom):
    require(tuple(map(tuple,dom['witness']))==WITNESS and dom['observations']==FIELDS,'OSR_WITNESSES')
    rng = random.Random(int(seed,16))
    rows = list(WITNESS)
    # For each strike and quote, test ITM, ATM, OTM, and both physical directions.
    for j,k in enumerate(KEYS):
        for b in rng.sample(range(150,299),10):
            a = 1000*j+b
            rows.extend([(a,rng.randint(70000,99999)),(a,k),(a,rng.randrange(k)),
                         (a+8000,k),(a+12000,k),(a+4000,rng.randint(k+1,99999))])
    for b in (150,200,299,300,301,320):
        for s in (0,62000,68000):
            rows.append((2000+b,s))
        cap = min(1000+3*b,1900)
        num,den = (252000+10*cap,4) if b<300 else (184000+10*cap,3)
        ten = (num+den-1)//den
        tail = 68000+(cap+den-1)//den
        for s in (ten-1,ten,tail-1,tail):
            rows.append((2000+b,s))
    rows = list(dict.fromkeys(rows))
    buckets = [0]*4
    for w in rows:
        buckets[band(w)] += 1
    require(min(buckets)>=32 and len(rows)==sum(buckets),'OSR_DESIGN')
    return rows,buckets

def check_reference(w,row):
    require(row['row']==w and set(row)=={'result','row','log'} and len(row['log'])==3,'OSR_TRACE')
    b,kind,j,s = decode(w)
    start,close,bill = row['log']
    require(start['phase']=='QUOTES' and close['phase']=='EXPIRY' and close['s']==s,'OSR_CLOCK')
    options = [[(0,100),(2,300)],[(0,100),(1,200)]]
    if b>=300:
        options.reverse()
    def opening(z,n,side):
        strike = KEYS[z]
        per = (1000,450,b,80)[z]+(strike-60000 if side%2 else 0)
        charged = n*(per-20*int(side>=2))
        locked = n*strike if side==3 else 0
        units = n if side==2 else 0
        price = charged if side<2 else locked+60000*units-charged
        return dict(index=z,count=n,side=side,k=strike,premium=charged,lockedCash=locked,
                    lockedBTC=units,outlay=price)
    def observe(o):
        k,n,r = o['k'],o['count'],o['side']
        trigger = (s>=k,s<=k,s>=k,s<=k)[r]
        if r<2:
            coin = 0
            usd = abs(s-k)*n if trigger else 0
        else:
            coin = n*int((r==2 and not trigger) or (r==3 and trigger))
            usd = k*(n-coin)
            require(coin*s+usd == n*min(s,k),'OSR_COLLATERAL')
        return dict(exercised=int(trigger),cash=usd,coin=coin,mark=coin*s+usd)
    def portfolio(legs):
        positions = [opening(i,n,0) for i,n in legs]
        return dict(legs=positions,cost=sum(v['premium'] for v in positions),count=sum(n for _,n in legs))
    packages = [portfolio(orders) for orders in options]
    single = portfolio([(0,250)])
    leg = opening(j,1,kind)
    require(start==dict(phase='QUOTES',alternatives=packages,single=single,leg=leg),'OSR_OPEN')
    require(packages[0]['cost']<=packages[1]['cost'],'OSR_PRECOMMIT')
    paid = [observe(o) for o in packages[0]['legs']]
    base = [observe(single['legs'][0])]
    delivered = observe(leg)
    require(close==dict(phase='EXPIRY',s=s,payout=paid,control=base,delivered=delivered),'OSR_DELIVERY')
    due = 200000*int(s>=62000)+1800000*int(s>=68000)
    got = sum(o['cash'] for o in paid)
    left = got-due
    require(left>=0 and base[0]['cash']>=due and
            bill==dict(phase='PAYMENT',bill=due,remaining=left),'OSR_LIABILITY')
    cost = packages[0]['cost']
    full = [due,cost,got,left,int(got>=10*cost),int(left<cost),single['cost'],base[0]['cash'],
            leg['k'],leg['premium'],leg['lockedCash'],leg['lockedBTC'],leg['outlay'],
            delivered['exercised'],delivered['cash'],delivered['coin'],delivered['mark']]
    require(all(type(v) is int for v in row['result']) and row['result']==full,'OSR_LEDGER')

def coverage(rows,outputs):
    data = dict(zip(map(tuple,rows),outputs,strict=True))
    require(len(data)==len(rows) and tuple(data)[:len(WITNESS)]==WITNESS,'OSR_MANDATORY')
    observed = [0]*4
    roles = set()
    for w,y in data.items():
        b,kind,j,s = decode(w)
        group = (3 if kind>=2 and y[13] else 2 if not y[13] else
                 1 if y[8]==s or s in (61999,62000,62001,67999,68000,68001) or b in (299,300,301) else 0)
        require(group==band(w) and y[2]==y[0]+y[3] and y[7]>=y[0],'OSR_STATUS')
        observed[group] += 1
        roles.add((kind,j))
        if kind>=2:
            require(y[16]==min(y[8],s) and y[12]==60020-(1000,450,b,80)[j],'OSR_SHORT')
        if s==68000:
            require(y[2:6]==[2000000,0,1,1],'OSR_LOSS_AT_TEN')
    require(min(observed)>=32 and len(roles)==16,'OSR_BUCKETS')
    for inp,*expect in load(BASE/'known.json')['rows']:
        y = data[tuple(inp)]
        require(y[:4]+y[10:12]+y[14:16]==expect,'OSR_KNOWN')
    for b in (150,200,299,300,301,320):
        need = min(100000+300*b,190000)
        require(all(data[2000+b,s][1]==need and data[2000+b,s][3]==0
                    for s in (0,62000,68000)),'OSR_CONTROLS')
    return observed

def check_source(item,raw):
    name = item['id']+'.json'
    require(item['id'] in ANCHORS,'OSR_ANCHOR')
    text = (BASE/name).read_bytes()
    fact = load(BASE/name)
    require(len(text)==item['bytes'] and h(text)==item['raw_sha256']==raw['files'][name] and
            fact['url']==item['url'] and fact['section']==item['locator'] and fact['fingerprints']
            and all(len(r['sha256'])==64 and r['words']>0 for r in fact['fingerprints']),'OSR_SOURCE')

def check_setup(raw,dom):
    require(dom['entry']=='settleOsr' and dom['name']=='Osr' and dom['observations']==FIELDS
            and dom['anchors']==ANCHORS and raw['fork']==FORK and raw['compiler'].startswith('Node v'),'OSR_SCOPE')
    lock = load(BASE/'lock.json')
    require(dom['versions']==lock['version'] and
            lock['files']=={n:h((BASE/n).read_bytes()) for n in ('OSR01.json','OSR02.json','setup.json',
                                                               'known.json','run.cjs','projection.py')},'OSR_LOCK')
    files = {k:v for k,v in lock['files'].items() if k.endswith('.json')}
    require(files==raw['files'] and raw['source']==lock['files']['run.cjs'] and
            raw['setup']==load(BASE/'setup.json') and
            raw['programs']==dict(settleOsr=raw['source'],listing=files['OSR01.json'],guide=files['OSR02.json']),'OSR_ENTRY')
    catalog = {item['id']:item for item in load(C/'sources.json')}
    require(h([catalog[i] for i in ANCHORS])==lock['sources'],'OSR_CATALOG')
    for name in ANCHORS:
        check_source(catalog[name],raw)

def vector_reference(source,raw,dom,pins):
    lock = pins['control/refs/OSR/lock.json']
    provenance = h([source,raw['programs'],raw['files'],raw['source'],lock,
                    pins['control/refs/OSR/projection.py'],pins['control/diff.py']])
    return dict(mode='VECTORS',source_digest=source,artifact_digest=h(raw['programs']),
                build_lock=lock,fixture_digest=h([raw['setup'],raw['files']['known.json']]),
                evm_fork=None,reference_entry=dom['entry'],vector_provenance=provenance)

def manifest(diff):
    for row,name in zip(diff['strata'],('ITM_BUY','QUOTE_OR_STRIKE','NO_EXERCISE','SELL_DELIVERY'),strict=True):
        row['obligations'].append(name)
    for item in diff['mutants']:
        item['expected'] = 'AMOUNT' if item['id'] in ('MULTIPLIER','SOLO','NO_BID','PAY_TWICE') else 'STATE'
