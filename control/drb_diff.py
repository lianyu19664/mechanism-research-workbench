"""DRB public-rule scenarios. Independent signed payoff and fee projection."""
import random
import re
from common import C, canon, h, load, require

BASE = C / 'refs' / 'DRB'
FORK = 'deribit-inverse-20260801'
FIELDS = ['gross','converted','retained','nearFee','farFee','futureFee','extra','total']
ANCHORS = ['DRB0'+str(i) for i in range(1,7)]
K, U = 10000, 7500
TRIGGERS = {
    'NO_CASH': ((10100,5),0),
    'WRONG_STRIKE': ((10100,5),1),
    'NO_NET': ((9900,3),2),
    'NEW_LOTS': ((10100,5),5),
    'WEEKLY': ((10100,2),5),
    'NO_CAP': ((10001,2),3),
    'FREE_QUARTER': ((10100,3),5),
    'FEE_AT_ENTRY': ((10100,3),5),
    'EXEMPT_PUT': ((9900,5),4),
    'IGNORED_COST': ((10100,50015),7),
    'ATM_CALL': ((10000,3),1),
}
MUTANTS = ' '.join(TRIGGERS)

def domain(w):
    s, tag = w
    require(type(s) is int and type(tag) is int and 1 <= s <= 40000 and
            0 <= tag < 100000,'DRB_DOMAIN')

def check_source(item, raw):
    require(item['id'] in ANCHORS,'DRB_SOURCE_ID')
    name = item['id'] + '.json'
    data = (BASE/name).read_bytes()
    rule = load(BASE/name)
    require(item['url'] == rule['url'] and item['locator'] == rule['section'] and
            item['id'] == rule['id'] and rule['fingerprints'] and
            all(re.fullmatch('[a-f0-9]{64}',f['sha256']) and f['words']>0 for f in rule['fingerprints']) and
            item['bytes'] == len(data) and item['raw_sha256'] == h(data) == raw['files'][name],
            'DRB_TRANSLATION_PIN')

def check_setup(raw, dom):
    require(dom['entry']=='DrbInverseRules' and dom['anchors']==ANCHORS and
            dom['observations']==FIELDS and dom['name']=='Drb','DRB_BINDING')
    require(set(raw)=={'raw','files','programs','setup','source','fork','compiler'} and
            raw['fork']==FORK and re.fullmatch(r'Node v[0-9]+[.][0-9]+[.][0-9]+',raw['compiler']),
            'DRB_RUNNER')
    names = [i+'.json' for i in ANCHORS]+['run.cjs','known.json']
    files = {i:h((BASE/i).read_bytes()) for i in names}
    require(load(BASE/'lock.json')=={'version':'DRB-HEDGE.1','files':files},'DRB_LOCK')
    files['lock.json']=h((BASE/'lock.json').read_bytes())
    require(raw['files']==files and raw['source']==files['DRB01.json'] and
            raw['programs']=={'DrbInverseRules':files['run.cjs']},'DRB_FILES')
    check = dict(K=75000,k=10000,unit=7500,expiryRule='2026-08-01',
                 fixing=dict(startUtc='07:30',endUtc='08:00',sampleSeconds=4),
                 settlement='aggregate conversions, then clip to old position',
                 denominator='7500*s',transmitted=False)
    require(canon(raw['setup'])==canon(check),'DRB_SETUP')
    catalog={a['id']:a for a in load(C/'sources.json')}
    for name in ANCHORS:
        check_source(catalog[name],raw)

def generated(seed,dom):
    known = load(BASE/'known.json')
    require(known['witness']==dom['witness'] and dom['observations']==FIELDS,'DRB_WITNESSES')
    rows=list(map(tuple,known['witness']))
    rng=random.Random(int(seed,16))
    prices=([9900,9988,9989,9999] + rng.sample(range(9901,9988),12)
          + [10001,10012,10013,10100] + rng.sample(range(10014,10100),12))
    # Hold inventory fixed across both charges, and the price fixed across both portfolios.
    rows.extend((s,tag) for s in prices for tag in (2,3,4,5))
    rows.extend((s,tag) for s in (1,19976,19977,20024,20025,40000) for tag in (4,5,8,9))
    unique=list(dict.fromkeys(rows))
    return unique, counts(unique)

def counts(rows):
    bins=[0]*4
    for w in rows:
        domain(w)
        s,tag=w
        if 9900<=s<=10100 and s!=K and tag in (2,3,4,5):
            bins[2*(tag%2)+int(s>K)] += 1
    require(min(bins)>=32,'DRB_STRATA')
    return bins

def terms(tag):
    # Parametrize by the near puts sold and the far call/put pair.
    case=(tag%10)//2
    p,z=((0,0),(2,0),(2,1),(1,0),(2,2))[case]
    return p,z,(10000+tag//10 if tag>=10 and z else 0)

def predict(w,mut=''):
    domain(w)
    require(not mut or mut in TRIGGERS,'DRB_MUTANT')
    s,tag=w
    p,z,d=terms(tag)
    f=(p-2*z)*U
    gross=4*U*max(s-K,0)
    if mut=='NO_CASH':
        gross-=z*U*s
    near=4-p if s>K or (s==K and mut=='ATM_CALL') else -p if s<K else 0
    far=(1 if mut=='WRONG_STRIKE' else 2)*z if s!=2*K else 0
    issued=U*(near+far)
    net=f+issued
    kept=min(abs(f),abs(net)) if net*f>0 else 0
    if mut=='NO_NET':
        kept=abs(f)
    if mut=='NEW_LOTS':
        kept=abs(net)
    def value(j):
        if mut=='NO_CAP' and s!=j:
            return 15000*s
        return min(15000*s,12500000*abs(s-j))
    first=abs(near)*U*value(K)
    second=z*U*value(2*K)
    if mut=='EXEMPT_PUT' and s<2*K:
        second=0
    pay=(tag%2==1 and mut!='FREE_QUARTER') or mut=='WEEKLY'
    last=kept*25000*(s if mut=='FEE_AT_ENTRY' else K) if pay else 0
    if mut=='IGNORED_COST':
        d=0
    return [gross,issued,kept,first,second,last,d,first+second+last+d*s*U]

def check_reference(w,row):
    domain(w)
    s,tag=w
    require(set(row)=={'row','log','result'} and canon(row['row'])==canon(w) and
            len(row['log'])==5 and len(row['result'])==len(FIELDS) and
            all(type(v) is int and abs(v)<2**53 for v in row['result']),'DRB_ROW')
    gross,converted,kept,near,far,fee,d,total=row['result']
    p,z,extra=terms(tag)
    old=U*(p-2*z)
    log=[]
    for i,qty in enumerate((4-p,p,z,-z)):
        strike=(1+i//2)*K
        side='CP'[i%2]
        sign=1-2*(i%2)
        gain=max(sign*(s-strike),0)
        lots=(1+i//2)*U*sign*qty if gain else 0
        obligation=qty*U*gain
        option=min(abs(obligation)*12500000,abs(qty)*U*15000*s)
        log.append([side,(1+i//2)*75000,qty,gain>0,lots,obligation,option])
    require(gross==sum(e[5] for e in log)+old*(s-K)+z*U*s==30000*max(s-K,0) and
            converted==sum(e[4] for e in log) and near==log[0][6]+log[1][6] and
            far==log[2][6]+log[3][6],'DRB_LEGS')
    net=old+converted
    require(kept==max(0,min(old,net))+max(0,min(-old,-net)) and
            fee==25000*K*kept*(tag%2) and d==extra and
            total==near+far+fee+extra*s*U,'DRB_BALANCES')
    log.append(['expiry',bool(tag%2),old,z,converted,kept,fee,d])
    require(canon(log)==canon(row['log']),'DRB_LOG')

def coverage(rows,outs):
    data=dict(zip(map(tuple,rows),outs,strict=True))
    known=load(BASE/'known.json')
    require(len(data)==len(rows) and rows[:len(known['witness'])]==known['witness'] and
            all(data[tuple(e['input'])]==e['expect'] for e in known['cases']),'DRB_KNOWN')
    for name,(w,i) in TRIGGERS.items():
        require(data[w][i]!=predict(w,name)[i],'DRB_TRIGGER_'+name)
    sizes=[0]*4
    for (s,tag),out in data.items():
        if 9900<=s<=10100 and s!=K and tag in (2,3,4,5):
            require(out[3]>0 and out[4]==(0 if tag<=3 else U*15000*s) and
                    out[2]==(15000 if s>K and tag<=3 else 0) and
                    out[5]==(3750000000000 if tag==3 and s>K else 0),'DRB_OBSERVED')
            sizes[2*(tag%2)+int(out[0]>0)] += 1
    require(sizes==counts(rows),'DRB_OBSERVED_STRATA')
    for sign in (-1,1):
        paired=[s for s,tag in data if tag==2 and 0<sign*(s-K)<=100 and
                all((s,v) in data for v in (3,4,5))]
        require(len(paired)>=16,'DRB_PAIRED')
        for s in paired:
            require(data[s,4]==data[s,5] and
                    data[s,3][7]-data[s,2][7]==(3750000000000 if sign>0 else 0),'DRB_TERM')
    require(data[10100,49995][7]<data[10100,1][7]==data[10100,50005][7]<
            data[10100,50015][7],'DRB_COST_FLIP')
    return sizes

def vector_reference(source,raw,dom,pins):
    lock=pins['control/refs/DRB/lock.json']
    require(lock==raw['files']['lock.json'],'DRB_PINNED_LOCK')
    provenance=h([source,raw['files'],raw['programs'],raw['source'],lock,
                  pins['control/drb_diff.py'],pins['control/diff.py']])
    return dict(mode='VECTORS',source_digest=source,artifact_digest=h(raw['programs']),
                build_lock=lock,fixture_digest=h(raw['setup']),evm_fork=None,
                reference_entry=dom['entry'],vector_provenance=provenance)

def manifest(d):
    d['max_steps']=5
    bands=('WEEKLY_DOWN','WEEKLY_UP','QUARTER_DOWN','QUARTER_UP')
    for entry,band in zip(d['strata'],bands,strict=True):
        entry['obligations'].append(band)
    for m in d['mutants']:
        m['expected']='AMOUNT' if m['id'] in ('NO_CASH','WRONG_STRIKE','NO_NET','ATM_CALL') else 'FEE'
