"""VE-CLAIM DIFF/KERNEL evidence and static SEAL obligations."""
from common import C, OUT, h, load, save
from .projection import MUTANTS, generated, predict
from .receipt import ROOT, LOCK_FILES, bind, check_files, need
from .trace import T, check_setup, check_reference
import os
import subprocess

# Anchor mutant evidence to mandatory rows so the core is invariant across seeds.
# Each record names the row, changed column and both values.
TRIGGERS = {
    'EARLY_KICK': ([0,100],0,1,0),
    'QUOTE_PAYS': ([0,100],1,0,110),
    'QUOTE_RESETS': ([30,20],2,100,40),
    'IGNORE_KICK': ([30,20],9,380,440),
    'TIE_MINT': ([30,30],4,1,0),
    'LIMIT_FIRST': ([30,20],6,330,210),
    'POSTPONE_RESET': ([30,20],11,730,1210),
    'DUPLICATE_TOTAL': ([30,20],10,350,730),
    'NO_SECOND_MINT': ([30,20],10,350,0),
    'NO_BOOST': ([30,20],9,380,200),
    'DROP_CREDIT': ([30,20],9,380,270),
}


def inputs(job,dom):
    need(job['family']=='VE' and job['id']=='VE-CLAIM','FAMILY')
    need(dom==load(C/'editions/VE-CLAIM.json')['domain'],'BINDING')
    groups,cov = generated(job['seed'],dom)
    for prior in job['meta']['priorSeeds']:
        groups.extend(generated(prior['seed'],dom)[0])
    groups.extend(tuple(w) for w in job['extra'])
    rows = [list(w) for w in dict.fromkeys(groups)]
    need(all(len(w)==2 and all(type(x) is int and 0<=x<=100 for x in w) for w in rows),'ROW_DOMAIN')
    need(cov==[32]*4 and rows[:len(dom['witness'])]==dom['witness'],'GROUPS')
    return rows


def observed(rows,outs):
    seen = [set() for _ in range(4)]
    for (c,k),values in zip(rows,outs,strict=True):
        need(values[0]==1 and values[4]==int(k<=c) and values[5]==min(c,k),'ORDER')
        if not values[4]:
            group = 2
        elif c==values[5]:
            group = 1
        elif c<=30:
            group = 3
        else:
            group = 0
        seen[group].add((c,k))
    counts = list(map(len,seen))
    need(min(counts)>=32 and sum(counts)==len(rows),'OBSERVED_GROUPS')
    return counts


def boundaries(rows,outs):
    table = {tuple(w):v for w,v in zip(rows,outs,strict=True)}
    need(table[0,100][11]==610 and table[100,100][11]==1210,'SAME_KICK')
    need(table[25,24][9]==379 and table[25,25][9]==385,'FIRST_BOUNDARY')
    need(table[30,19][9]==374 and table[30,20][9]==380,'LAST_BOUNDARY')
    need(table[30,30][4]==1 and table[30,31][4]==0 and
         table[30,30][9:]==table[30,31][9:],'TIE_CONTROL')
    need(table[100,100][10]==0 and table[99,100][10]==5,'END_CONTROL')
    need([c for c in range(31) if table[c,19][9]>=380]==[],'EARLY_DEADLINE')
    need([c for c in range(31) if table[c,20][9]>=380]==[30],'FIRST_FEASIBLE')
    need([k for k in range(101) if table[30,k][9]>=380]==list(range(20,101)),'ROBUST_HOUR')
    need({table[30,k][11] for k in range(20,101)}==set(range(730,791,6)),'ROBUST_RANGE')
    for (c,k),v in table.items():
        need(v[9]+v[10]==v[11]==v[13] and v[11]+v[12]==6050 and v[14]==0,'CONSERVATION')
        need((c<=30 and v[9]>=380)==(25<=c<=30 and c+k>=50),'WINDOW')


def reference(job,dom,raw):
    need(os.getenv('GITHUB_ACTIONS')=='true','REMOTE_ONLY')
    rows = inputs(job,dom)
    need(len(raw['raw'])==len(rows),'ROW_COUNT')
    setup = check_setup(raw)
    outs,fields = [],[]
    for i,(w,row) in enumerate(zip(rows,raw['raw'],strict=True)):
        got = check_reference(setup,w,row)
        need(len(got)==len(dom['observations']) and got==predict(w),'MODEL_MISMATCH '+str(w))
        outs.append(got)
        fields += [[i,key,k,value] for k,(key,value) in enumerate(zip(dom['observations'],got,strict=True))]
    cov = observed(rows,outs)
    boundaries(rows,outs)
    used = sorted((i,k,key) for i,key,k,_ in fields)
    need(len(set(used))==len(rows)*len(dom['observations']),'FIELD_MISSING')
    for item in job['claims']:
        need(item['input'] in rows and outs[rows.index(item['input'])]==item['expect'],'ASSERTION')
    hits = []
    need(list(TRIGGERS)==MUTANTS.split(),'MUTANT_SET')
    for mutant,(w,k,before,after) in TRIGGERS.items():
        i = rows.index(w)
        other = predict(w,mutant)
        need(w in dom['witness'] and len(other)==len(outs[i]) and before!=after and
             outs[i][k]==before and other[k]==after,'SURVIVING_MUTATION '+mutant)
        hits.append([mutant,i,k,h(w),outs[i][k],other[k]])
    must = [[rows.index(w),w,outs[rows.index(w)]] for w in dom['witness']]
    links = [[i,w,outs[i]] for i,w in enumerate(rows)]
    behavior = [[i,[(x['t'],x['who'],x['to'],x['data'][:10],x['ok'],len(x['logs'])) for x in r['log']]]
                for i,r in enumerate(raw['raw'])]
    reports = dict(schema='run/2',input_sequence_digest=h(rows),reference_raw_digest=h(raw),model_raw_digest=h(outs),
                   actual_universe_digest=h(used),actual_compared_digest=h(fields),actual_exclusions_digest=h([]),
                   actual_behavior_digest=h(behavior),coverage_mutants_digest=h([cov,hits]),lean_constants_map_digest=h(links),
                   shards_digest=h([[i,min(i+16,len(rows))] for i in range(0,len(rows),16)]),
                   witness_bindings_digest=h(must),execution_report_digest=h([raw['compiler'],raw['programs'],
                   raw['deployed'],raw['files'],raw['source']]))
    return dict(rows=rows,expected=outs,mandatory=must,mutations=hits,coverage=cov,reports=reports)


def run(job,dom):
    need(os.getenv('GITHUB_ACTIONS')=='true','REMOTE_ONLY')
    rows = inputs(job,dom)
    save(OUT/'inputs.json',rows)
    env = {k:os.environ[k] for k in ('PATH','LANG','GITHUB_ACTIONS','RUNNER_TEMP')}
    proc = subprocess.run(['node','runner.cjs','VE',str(OUT/'inputs.json'),str(OUT/'reference.json')],
                          capture_output=True,cwd=ROOT,timeout=900,env=env)
    need(proc.returncode==0,'REFERENCE_ENGINE '+proc.stderr.decode(errors='replace')[:1600])
    report = reference(job,dom,load(OUT/'reference.json'))
    save(OUT/'evidence.json',report)
    print('DIFF_OK',job['id'],len(rows),'reference executions,',len(report['mutations']),'mutants detected')


def verify(raw,v,dom,sources):
    need([sources[a] for a in dom['anchors']]==check_files(raw),'SOURCE_BINDING')
    names = bind(raw,T)
    need(dom['entry']=='LiquidityGaugeV3' and dom['entry'] in names,'ENTRY')
    need(v['coverage']==observed(v['rows'],v['expected']),'COVERAGE')
    boundaries(v['rows'],v['expected'])
    for hit,(mutant,(w,k,before,after)) in zip(v['mutations'],TRIGGERS.items(),strict=True):
        need(hit==[mutant,v['rows'].index(w),k,h(w),before,after],'MUTANT_BINDING')


def build_lock(pins):
    return h([[name,pins['control/refs/VE/'+name]] for name in LOCK_FILES])
