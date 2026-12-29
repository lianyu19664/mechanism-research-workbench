"""Closed-form projection of a conditional two-window S:SM ledger."""
import random
import re
from common import C, canon, h, load, require

BASE = C/'refs'/'DRC'
FORK = 'deribit-ssm-close-v1'
ANCHORS = ['DRC0'+str(i) for i in range(1,8)]
FIELDS = ['peakGap','shortLeft','longLeft','earlyDebit','earlyCredit','requiredTopup',
          'costA','costB','worstCost','status']
TRIGGERS = {
    'NO_STRESS': ((13310,26999),5),
    'LONG_CASH': ((13310,26999),5),
    'REJECT_EQUAL': ((12100,22883),9),
    'FINAL_GAP': ((41273,22906),0),
    'FREE_GAP': ((10780,20000),9),
    'PAIR_FEE': ((12100,22883),3),
    'DROP_CREDIT': ((25421,20000),5),
    'A_ONLY': ((25421,20000),8),
    'NO_SPLIT_COST': ((0,2000),6),
    'REUSE_A': ((13310,2000),7),
    'STRICT_CAP': ((10890,47500),9),
    'STALE_MARK': ((26631,24052),5)
}
MUTANTS = ' '.join(TRIGGERS)

def decode(w):
    x,y=w
    require(type(x) is int and type(y) is int and 0<=x<58564 and 0<=y<82500,'DRC_INPUT')
    mode,code=divmod(x,14641)
    i,code=divmod(code,1331)
    c,code=divmod(code,121)
    v,u=divmod(code,11)
    kind,res=divmod(y,27500)
    j,b=divmod(res,2500)
    require(max(i,j)+max(u,v)+c<=10,'DRC_POSITION')
    return u,v,c,i,j,mode%2,mode>=2,kind,b

def predict(w,mut=''):
    u,v,c,i,j,r,sell_first,kind,b=decode(w)
    peak=v if sell_first and mut!='FINAL_GAP' else max(v-u,0)
    paid,credit=1053*u+583*c,447*v
    due=2000-1147*u-1617*c-447*v
    if mut=='LONG_CASH':
        due-=300*(10-v-c)
    if mut=='STALE_MARK':
        due-=450*(10-u-c)
    if mut=='DROP_CREDIT':
        due+=credit
    if mut=='PAIR_FEE':
        paid+=3*c
        due+=3*c
    need=0 if kind==2 or mut=='NO_STRESS' else max(0,due)
    # Eliminate late single purchases via both flatness equations. A and B
    # have different split penalties, and can optimise their pair counts apart.
    if mut=='REUSE_A':
        j=i
    a=4030+300*u+180*c-97*v
    f=3930+50*u+190*c+163*v
    if mut!='NO_SPLIT_COST':
        a+=23*(10-v-c-i)
        f+=13*(10-v-c-j)
    if mut=='PAIR_FEE':
        a+=3*(c+i)
        f+=3*(c+j)
    worst=a if mut=='A_ONLY' else max(a,f)
    cap=4390 if kind==1 else 4300
    if peak>r and mut!='FREE_GAP':
        state=1
    elif b<need or (mut=='REJECT_EQUAL' and b==need):
        state=2
    else:
        state=3 if worst>cap or (mut=='STRICT_CAP' and cap==worst) else 0
    return [peak,10-u-c,10-v-c,paid,credit,need,a,f,worst,state]

def check_reference(w,row):
    u,v,c,i,j,r,sell_first,kind,b=decode(w)
    require(set(row)=={'row','log','result'} and canon(w)==canon(row['row']) and
            len(row['result'])==len(FIELDS) and all(type(t) is int and 0<=t<2**53
            for t in row['result']),'DRC_ENVELOPE')
    cash0=20000+b
    cap=4390 if kind==1 else 4300
    log=[['OPEN',cash0,20000,r,cap]]
    gap=0

    def reconcile(window,acts,prior):
        nonlocal gap
        charge,receipt,short,long=prior
        close,sale,pair=((1053,447,583),(753,327,403),(1003,597,393))[window]
        margin=(1750,1500,1750)[window]
        totals=[0,0,0]
        for side,n in acts:
            require(n>=0,'DRC_REDUCE')
            for _ in range(n):
                totals[side]+=1
                bought,sold,paired=totals
                q=short-bought-paired
                l=long-sold-paired
                debit=charge+close*bought+pair*paired
                credit=receipt+sale*sold
                balance=cash0-debit+credit
                gap=max(gap,q-l)
                require(min(q,l)>=0 and balance>=margin*q,'DRC_PREFIX')
                log.append(['FILL',window,side,(close-3,sale+3,pair-3)[side],3,
                            10-totals[side],q,l,balance,margin*q,gap])
        return (charge+close*totals[0]+pair*totals[2], receipt+sale*totals[1],
                short-totals[0]-totals[2],long-totals[1]-totals[2])

    first=[(2,c),(0,u)]
    if sell_first:
        first.insert(0,(1,v))
    else:
        first.append((1,v))
    pre=reconcile(0,first,(0,0,10,10))
    debit,credit,q,l=pre
    open_cash=cash0-debit+credit
    stress=0 if kind==2 else 2200*q
    topup=max(stress+debit-credit-20000,0)
    failed=1 if gap>r else 2 if open_cash<stress else 0
    log.append(['GATE',open_cash,stress,topup,failed])
    costs=[]
    for branch,pairs,margin in ((1,i,1500),(2,j,1750)):
        require(open_cash>=q*margin,'DRC_REOPEN')
        log.append(['BRANCH',branch,failed!=0,open_cash,q*margin,pairs])
        paid,sold,sleft,lleft=reconcile(branch,[(0,q-pairs),(2,pairs),(1,l-pairs)],pre)
        require(sleft==lleft==0 and cash0+sold>=paid,'DRC_FLAT')
        costs.append(paid-sold)
        log.append(['FLAT',branch,paid,sold,cash0+sold-paid])
    status=failed or (3 if max(costs)>cap else 0)
    log.append(['END',max(costs),status])
    require(canon(log)==canon(row['log']) and len(log)<=47,'DRC_LOG')
    require(row['result']==[gap,q,l,debit,credit,topup,*costs,max(costs),status],'DRC_LEDGER')

def category(result):
    return (0 if result[0]==0 else 1) if result[9]==0 else (2 if result[9]==2 else 3)

def generated(seed,dom):
    known=load(BASE/'known.json')
    require(dom['witness']==known['witness']==[t['input'] for t in known['cases']] and
            dom['observations']==FIELDS,'DRC_WITNESS')
    rows=list(map(tuple,known['witness']))
    rng=random.Random(int(seed,16))
    counts=[40]*4
    for item in known['cases']:
        counts[category(item['expect'])]+=1
    # Paired wait scenarios on both sides of the interim reserve threshold.
    # Different pair fractions are allowed independently on both continuations.
    for i,j in rng.sample([(i,j) for i in range(11) for j in range(11)],40):
        rows.extend([(1331*i,2500*j+rng.randrange(2040,2451)),
                     (1331*i,2500*j+rng.randrange(1,1999))])
    for i,j in rng.sample([(i,j) for i in range(10) for j in range(10)],40):
        rows.append((14641+11+1331*i,2500*j+rng.randrange(1560,1901)))
    for n,(i,j) in enumerate(rng.sample([(i,j) for i in range(9) for j in range(9)],40)):
        # Two extra sales break the protection covenant. Two early pairs
        # break the original cost cap even if both branches pair all residuals.
        x=14641+22 if n%2 else 242
        rows.append((x+1331*i,2500*j+rng.randrange(1,901)))
    require(len(set(rows))==len(rows)==sum(counts),'DRC_DUPLICATE')
    return rows,counts

def coverage(rows,outputs):
    known=load(BASE/'known.json')
    data=dict(zip(map(tuple,rows),outputs,strict=True))
    require(rows[:len(known['witness'])]==known['witness'] and len(data)==len(rows)
            and all(data[tuple(t['input'])]==t['expect'] for t in known['cases']),'DRC_KNOWN')
    for name,(w,col) in TRIGGERS.items():
        require(data[w][col]!=predict(w,name)[col],'DRC_MUTATION_'+name)
    bins=[0]*4
    pairs=set()
    failed=set()
    for w,result in data.items():
        bins[category(result)]+=1
        u,v,c,i,j,r,reverse,kind,b=decode(w)
        if not any((u,v,c,r,reverse,kind)) and result[9] in (0,2):
            (pairs if result[9]==0 else failed).add((i,j))
        if result[9]==0:
            require(result[0]<=r and b>=result[5] and result[8]<=(4390 if kind==1 else 4300),'DRC_OK')
    require(min(bins)>=32 and sum(bins)==len(rows) and len(pairs & failed)>=40,'DRC_BANDS')
    require(data[11991,22906][9]==0 and data[41273,22906][9]==1 and data[55914,22906][9]==0,
            'DRC_ORDER')
    require(data[13310,25000][9]==2 and data[13310,80000][9]==0 and
            data[10890,20000][9]==3 and data[10890,47500][9]==0,'DRC_ABLATIONS')
    return bins

def check_source(item,raw):
    require(item['id'] in ANCHORS,'DRC_ANCHOR')
    name=item['id']+'.json'
    data=(BASE/name).read_bytes()
    fact=load(BASE/name)
    require(fact['id']==item['id'] and fact['url']==item['url'] and fact['section']==item['locator']
            and fact['fingerprints'] and all(v['words']>0 and v['locator'] and
            re.fullmatch('[a-f0-9]{64}',v['sha256']) for v in fact['fingerprints']) and
            item['bytes']==len(data) and item['raw_sha256']==h(data)==raw['files'][name],'DRC_FACT')

def check_setup(raw,dom):
    require(dom['name']=='Drc' and dom['entry']=='closeVertical' and dom['anchors']==ANCHORS and
            dom['observations']==FIELDS and dom['witness']==load(BASE/'known.json')['witness'],'DRC_BINDING')
    require(set(raw)=={'raw','source','setup','programs','files','fork','compiler'} and
            raw['fork']==FORK and re.fullmatch(r'Node v[0-9]+[.][0-9]+[.][0-9]+',raw['compiler']),'DRC_SETUP')
    names=[i+'.json' for i in ANCHORS]+['scenario.json','known.json','run.cjs','projection.py']
    files={i:h((BASE/i).read_bytes()) for i in names}
    catalog={v['id']:v for v in load(C/'sources.json')}
    require(load(BASE/'lock.json')==dict(version=dom['versions'],files=files,
            anchors=h([catalog[n] for n in ANCHORS])),'DRC_LOCK')
    files['lock.json']=h((BASE/'lock.json').read_bytes())
    require(raw['files']==files and raw['source']==files['scenario.json'] and
            raw['programs']=={'closeVertical':files['run.cjs']} and
            canon(raw['setup'])==canon(load(BASE/'scenario.json')),'DRC_FILES')
    for name in ANCHORS:
        check_source(catalog[name],raw)

def vector_reference(source,raw,dom,pins):
    lock=pins['control/refs/DRC/lock.json']
    require(lock==raw['files']['lock.json'],'DRC_PIN')
    provenance=h([source,raw['programs'],raw['files'],raw['source'],lock,
                  pins['control/refs/DRC/projection.py'],pins['control/diff.py']])
    return dict(mode='VECTORS',source_digest=source,artifact_digest=h(raw['programs']),build_lock=lock,
                fixture_digest=h(raw['setup']),evm_fork=None,reference_entry=dom['entry'],
                vector_provenance=provenance)

def manifest(diff):
    diff['max_steps']=47
    for layer,tag in zip(diff['strata'],('COVERED','ONE_LOT_GAP','STRESS_FAIL','MANDATE_FAIL'),strict=True):
        layer['obligations'].append(tag)
    for item in diff['mutants']:
        name=item['id']
        item['expected']=('FEE' if name=='PAIR_FEE' else 'AMOUNT' if name in
            ('NO_STRESS','LONG_CASH','DROP_CREDIT','A_ONLY','NO_SPLIT_COST','REUSE_A','STALE_MARK')
            else 'STATE')
