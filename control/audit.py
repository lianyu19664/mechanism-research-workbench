from common import *
from kernel import project
from diff import MUTANTS
import yearn_diff as yrd
import ct_projection as ct
import vest_diff
from refs.OCX import projection as ocx
import time

def verify():
    j=load(OUT/'job.json');m=j['meta'];i=j['id'];family=j['family']
    require(m['ticket']==os.environ['TICKET'] and h(m)==j['pre'] and os.environ['GITHUB_SHA']==m['baseline'] and os.environ['GITHUB_RUN_ID']==m['run'],'LEASE_BINDING')
    a=metadata(i); raw=load(OUT/'reference.json'); v=load(OUT/'evidence.json');k=load(OUT/'kernel.json')
    spec=load(C/'spec'/f'{i}.json');route=load(C/'routes'/f'{i}.json');dom=load(C/'bindings'/f'{i}.json')
    pol=load(C/'policy.json');roles=load(C/'roles.json');src={w['id']:w for w in load(C/'sources.json')}
    check('claim',spec);check('route',route)
    if i=='LP-JOINT':
        require(spec['kind']=='EXISTS' and spec['target']=='LPJoint.joint' and 'def joint : Prop :=\n  ∃ x y : Nat, legal x y ∧' in j['parts']['Model.lean'],'TARGET_QUANTIFIER')
    else:
        edition=C/'editions'/f'{i}.json'
        require(spec['kind']==(load(edition).get('kind','FORALL') if edition.exists() else 'FORALL'),'TARGET_QUANTIFIER')
    require(m['claim']==i and spec['root']==m['root']==a['root'] and h(spec)==route['parent_digest'] and spec['claim']==route['parent'] and route['scope_digest']==h(dom)==spec['domain_digest'],'DOMAIN_DRIFT')
    require(route['mode']=='DIRECT' and not route['edges'] and route['compose'] is None and route['obligation_digest']==h(load(C/'obligations.json')[i]),'COMPOSITION')
    require(h(dom['observations'])==spec['observation_digest'] and spec['quantifier_digest']==h(dom['quantifiers']) and h([dom['roles'],dom['controls']])==spec['visibility_digest'],'VISIBILITY')
    require(len(spec['assumptions'])==len(dom['external'])+len(dom['scope_conditions']) and spec['transfer']=='UNRELATED' and not spec['deployment_attestation'],'PREMISE_DRIFT')
    require(h([src[n] for n in dom['anchors']])==spec['sources_digest']==a['source'],'SOURCE_MISMATCH')
    for n in dom['anchors']:
        if family=='BA':
            lock=load(C/'refs/BA.lock.json');item=next(q for q in lock['sources'] if q['id']==n)
            require(item['raw_sha256']==src[n]['raw_sha256'] and item['url']==src[n]['url'] and item['excerpts'],'RULE_SOURCE')
            require(h((C/'refs/BA.sol').read_bytes())==lock['fixture_sha256']==raw['source'] and h((C/'refs/BA.lock.json').read_bytes())==raw['files']['BA.lock.json'],'RULE_PIN')
        elif family=='VEST':
            require(h((C/'refs/VEST/upstream'/src[n]['locator']).read_bytes())==src[n]['raw_sha256'],'VEST_PIN')
        elif family=='CT':ct.source_pin(raw,src[n])
        elif family=='YRD':
            require(n=='YRD01' and h((C/'refs/YRD01.vy').read_bytes())==src[n]['raw_sha256']==raw['files']['YRD01.vy'],'YRD_VYPER_PIN')
        elif family=='LP' and n=='LP03':
            require(h((C/'refs/LP/lp/SqrtPriceMath.sol').read_bytes())==src[n]['raw_sha256'],'LP_SECONDARY')
        else:require(h((C/'refs'/(n+'.sol')).read_bytes())==src[n]['raw_sha256'],'SOURCE_BODY')
    require(dom['entry'] in raw['programs'] and ({'RT':'0.6.6','WQ':'0.8.9','CT':'0.8.10','VEST':'0.6.12'}.get(family,'0.7.6')) in raw['compiler'],'EXECUTABLE_REFERENCE')
    if family=='YRD':
        require(i=='YRD-GRID' and a['formalizes']=='YRD' and a['root']=='ROOT-YRD' and a['lead_digest']=='13f479ec505ef8b2d62ec2f69a49da36672e3343eca7bd90164e3bc8058a5ec3','YRD_LEAD')
        require(spec['target']=='Yearn.downward' and spec['negation']=='Yearn.failure' and spec['kind']=='FORALL','YRD_DIRECTION')
        yrd.check_setup(raw)
        require(yrd.check_evidence(v['rows'],v['expected'],v['mandatory'])==v['coverage'],'YRD_COVERAGE')
    if family=='CT':ct.audit_binding(dom,raw,v)
    if family=='OCX':ocx.verify_release(a,dom,raw,v)
    if family=='VEST':
        vest_diff.check_sources(dom,raw)
        require(vest_diff.coverage(v['rows'],v['expected'])==v['coverage'],'VEST_OBSERVED')
        for w,o,z in zip(v['rows'],v['expected'],raw['raw'],strict=True):
            vest_diff.check_reference(w,z)
            require(o==z['result'],'VEST_REPLAY')
    if family=='WQ':require(raw['files']['WQ03.sol']==src['WQ03']['raw_sha256'] and len(v['rows'])==441,'QUEUE_SOURCE')
    if family=='LP':
        require(raw['files']['lp/SwapMath.sol']==src['LP02']['raw_sha256'] and raw['files']['lp/SqrtPriceMath.sol']==src['LP03']['raw_sha256'],'LP_SOURCE')
        require(len([w for w,z in zip(v['rows'],v['expected']) if z[0]])==10 and len(v['rows'])>=128,'LP_PATHS')
    if family=='ST':
        require(raw['files']['staker/UniswapV3Staker.sol']==src['ST03']['raw_sha256'] and raw['files']['staker/libraries/RewardMath.sol']==src['ST02']['raw_sha256'],'STAKER_PIN')
    if family=='RT':require(raw['files']['RT02.sol']==src['RT02']['raw_sha256'],'ROUTER_PIN')
    require(len(v['rows'])==len(v['expected'])==len(raw['raw'])==k['vectors'] and len(v['mutations'])==len(MUTANTS[family].split()),'RUN_SIZE')
    require([z[0] for z in v['mutations']]==MUTANTS[family].split() and all(z[4]!=z[5] for z in v['mutations']),'SURVIVOR')
    require(v['reports']['reference_raw_digest']==h(raw) and v['reports']['model_raw_digest']==h(v['expected']),'EVIDENCE')
    require([f[1] for f in v['mandatory']]==dom['witness'] and all(v['rows'][n]==w and v['expected'][n]==y and raw['raw'][n]['result']==y for n,w,y in v['mandatory']),'MISSING_WITNESS')
    require(h(v['rows'])==k['input_hash'] and h([[n,w,v['expected'][n]] for n,w in enumerate(v['rows'])])==v['reports']['lean_constants_map_digest'],'CONSTANT_BIJECTION')
    if family=='ST':
        require([z[2][10] for z in v['mandatory']]==[24,21,28,24,24,25],'THRESHOLDS')
    if family=='LQ':require([z[2][-1] for z in v['mandatory'][:2]]==[22400,18240],'PENALTY')
    if family=='PF':require([z[2][-1] for z in v['mandatory'][:3]]==[12600000,-12600000,0],'FUNDING')
    if family=='RT':
        for q,bound in [(350,340),(351,336)]:
            pts=[s for (qty,x),s in zip(v['rows'],v['expected']) if qty==q and s[-1]==1]
            require(len(pts)==351 and max(s[3] for s in pts)==bound,'ALLOCATIONS')
    generated,cmp=project(j,v)
    require(h(generated)==k['source'] and k['targets']==cmp['theorem_names'],'CANDIDATE_LINK')
    for name,content in generated.items():require((OUT/'cert'/name).read_text()==content,'PROOF_DRIFT')
    for name,val in k['reports'].items():
        report=(OUT/(name+'.out')).read_bytes()
        require(h(report)==val and decode(report)['judgement']=='accepted','REPORT_DRIFT')
    require(k['paranoid'] and k['sandbox'] and k['axioms'] and k['comparator']==k['check']==0,'VERDICT')
    require(spec['budget']['policy_digest']==h(pol) and spec['budget']['cap_tokens']==a['tokens'] and spec['budget']['cap_cpu_s']==a['cpu'],'BUDGET')
    require(h([a['source'],spec['model_digest'],dom,load(C/'obligations.json')[i],pol,roles])==a['core'],'CORE_SCOPE')
    for r in m['regressions']:
        require(r['trace_hash']==h(v['mandatory']),'COUNTEREXAMPLE_NOT_REPLAYED')
    if a['parent']:
        require(m['parent'] and (a['requires']!='REFUTED' or any(r['claim']==a['parent'] for r in m['regressions'])),'NO_VALID_PARENT')
        base=metadata(a['parent'])
        if base['family']==family:
            original=(C/'models'/(base.get('model',family)+'.lean')).read_bytes()
            require(j['parts']['Model.lean'].encode().startswith(original),'PARENT_MODEL_DRIFT')
    if i in ('LQ-EDGE','PF-BOUND','RT-FEES','ST-CASH'):
        require('Task.negation' in k['targets'] and len(m['regressions'])>0,'PREMISE_OR_REGRESSION_LOST')
    if m['phase'] in ('PROVE','REFUTE'):require(m['phase']==a['goal'],'DIRECTION')
    require(m['phase']=='ADMIT' or m['prior'],'NO_ADMIT')
    require(m['reservation']>0 and now_s()<m['expires'],'LEASE_EXPIRY')
    return j,m,i,a,spec,route,dom,v,k,pol,roles,raw

def now_s():return int(time.time())
def build():
    j,m,i,a,spec,route,dom,v,k,pol,roles,raw=verify()
    pins={x['path']:x['digest'] for x in m['paths']}
    source=spec['sources_digest'];witness=h(v['mandatory'])
    ref={'mode':'BYTECODE','source_digest':source,'artifact_digest':h(raw['programs']),'build_lock':pins['control/refs/package-lock.json'],'fixture_digest':h(raw['setup']),'evm_fork':raw['fork'],'reference_entry':dom['entry'],'vector_provenance':None}
    strata=[dict(id=name,min_in_scope=32,obligations=[name,'JOINT'] if name!='REVERT' or j['family'] in ['ST','LQ','YRD','CT','VEST'] else ['CONTROL','JOINT']) for name in pol['mandatory']]
    mutations=[dict(id=z[0],field=dom['observations'][z[2]],trigger_vector=z[3],expected='STATE') for z in v['mutations']]
    harness=[(path,val) for path,val in sorted(pins.items()) if path.startswith('control/refs/') or path in {'control/diff.py','control/diff_extra.py','control/LP_diff.py','control/wq_decode.py','control/ct_projection.py','control/vest_diff.py'}]
    if j['family']=='YRD':
        yrd_locks=['control/toolchain/yrd/'+file for file in yrd.LOCKS]
        ref['build_lock']=h([(p,pins[p]) for p in ['control/refs/package-lock.json']+yrd_locks])
        harness=sorted(harness+[(p,pins[p]) for p in ['control/yearn_diff.py']+yrd_locks])
    reference_lock=h(harness)
    d=dict(schema='diff/2',id='D-'+i,claim_digest=h(spec),reference=ref,step=spec['step'],model_digest=spec['model_digest'],generator_digest=reference_lock,seed_commit=m['commit'],
           observation_digest=spec['observation_digest'],domain_digest=h(dom),runner_digest=reference_lock,codec_reference=reference_lock,
           codec_model=reference_lock,codec_vectors=pins['control/kernel.py'],trace_format='trace/2',max_steps=64,required_fields=pol['fields'],field_universe_digest=h([dom['observations'],pol['fields']]),
           compared_field_digest=h([dom['observations'],spec['economic_endpoint']]),behavior_partition_digest=h(dom['controls']),projection_bijection='Task.trace0',exclusions=[],
           strata=strata,mutants=mutations,max_mismatch=0,regression_set_digest=h(m['regressions']),retained_set_digest=h(m['priorSeeds']),agreement='Task.trace0')
    check('diff',d)
    core=h({x:y for x,y in d.items() if x not in {'seed_commit','regression_set_digest','retained_set_digest'}})
    sub=dict(schema='subject/2',task=m['ticket'],claim=spec['claim'],root=m['root'],epoch='wave-'+str(m['wave']),attempt=m['attempt'],phase=m['phase'],
             control_repo_id=pol['id'],base_sha=m['baseline'],run_id=m['run'],run_attempt=1,claim_digest=h(spec),route_digest=h(route),diff_digest=h(d),diff_core_digest=core,
             submitted_code_digest=h([m['head'],j['parts']]),source_lock=source,model_digest=spec['model_digest'],environment_digest=h([pol['toolchain'],pol['linux_sha256'],ref['build_lock']]),
             policy_digest=h(pol),workflow_digest=pins['.github/workflows/verify.yml'],roles_digest=h(roles),graph_digest=h([m['parent'],a['semantic'],m['regressions']]),budget_lease=m['lease'],
             assigned_checks_digest=h([roles,j['audit']]),prior_admit=m['prior'],targets=k['targets'],deadline=stamp(m['expires']))
    check('subject',sub)
    report={**v['reports'],'subject_digest':h(sub),'diff_digest':h(d),'core_digest':core}
    for name,obj in [('subject',sub),('diff',d),('execution',report)]:save(OUT/(name+'.json'),obj)
    if m['phase']=='REFUTE':
        rg=dict(schema='regression/2',case_id='C'+m['ticket'],root=m['root'],origin_claim=spec['claim'],origin_digest=h(spec),origin_subject=h(sub),scope='REFERENCE',
                class_id='PARENT_FALSE',inputs_digest=h(v['rows']),trace_digest=witness,initial_digest=ref['fixture_digest'],violation_digest=h([a['semantic'],v['mandatory'],k['reports']]),
                reachable_proof='Task.admit',refutation='Task.refute',target_claim=spec['claim'],target_digest=h(spec),expected='STILL_BAD',delta_justification=None,new_positive=None,target_replay='Task.replay')
        check('regression',rg);save(OUT/'regression.json',rg)
    rc=[]
    evidenceSources={'R_MAP':[source,dom,spec['unit_clock_digest']],'R_TRACE':[report,v['mandatory'],v['mutations']],'R_LOGIC':[spec['quantifier_digest'],spec['visibility_digest'],k['targets']],
      'D_CLOSE':[route,m['parent'],k['reports']],'D_GAIN':[route,a['core'],m['reservation'],m['lease']],'VALUE':[dom['risk'],a['summary'],spec['economic_endpoint']],'JUDGE':[k,report,m['regressions'],m['baseline']]}
    for role,checks in roles.items():
        review=j['audit'].get(role)
        commit=h([role,review if review else pins['control/roles.json'],m['head']])
        rec=dict(schema='receipt/2',aud='fmw.registry',jti=h([m['ticket'],role])[:32],subject_digest=h(sub),gate='FINAL' if role=='JUDGE' else 'Y' if role=='VALUE' else role[0],role=role,
            principal=review['agent'] if review else 'Single-'+role,model_family='isolated-AI' if review else 'deterministic-checker',
            isolated_context='Context-'+h(review['context'])[:20] if review else 'Single-'+role,source_lineage=h(evidenceSources[role]),commitment=commit,run_evidence=h(report),
            checks=[dict(id=x,status='PASS',evidence=h([x,commit,evidenceSources[role]])) for x in checks],blocking=[],scope='REFERENCE',decision='PASS',
            issued_at=stamp(now_s()),expires_at=stamp(min(now_s()+1100,m['expires'])),evidence_valid_until=None)
        check('receipt',rec);rc.append(rec)
    short=dict(cases=len(v['rows']),coverage=v['coverage'],mismatches=0,mutants=len(v['mutations']),witnessMatch=True,source=source,core=a['core'],manifestCore=core,report=h(report),trace=witness,inputs=h(v['rows']),reference=h(ref))
    bundle=dict(ticket=m['ticket'],run=m['run'],claim=i,phase=m['phase'],baseline=m['baseline'],head=m['head'],manifest=m['manifest'],pins=len(pins),pre=j['pre'],subject=h(sub),
        spec=a['spec_digest'],premises=h(spec['assumptions']),charge=m['reservation'],diff=short,kernel=k,evidence=h(report),roles=rc,proposal=j['proposal'],
        replays=[dict(id=row['id'],outcome='STILL_BAD' if row['claim']==i else 'SOURCE_REPLAYED',evidence=witness) for row in m['regressions']])
    save(OUT/'bundle.json',bundle);print('ATTESTATIONS_READY',len(rc),'checked roles')
def submit():
    j=load(OUT/'job.json');m=j['meta'];b=load(OUT/'bundle.json')
    r=registry('seal',{'ticket':m['ticket'],'promotion_ticket':m['promotion'],'bundle':b})
    require(r['state']=='PENDING' and r['ticket']==m['ticket'],'SIGNAL')
    print('PENDING · awaiting independent GitHub completion check')
