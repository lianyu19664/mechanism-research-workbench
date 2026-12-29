"""No network. Analytic cuts independent of the event-by-event reference."""
import random
import re
from common import C, canon, h, load, require

BASE = C / 'refs' / 'UMB'
FORK = 'binance-um-trigger-v1'
ANCHORS = ['UMB0'+str(i) for i in range(1,7)]
FIELDS = ['inBand','markOff','lastOff','markOn','lastOn','firstNeed','markOffCost',
          'lastOffCost','markOnCost','lastOnCost','offCost','choiceCost','released']
MUTANTS = ('SWAP_WORK DIRECT_AT_LOW GUARD_AT_START SELL_STRICT OVERLOOK_BAND BAND_STRICT '
           'MARK_DENOM LAST_MARGIN TOUCH_SAFE SAME_ROUND BLOCK_EXPIRES SKIP_SECOND '
           'AFTER_PATH FORCE_GUARD FIX_MARGIN')
# Missing coverage on the extra path, columns [M-off,L-off,M-on,L-on].
EXTRA = ((0,0,0,0),(1,1,0,0),(0,1,1,1),(1,0,1,1),(0,0,0,0))

def decode(w):
    m, tag = w
    require(type(m) is int and type(tag) is int and 0 <= tag < 100000,'UMB_INPUT')
    j,l = divmod(tag,10000)
    require(9400 <= m <= 9700 and 9400 <= l <= 9700,'UMB_PRICE')
    return m,l,j%5,(9550 if j>=5 else 9500)

def predict(w,mut=''):
    m,l,k,end = decode(w)
    def cash(mark):
        if mut == 'FIX_MARGIN':
            return max(0,9600-mark)
        return max(0,1+((949949 if mut=='TOUCH_SAFE' else 949950)-99*mark)//100)
    first,late = cash(l if mut=='LAST_MARGIN' else m),cash(end)
    low = 9620+int(mut=='DIRECT_AT_LOW')-int(mut=='SELL_STRICT')
    high = 9650+int(mut=='GUARD_AT_START')-int(mut=='SELL_STRICT')
    denom = m if mut=='MARK_DENOM' else l
    allowed = 500*abs(m-l)+int(mut=='BAND_STRICT') <= denom
    left,right = (l,m) if mut=='SWAP_WORK' else (m,l)
    hits = [left<low,right<low,left<high and (allowed or mut=='OVERLOOK_BAND'),
            right<high and (allowed or mut=='OVERLOOK_BAND')]
    primary = []
    for i,hit in enumerate(hits):
        recover = k==4 and i>=2 and mut!='BLOCK_EXPIRES'
        if mut=='SAME_ROUND' and hit:
            primary.append(0)
        else:
            primary.append(first if hit or recover else max(first,late))
    other = [late*v for v in EXTRA[0 if mut=='SKIP_SECOND' else k]]
    costs = list(map(max,primary,other))
    fixed = min(costs[:2])
    all_orders = min(costs)
    if mut=='AFTER_PATH':
        fixed = max(min(primary[:2]),min(other[:2]))
        all_orders = max(min(primary),min(other))
    if mut=='FORCE_GUARD':
        all_orders = min(costs[2:])
    return [int(allowed),*map(int,hits),first,*costs,fixed,all_orders,fixed-all_orders]

def generated(seed,dom):
    known = load(BASE/'known.json')
    require(known['witness']==dom['witness'] and dom['observations']==FIELDS,'UMB_WITNESS')
    rows = list(map(tuple,known['witness']))
    rng = random.Random(int(seed,16))
    pools = [
        [(m,l) for m in range(9620,9650) for l in (m,min(9650,m+1))],
        [(a,b) for m in range(9596,9620) for l in (9650,9660) for a,b in ((m,l),(l,m))],
        [(m,m) for m in range(9551,9620)],
        [(m,l) for m in range(9650,9701) for l in (9650,9699)]
    ]
    for pool in pools:
        options = [(m,l+s) for m,l in pool for s in (0,50000) if (m,l+s) not in rows]
        rows.extend(rng.sample(options,34))
    # Extra tapes test early closure, a conflicting branch and deferred recovery.
    for j in range(10):
        for m in rng.sample(range(9400,9701),2):
            w = (m,10000*j+rng.randint(9400,9700))
            if w not in rows:
                rows.append(w)
    require(len(set(rows))==len(rows),'UMB_UNIQUE')
    return rows,counts(rows)

def category(w):
    m,l,k,e = decode(w)
    band = 499*l <= 500*m <= 501*l
    plain = (m <= 9619 and k not in (1,3)) or (l <= 9619 and k not in (1,2))
    protected = k==4 or (k in (0,1) and band and min(m,l)<9650)
    if m<=e or (plain and protected):
        return 2
    if protected:
        return 0
    return 1 if plain else 3

def counts(rows):
    totals = [0]*4
    for w in rows:
        totals[category(w)] += 1
    require(min(totals)>=32,'UMB_SEEDED_BANDS')
    return totals

def check_reference(w,row):
    m,l,k,y = decode(w)
    require(set(row)=={'row','log','result'} and row['row']==w and len(row['log'])==5,'UMB_SCHEMA')
    def point(pair):
        index,last = pair
        bid,ask = index-1,index+1
        require(bid+ask==2*index,'UMB_BASIS')
        mark = sorted((index,index,last))[1]
        return dict(index=index,bid=bid,ask=ask,last=last,price1=index,price2=index,mark=mark,
                    equity=100*mark-949950,margin=mark,band=499*last<=500*mark<=501*last)
    normal = list(map(point,[(9650,9650),(9620,9650),(9650,9620)]))
    last = (y,y)
    paths = [[(m,l),(9640,9640),last]] if k==4 else [[(m,l),last]]
    if k in (1,2,3):
        paths.append([{1:(9640,9640),2:(9619,9650),3:(9650,9619)}[k],last])
    tapes = [list(map(point,t)) for t in paths]
    expected = dict(normal=normal,stress=tapes)
    require(canon(row['log'][0])==canon(expected) and
            all(q['equity']>q['margin'] for q in normal),'UMB_HISTORY')
    costs,hits = [],[]
    for i,event in enumerate(row['log'][1:]):
        guard = i>=2
        source = ('mark','last')[i%2]
        stop = 9649 if guard else 9619
        def eligible(q,s):
            return q[source]<=s and (q['band'] or not guard)
        at = [next(j for j,q in enumerate(t) if eligible(q,stop)) for t in tapes]
        hits.append(int(at[0]==0))
        x = event['x']
        require(type(x) is int and 0<=x<=200,'UMB_AMOUNT')
        def danger(t,a):
            return next((j for j,q in enumerate(t) if 99*q['mark']+100*a<=949950),-1)
        crosses = [[danger(t,x),danger(t,x-1) if x else None] for t in tapes]
        next_tick = [eligible(q,stop+1) for q in normal]
        require(any(next_tick) and not any(eligible(q,stop) for q in normal),'UMB_SILENT_EDGE')
        require(canon(event)==canon(dict(guard=guard,source=source,stop=stop,next=next_tick,
                    at=at,x=x,crossings=crosses)),'UMB_QUALIFY')
        require(all(a<0 or i0<a for i0,(a,b) in zip(at,crosses,strict=True)) and
                (x==0 or any(0<=b<=i0 for i0,(a,b) in zip(at,crosses,strict=True))),'UMB_TIGHT')
        costs.append(x)
    first = tapes[0][0]
    need = max(0,(100+first['margin']-first['equity'])//100)
    off,choice = min(costs[:2]),min(costs)
    require(all(type(v) is int for v in row['result']) and row['result']==
            [int(first['band']),*hits,need,*costs,off,choice,off-choice],'UMB_RECONCILE')

def coverage(rows,outputs):
    known = load(BASE/'known.json')
    data = dict(zip(map(tuple,rows),outputs,strict=True))
    require(len(rows)==len(data) and rows[:len(known['witness'])]==known['witness'],'UMB_REPLAY')
    totals = [0]*4
    for w,out in data.items():
        raw,guard = min(out[6:8]),min(out[8:10])
        band = 0 if guard<raw else 1 if raw<guard else 2 if raw==out[5] else 3
        require(band==category(w) and out[10:]==[raw,min(raw,guard),max(0,raw-guard)],'UMB_STRATUM')
        totals[band] += 1
    require(totals==counts(rows),'UMB_OBSERVED')
    for fact in known['decisions']:
        vals = data[tuple(fact['input'])]
        require(vals[6:10]==fact['reserve'] and vals[-1]==fact['saving'],'UMB_DECISION')
    require(data[9649,9650][3:5]==[1,0] and data[9650,9649][3:5]==[0,1] and
            data[9595,9595][5]==1 and data[9596,9596][5]==0 and
            data[9481,9500][0]==data[9519,9500][0]==1 and data[9520,9500][0]==0,'UMB_EDGES')
    return totals

def check_source(item,raw):
    require(item['id'] in ANCHORS,'UMB_ID')
    path = item['id']+'.json'
    book = load(BASE/path)
    data = (BASE/path).read_bytes()
    require(book['id']==item['id'] and book['url']==item['url'] and book['section']==item['locator']
            and book['rule']==item['usage'] and book['fingerprints']
            and all(d['words']>0 and d['locator'] and re.fullmatch('[0-9a-f]{64}',d['sha256'])
                    for d in book['fingerprints']) and item['bytes']==len(data)
            and raw['files'][path]==item['raw_sha256']==h(data),'UMB_RULE')

def check_setup(raw,dom):
    require(raw['fork']==FORK and re.fullmatch(r'Node v[0-9]+[.][0-9]+[.][0-9]+',raw['compiler'])
            and set(raw)=={'fork','compiler','files','setup','raw','programs','source'},'UMB_META')
    require(dom['entry']=='isolatedTrigger' and dom['name']=='Umb' and dom['anchors']==ANCHORS
            and dom['observations']==FIELDS,'UMB_BINDING')
    files = {name:h((BASE/name).read_bytes()) for name in
             [i+'.json' for i in ANCHORS]+['run.cjs','known.json','projection.py']}
    require(load(BASE/'lock.json')==dict(version=dom['versions'],files=files),'UMB_FILES')
    files['lock.json'] = h((BASE/'lock.json').read_bytes())
    require(raw['files']==files and raw['source']==files['UMB01.json'] and
            raw['programs']=={dom['entry']:files['run.cjs']},'UMB_CODE')
    setup = dict(preTradeBTC=1,entryUSDT=10000,isolatedCents=50050,maintenanceBps=100,cumCents=0,
                 protectionBps=20,spreadBase='last',tickUSDT=1,topUpUSDT=1,
                 normal=[[9650,9650],[9620,9650],[9650,9620]],fundingBps=0,basisSeconds=30,
                 assumedFills=0,transmitted=False)
    require(canon(setup)==canon(raw['setup'])==canon(load(BASE/'known.json')['setup']),'UMB_FIXTURE')
    catalog = {s['id']:s for s in load(C/'sources.json')}
    for key in ANCHORS:
        check_source(catalog[key],raw)

def vector_reference(source,raw,dom,pins):
    lock = pins['control/refs/UMB/lock.json']
    require(lock==raw['files']['lock.json'],'UMB_PIN')
    provenance = h([source,raw['files'],raw['programs'],raw['source'],lock,
                    pins['control/refs/UMB/projection.py'],pins['control/diff.py']])
    return dict(mode='VECTORS',source_digest=source,artifact_digest=h(raw['programs']),
                build_lock=lock,fixture_digest=h(raw['setup']),evm_fork=None,
                reference_entry=dom['entry'],vector_provenance=provenance)

def manifest(diff):
    diff['max_steps'] = 5
    for layer,tag in zip(diff['strata'],('GUARD_LOWER','PLAIN_LOWER','FIRST_BINDING','LATE_BINDING'),strict=True):
        layer['obligations'].append(tag)
    for it in diff['mutants']:
        it['expected'] = ('TIME' if it['id'] in ('SAME_ROUND','BLOCK_EXPIRES') else 'AMOUNT'
                          if it['id'] in ('LAST_MARGIN','TOUCH_SAFE','FIX_MARGIN') else 'STATE')
