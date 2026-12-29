"""Endpoint projection of the fixed-then-sold gross reserve."""
import random
import re
from common import C, canon, h, load, require

BASE = C/'refs'/'DFX'
FORK = 'deribit-fixed-then-sold'
ANCHORS = ['DFX01','DFX02','DFX03','DFX04','DFX05']
FIELDS = ['linear80','linear125','inverse80','inverse125','cash','coin',
          'due','value','excess','fixedCashExcess','fixedCoinExcess']
TRIGGERS = {
    'FREE_SHORT': ((1000,20000),0),
    'MISS_125_CASH': ((1600,40000),1),
    'MISS_125_COIN': ((1600,25600),3),
    'EQUAL_SIZE': ((1000,20000),2),
    'INVERSE_SIDE': ((1000,16000),2),
    'EARLY_SALE': ((1000,16000),7),
    'DUE_AT_FIX': ((1000,25000),6),
    'FORGET_FLOOR': ((500,8000),6),
    'FLOOR_ONLY': ((1600,40000),6),
    'SILO_CASH': ((800,20000),9),
    'SILO_COIN': ((1600,25600),10),
}
MUTANTS=' '.join(TRIGGERS)

def domain(w):
    s,p=w
    require(type(s) is int and type(p) is int and 500<=s<=1600 and 16*s<=p<=25*s,'DFX_DOMAIN')

def bands(rows):
    sizes=[0]*4
    for w in rows:
        domain(w)
        s,p=w
        i=0 if s<=800 else 3 if s>=1250 else 1 if p<=20000 else 2
        sizes[i]+=1
    require(min(sizes)>=32,'DFX_GENERATION')
    return sizes

def generated(seed,dom):
    known=load(BASE/'known.json')
    require(known['witness']==dom['witness'] and dom['observations']==FIELDS,'DFX_BINDING')
    rng=random.Random(int(seed,16))
    rows=list(map(tuple,dom['witness']))
    for start,stop in ((500,800),(1251,1601)):
        for s in rng.sample(range(start,stop),32):
            rows.append((s,rng.randint(16*s,25*s)))
    for s in rng.sample(range(801,1250),32):
        rows.extend(((s,16*s),(s,20000),(s,25*s)))
    rows=list(dict.fromkeys(rows))
    return rows,bands(rows)

def predict(w,mut=''):
    domain(w)
    require(not mut or mut in TRIGGERS,'DFX_MUTATION')
    s,p=w
    # The chord joins the floor and participation branches. Outside
    # the straddling interval the obligation itself is affine.
    if s<=800:
        a,b=180000,0
    elif s>=1250:
        a,b=0,9*s
    else:
        a,b=500000-400*s,25*s-20000
    first=400*min(0,800-s)
    second=a-180000-first
    third=25*max(0,s-800)
    fourth=b-third
    if mut=='FREE_SHORT':
        first=0
    if mut=='MISS_125_CASH':
        second=0
    if mut=='MISS_125_COIN':
        fourth=0
    if mut=='EQUAL_SIZE':
        third=20*max(0,s-800)
    if mut=='INVERSE_SIDE':
        third=-third
    due=180000 if p<=20000 else 9*p
    # Fixed cash and fixed BTC each have two binding endpoint regimes.
    if 369*s<=360000:
        inv=180000*(p-16*s)-41*s*max(9*p-180000,0)
    else:
        inv=180000*(25*s-p)-41*s*max(180000-9*p,0)
    if 171*s<=180000:
        lin=6*(p-16*s)-max(9*p-180000,0)
    else:
        lin=3*(25*s-p)-max(180000-9*p,0)
    if mut=='SILO_CASH':
        inv=0
    if mut=='SILO_COIN':
        lin=0
    if mut=='DUE_AT_FIX':
        due=max(180000,180*s)
    if mut=='FORGET_FLOOR':
        due=9*p
    if mut=='FLOOR_ONLY':
        due=180000
    if mut:
        a,b=180000+first+second,third+fourth
        value=a*s+b*(20*s if mut=='EARLY_SALE' else p)
        excess=value-s*due
    else:
        excess=0
        if 800<s<1250:
            excess=(25*s-20000)*(p-16*s) if p<=20000 else (20000-16*s)*(25*s-p)
        value=due*s+excess
    return [first,second,third,fourth,a,b,due,value,excess,inv,lin]

def check_reference(w,row):
    domain(w)
    s,p=w
    require(set(row)=={'row','log','result'} and canon(w)==canon(row['row']) and
            len(row['result'])==len(FIELDS) and all(type(v) is int and abs(v)<2**53 for v in row['result']),
            'DFX_RECEIPT')
    v=row['result']
    cash,coin,due,total,gap,inv,lin=v[4:]
    log=[['fix','07:30','08:00',4,100*s]]
    for i,(name,strike,qty) in enumerate((('USDC',800,-20),('USDC',1250,20),
                                          ('BTC',800,25),('BTC',1250,-16))):
        active=s>strike
        issued=(10*qty*strike if i>=2 else qty) if active else 0
        pay=qty*max(s-strike,0)*(1 if i>=2 else 20)
        require(pay==v[i],'DFX_STRIKE')
        log.append([name,strike*100,qty,active,issued,pay])
    require(cash==180000+v[0]+v[1] and coin==v[2]+v[3] and cash>=0 and coin>=0,'DFX_CREDIT')
    require(due==max(180000,9*p) and total==cash*s+coin*p and gap==total-due*s,'DFX_SALE')
    require(inv==4500000*s+max(180000,369*s-180000)*p-41*s*due and
            lin==max(180000-96*s,75*s)+6*p-due,'DFX_RELAXED')
    log.extend([['credited',cash,coin],['sellAll',5*p,p*coin,total],
                ['obligation',due,gap],['benchmarks',inv,lin]])
    require(canon(log)==canon(row['log']),'DFX_TIMELINE')

def coverage(rows,outputs):
    data=dict(zip(map(tuple,rows),outputs,strict=True))
    known=load(BASE/'known.json')
    require(len(data)==len(rows) and rows[:len(known['witness'])]==known['witness'] and
            all(data[tuple(z['input'])]==z['expect'] for z in known['cases']),'DFX_KNOWN')
    for name,(w,col) in TRIGGERS.items():
        require(data[w][col]!=predict(w,name)[col],'DFX_MUTANT_'+name)
    sizes=[0]*4
    for (s,p),v in data.items():
        a,b,due,total,gap,inv,lin=v[4:]
        require(0<=gap<=20000*s and 0<=inv<=1620000*s and 0<=lin<=43200,'DFX_CAP')
        require(a+16*b==max(180000,144*s) and a+25*b==max(180000,225*s),'DFX_ENDPOINTS')
        require((s<=1250 and v[1]==v[3]==0) or (s>1250 and v[1]>0>v[3]),'DFX_FAR_LEGS')
        layer=0 if b==0 else 3 if a==0 else 1 if due==180000 else 2
        sizes[layer]+=1
    require(sizes==bands(rows),'DFX_OBSERVATIONS')
    paired=[s for s,p in data if 800<s<1250 and p==20000 and
            (s,16*s) in data and (s,25*s) in data]
    require(len(paired)>=32,'DFX_SAME_SETTLEMENT')
    for s in paired:
        lo,mid,hi=(data[s,p] for p in (16*s,20000,25*s))
        require(lo[:6]==mid[:6]==hi[:6] and lo[8]==hi[8]==0 and
                mid[8]==20000*s-400*(s-1000)**2,'DFX_CENTER')
    require(data[1000,20000][8]==20000000 and data[800,20000][9]==1296000000 and
            data[1250,20000][9]==2025000000 and data[800,20000][10]==data[1600,25600][10]==43200,
            'DFX_TIGHT')
    return sizes

def check_source(item,raw):
    key=item['id']
    require(key in ANCHORS,'DFX_ANCHOR')
    fact=load(BASE/'rules.json')['facts'][ANCHORS.index(key)]
    require(key==fact['id'] and item['url']==fact['url'] and item['locator']==fact['section']
        and item['bytes']==len(canon(fact)) and item['raw_sha256']==h(fact)
        and fact['fingerprints'] and all(re.fullmatch('[a-f0-9]{64}',f['sha256']) and f['words']>0
                                       for f in fact['fingerprints'])
        and raw['files']['rules.json']==h((BASE/'rules.json').read_bytes()),'DFX_SOURCE')

def check_setup(raw,dom):
    require(dom['entry']=='settleTrack' and dom['name']=='Dfx' and dom['anchors']==ANCHORS and
            dom['observations']==FIELDS and raw['fork']==FORK and
            re.fullmatch(r'Node v[0-9]+[.][0-9]+[.][0-9]+',raw['compiler']),'DFX_ENV')
    require(set(raw)=={'fork','compiler','source','files','programs','setup','raw'},'DFX_ENVELOPE')
    files={name:h((BASE/name).read_bytes()) for name in ('rules.json','run.cjs','projection.py','known.json')}
    catalog={i['id']:i for i in load(C/'sources.json')}
    require(load(BASE/'lock.json')==dict(version=dom['versions'],files=files,
            anchors=h([catalog[i] for i in ANCHORS])),'DFX_LOCK')
    files['lock.json']=h((BASE/'lock.json').read_bytes())
    require(raw['files']==files and raw['source']==files['run.cjs'] and
            raw['programs']=={'settleTrack':files['run.cjs'],'ruleTable':files['rules.json']},'DFX_PROGRAM')
    rules=load(BASE/'rules.json')
    require(rules['entry']==dom['entry'] and canon(raw['setup'])==canon(rules['synthetic'])
            and raw['setup']['transmitted'] is False and raw['setup']['feesOutside'] is True,'DFX_TERMS')
    for i in ANCHORS:
        check_source(catalog[i],raw)

def vector_reference(source,raw,dom,pins):
    lock=pins['control/refs/DFX/lock.json']
    require(raw['files']['lock.json']==lock,'DFX_PIN')
    provenance=h([source,raw['programs'],raw['files'],raw['source'],lock,
                  pins['control/refs/DFX/projection.py'],pins['control/diff.py']])
    return dict(mode='VECTORS',source_digest=source,artifact_digest=h(raw['programs']),
                build_lock=lock,fixture_digest=h(raw['setup']),evm_fork=None,
                reference_entry=dom['entry'],vector_provenance=provenance)

def manifest(diff):
    diff['max_steps']=9
    bands=('FLOOR_CASH','MIXED_FLOOR','MIXED_PARTICIPATION','BTC_ONLY')
    for layer,tag in zip(diff['strata'],bands,strict=True):
        layer['obligations'].append(tag)
    for item in diff['mutants']:
        item['expected']='TIME' if item['id'] in ('EARLY_SALE','DUE_AT_FIX') else 'AMOUNT'
