from common import *
from refs.OIF import projection as oif
from refs.OPO import projection as opo
import vpr_diff as vpr
from refs.LFO import projection as lfo
import drb_diff as drb
from refs.UMB import projection as umb
from refs.DRC import projection as drc
from refs.OSR import projection as osr
from refs.DFX import projection as dfx
from refs.BGT import projection as bgt
from kernel import project
from composition import validate as validate_route
from diff import MUTANTS, reference
import ecp_diff as ecp
import rp_projection as rp
from refs import ROLL as roll
from refs.LRC import diff_lrc as lrc
import yearn_diff as yrd
import ct_projection as ct
import vest_diff
from refs.OCX import projection as ocx
import cjx_diff as cjx
import sr_projection as sr
from refs import VE as ve
from refs.DVS import diff_dvs as dvs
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
    require(validate_route(i,load(C/'obligations.json')[i],route,a,k,m['phase']),'COMPOSITION')
    require(h(dom['observations'])==spec['observation_digest'] and spec['quantifier_digest']==h(dom['quantifiers']) and h([dom['roles'],dom['controls']])==spec['visibility_digest'],'VISIBILITY')
    require(len(spec['assumptions'])==len(dom['external'])+len(dom['scope_conditions']) and spec['transfer']=='UNRELATED' and not spec['deployment_attestation'],'PREMISE_DRIFT')
    require(h([src[n] for n in dom['anchors']])==spec['sources_digest']==a['source'],'SOURCE_MISMATCH')
    if family=='SR':
        from refs.sr_sources import verify_sources
        sr_units=verify_sources(src,dom['anchors'],raw)
        sr.sr_audit(dom,raw,v,require)
        require(i=='SR-SAFE' and spec['target']=='RewardRenewal.safe' and 'REVERT' in spec['critical_branches'],'SR_SCOPE')
    if family=='RP':
        rp.audit_sources(dom,src,raw)
        require(rp.coverage(v['rows'],v['expected'],dom,raw)==v['coverage'],'RP_EVIDENCE')
    for n in dom['anchors']:
        if family=='RP':continue
        if family=='CJX':
            require(raw['files'][src[n]['url'].rsplit('/',1)[-1]]==src[n]['raw_sha256'],'CJX_SOURCE')
        elif family=='SR':
            require(raw['files'][sr_units[n]]==src[n]['raw_sha256'],'SR_SOURCE')
        elif family=='DVS':dvs.check_source(n,src[n],raw)
        elif family=='VE':
            require(raw['files'][src[n]['locator']]==src[n]['raw_sha256'],'VE_SOURCE')
        elif family=='ROLL':
            path='ROLL/upstream/'+src[n]['locator']
            require(h((C/'refs'/path).read_bytes())==raw['files'][path]==src[n]['raw_sha256'],'ROLL_SOURCE_BODY')
        elif family=='ECP':ecp.check_source(src[n],raw)
        elif family=='LRC':lrc.check_source(src[n],raw)
        elif family=='LFO':lfo.check_source(src[n],raw)
        elif family=='BA':
            lock=load(C/'refs/BA.lock.json');item=next(q for q in lock['sources'] if q['id']==n)
            require(item['raw_sha256']==src[n]['raw_sha256'] and item['url']==src[n]['url'] and item['excerpts'],'RULE_SOURCE')
            require(h((C/'refs/BA.sol').read_bytes())==lock['fixture_sha256']==raw['source'] and h((C/'refs/BA.lock.json').read_bytes())==raw['files']['BA.lock.json'],'RULE_PIN')
        elif family=='OIF':oif.check_source(src[n],raw)
        elif family=='UMB':umb.check_source(src[n],raw)
        elif family=='DRC':drc.check_source(src[n],raw)
        elif family=='OSR':osr.check_source(src[n],raw)
        elif family=='DFX':dfx.check_source(src[n],raw)
        elif family=='BGT':bgt.check_source(src[n],raw)
        elif family=='DRB':drb.check_source(src[n],raw)
        elif family=='OPO':opo.check_source(src[n],raw)
        elif family in ('VEST','VPR'):
            require(h((C/'refs/VEST/upstream'/src[n]['locator']).read_bytes())==src[n]['raw_sha256'],'VEST_PIN')
        elif family=='CT':ct.source_pin(raw,src[n])
        elif family=='YRD':
            require(n=='YRD01' and h((C/'refs/YRD01.vy').read_bytes())==src[n]['raw_sha256']==raw['files']['YRD01.vy'],'YRD_VYPER_PIN')
        elif family=='LP' and n=='LP03':
            require(h((C/'refs/LP/lp/SqrtPriceMath.sol').read_bytes())==src[n]['raw_sha256'],'LP_SECONDARY')
        else:require(h((C/'refs'/(n+'.sol')).read_bytes())==src[n]['raw_sha256'],'SOURCE_BODY')
    if family in ('DRB','OIF','OPO','BGT','DFX','OSR','DRC','UMB'):
        catalog={'BGT':('BGT-FLEX','Bgt.frontier','Bgt.failure','BGT-MAP'),
                 'DFX':('DFX-TRACK','Dfx.frontier','Dfx.failure','DRBFX'),
                 'OSR':('OSR-COST','Osr.frontier','Osr.failure','OSR'),
                 'DRC':('DRC-CLOSE','Drc.frontier','Drc.failure','S08B'),
                 'UMB':('UMB-TRIGGER','Umb.frontier','Umb.failure','UM-BUFFER'),
                 'OPO':('OPO-EDGE','Opo.law','Opo.failure','OPO-RETRY'),
                 'OIF':('OIF-PATH','IsoPath.frontier','IsoPath.failure','OIF'),
                 'DRB':('DRB-HEDGE','Drb.frontier','Drb.failure','DRB4')}
        require((i,spec['target'],spec['negation'],a['formalizes'])==catalog[family] and
                a['engine']=='vectors' and a['goal']=='PROVE' and a['root']=='ROOT-'+a['formalizes'] and
                spec['primary_anchor']['kind']=='RULE' and dom['entry'] in raw['programs'],'PUBLIC_RULE_SCOPE')
        if family=='BGT':bgt.audit(j,a,dom,raw,v,k,spec)
        if family=='OSR':require(a['lead_digest']=='fb16ca8ad1be36634cd584a5f893c2c7d02334ad77b0e48c430af053d561fc43','OSR_LEAD')
        if family=='OIF':oif.audit(j,a,dom,raw,v,k,spec)
        require(v==reference(j,dom,raw),'PUBLIC_RULE_REPLAY')
    elif family=='VE':ve.verify(raw,v,dom,src)
    elif family=='ECP':
        ecp_targets={'ECP-PEN':('Electra.same','Electra.failure'),'ECP-RESERVE':('Electra.reserveLaw','Electra.reserveFailure')}
        require(a['engine']=='vectors' and dom['entry'] in raw['programs'] and ecp_targets.get(i)==(spec['target'],spec['negation']),'ECP_TARGET')
        if i=='ECP-RESERVE':
            prior=load(C/'bindings/ECP-PEN.json')
            require(a['parent']=='ECP-PEN' and a['relation']=='REVISION' and a['requires']=='REFUTED' and a['certificate']=='Task.prove','ECP_PARENT')
            require(all(dom[n]==prior[n] for n in ('name','entry','versions','anchors','observations','witness')),'ECP_INHERITANCE')
            require({'Task.regression','Task.joint','Task.negation'}<=set(k['targets']),'ECP_RESERVE_ADMISSION')
        require(v==reference(j,dom,raw),'ECP_REPROJECTION')
    else:
        require(dom['entry'] in raw['programs'] and ({'RT':'0.6.6','WQ':'0.8.9','CT':'0.8.10','VEST':'0.6.12','VPR':'0.6.12','ROLL':roll.COMPILER,'CJX':'0.8.10+commit.fc410830','SR':'0.5.16'}.get(family,'0.7.6')) in raw['compiler'],'EXECUTABLE_REFERENCE')
    if family=='YRD':
        if i=='YRD-CAP':
            parent=metadata('YRD-GRID')
            old=load(C/'bindings/YRD-GRID.json')
            require(a['parent']==parent['id']=='YRD-GRID' and a['root']==parent['root']=='ROOT-YRD' and a['relation']=='REVISION' and a['requires']=='REFUTED' and m['parent'],'YRD_CAP_PARENT')
            require(spec['previous']=='YRD-GRID@1' and spec['target']=='Yearn.capitalLaw' and spec['negation']=='Yearn.capitalFailure' and spec['kind']=='FORALL' and a['goal']=='PROVE','YRD_CAP_DIRECTION')
            require(a['source']==parent['source'] and all(dom[key]==old[key] for key in ('name','anchors','versions','entry','units','external','roles','endpoint','observations','witness')),'YRD_CAP_DOMAIN')
            require(any(r['claim']=='YRD-GRID' and r['trace_hash']==h(v['mandatory']) for r in m['regressions']),'YRD_CAP_REPLAY')
            require({'Task.admit','Task.negation','Task.regression','Task.receipts'}<=set(k['targets']),'YRD_CAP_ADMIT')
            require(m['phase']=='ADMIT' or (m['phase']=='PROVE' and {'Task.prove','Task.robustInverse','Task.choiceInverse','Task.cashGap','Task.shareGap','Task.shortfall','Task.thresholdCase'}<=set(k['targets'])),'YRD_CAP_TARGETS')
            points={tuple(w):z for w,z in zip(v['rows'],v['expected'],strict=True)}
            checks=[(380,380000000),(381,381000000),(382,382000000),(1977,1899300000),(1978,1900200000),(1998,1918200000),(1999,1919100000),(2000,1920000000)]
            require(all(points.get((q,1),[])[:3]==[0,q*1000000,due] for q,due in checks),'YRD_CAP_RECEIPTS')
        else:
            require(i=='YRD-GRID' and a['formalizes']=='YRD' and a['root']=='ROOT-YRD' and a['lead_digest']=='13f479ec505ef8b2d62ec2f69a49da36672e3343eca7bd90164e3bc8058a5ec3','YRD_LEAD')
            require(spec['target']=='Yearn.downward' and spec['negation']=='Yearn.failure' and spec['kind']=='FORALL','YRD_DIRECTION')
        yrd.check_setup(raw)
        require(yrd.check_evidence(v['rows'],v['expected'],v['mandatory'])==v['coverage'],'YRD_COVERAGE')
    if family=='LFO':
        require(i=='LFO-EXIT' and spec['target']=='Lfo.frontier' and spec['negation']=='Lfo.failure' and dom['entry']=='UniswapV3Pool','LFO_SCOPE')
        require(v==reference(j,dom,raw),'LFO_REPLAY')
    if family=='CT':ct.audit_binding(dom,raw,v)
    if family=='CJX':
        require(spec['economic_endpoint']['usability']=='DISPOSABLE' and 'REVERT' in spec['critical_branches'],'CJX_ENDPOINT')
        require(v==reference(j,dom,raw),'CJX_REPLAY')
    if family=='DVS':dvs.audit(j,dom,raw,v,k,spec)
    if family=='ROLL' and i=='ROLL-HOLD':
        previous=metadata('ROLL-END')
        old=load(C/'bindings/ROLL-END.json')
        require(a['parent']==previous['id'] and a['requires']=='REFUTED' and a['relation']=='REVISION' and
                a['goal']=='PROVE' and a['certificate']=='Task.prove' and a['root']==previous['root']=='ROOT-ROLL' and
                a['source']==previous['source'] and previous['formalizes']=='ROLL' and
                previous['lead_digest']==h(load(C/'refs/ROLL/proposal.json')),'ROLL_HOLD_PARENT')
        require(spec['kind']=='FORALL' and spec['entry']=='Rollover.holdAdmissible' and
                spec['target']=='Rollover.holdLaw' and spec['negation']=='Rollover.holdFailure' and
                spec['step']=='Rollover.step' and 'Task.negation' in k['targets'],'ROLL_HOLD_TARGET')
        if m['phase']!='ADMIT':
            require({'Task.prove','Task.cash','Task.breakEven','Task.tenfoldFloor','Task.costCeilings','Task.tenfold'}<=set(k['targets']),'ROLL_HOLD_CASH')
        require(all(dom[n]==old[n] for n in ('anchors','entry','versions','observations','witness','roles','name')) and
                v['rows'][:19]==old['witness'] and roll.coverage(v['rows'],v['expected'])==v['coverage'],'ROLL_HOLD_BINDING')
        actors=roll.check_setup(raw)
        for row,out,rr in zip(v['rows'],v['expected'],raw['raw'],strict=True):
            require(roll.check_reference(actors,row,rr)==out,'ROLL_HOLD_REPLAY')
        for _,idx,col,digest,before,after in v['mutations']:
            require(0<=idx<19 and digest==h(v['rows'][idx]) and v['expected'][idx][col]==before!=after,'ROLL_HOLD_TRIGGER')
    elif family=='ROLL':roll.audit(j,a,dom,spec,raw,v)
    if family=='LRC':
        require(load(C/'refs/LRC/sources.json')==[src[n] for n in dom['anchors']],'LRC_PINS')
        lrc.check_envelope(raw)
        require(v['rows']==[r['row'] for r in raw['raw']] and
                v['expected']==[r['result'] for r in raw['raw']],'LRC_RECEIPT_LINK')
        require(lrc.coverage(j['seed'],v['rows'],v['expected'])==v['coverage'],'LRC_STRATA')
        if i=='LRC-ORDER' and m['phase']!='ADMIT':
            require({'Task.refute','Task.unique','Task.price','Task.necessary','Task.guarantee'}
                    <=set(k['targets']),'LRC_OBLIGATIONS')
    if i=='OCX-WINDOW':
        from refs.OCX.window import verify_window
        verify_window(a,dom,raw,v,k,m)
    elif family=='OCX':ocx.verify_release(a,dom,raw,v)
    if family in ('LFO','VPR','OIF','DRB','OPO','BGT','DFX','OSR','DRC','UMB'):
        declared=load(C/'obligations.json')[i]
        required=set(declared['admit'])|({'Task.compose'} if a.get('decomposition') else set())
        if m['phase']!='ADMIT':required.update(declared['final'])
        require(required<=set(k['targets']),'PORTFOLIO_TARGETS')
    if family=='VPR':
        require(i=='VPR-FREE' and spec['target']=='VPR.frontier' and
                spec['negation']=='VPR.failure' and a['goal']=='PROVE','VPR_GOAL')
        require(v==reference(j,dom,raw),'VPR_FULL_REPLAY')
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
    if i in ('LQ-EDGE','PF-BOUND','RT-FEES','ST-CASH','WQ-FLOOR'):
        require('Task.negation' in k['targets'] and len(m['regressions'])>0,'PREMISE_OR_REGRESSION_LOST')
    if i=='CT-SIZE':
        edges=load(C/'refs/ct-size.json')
        rootdom=load(C/'bindings/CT-LIQ.json')
        require(a['family']=='CT' and a['root']=='ROOT-CT-CASH' and a['parent']==edges['parent']=='CT-LIQ' and a['requires']=='REFUTED' and edges['claim']==i,'CT_SIZE_PARENT')
        require({'Task.admit','Task.negation'}<=set(k['targets']) and any(t['claim']=='CT-LIQ' for t in m['regressions']),'CT_SIZE_REPLAY')
        require(m['phase']=='ADMIT' or {'Task.parent','Task.prove','Task.premium','Task.sharp','Task.buffer','Task.cutoffs'}<=set(k['targets']),'CT_SIZE_GOALS')
        require(all(dom[z]==rootdom[z] for z in ('name','witness','anchors','observations','versions','units','entry','roles','scope_conditions')) and dom['external'][:len(rootdom['external'])]==rootdom['external'],'CT_SIZE_SCOPE')
        book={tuple(w):o for w,o in zip(v['rows'],v['expected'],strict=True)}
        require(len({tuple(x[:2]) for x in edges['cases']})==len(edges['cases'])==18,'CT_SIZE_CASE_COUNT')
        for d,r,*want in edges['cases']:
            z=book[(d,r)]
            require([z[0],*z[5:]]==want,'CT_SIZE_EDGE')
        for (d,r),z in book.items():
            if z[7]:
                require(z[8]<=190000-r+5055,'CT_SIZE_PREMIUM')
                if r>0 and (d,r-1) in book and not book[(d,r-1)][7]:
                    require(z[0]<=z[8]+1,'CT_SIZE_REMAINDER')
    if i=='VEST-CASH':
        parent_dom=load(C/'bindings/VEST-CAP.json')
        require(family=='VEST' and a['parent']=='VEST-CAP' and a['root']=='ROOT-VEST' and
                a['requires']=='PROVED' and a['relation']=='CONDITIONAL' and
                spec['previous']=='VEST-CAP@1' and spec['target']=='Vesting.cashLaw' and
                spec['negation']=='Vesting.cashFailure','VEST_CASH_PARENT')
        require(all(dom[key]==parent_dom[key] for key in
                    ('name','versions','anchors','entry','roles','observations','witness')) and
                h(dom['witness'])=='f9720070e90ee91294709de66f058b888d18bf06a7404d04c0a702ca4ea41897',
                'VEST_CASH_BINDING')
        require({'Task.admit','Task.negation','Task.clocks','Task.thresholds'}<=set(k['targets']) and
                (m['phase']=='ADMIT' or {'Task.parent','Task.gate','Task.switch','Task.prove'}<=set(k['targets'])),
                'VEST_CASH_THEOREMS')
        samples={(t,z):(o[0],o[1],o[7],o[9],o[10]) for _,(t,z),o in v['mandatory']}
        require(samples[25,25]==(0,2500,250,5625,8125) and samples[50,50]==(0,5000,500,2500,7500)
                and samples[25,50]==(0,2500,500,3750,6250),'VEST_CASH_RECEIPTS')
    if i=='BA-GUARD':
        old=load(C/'bindings/BA-FAIR.json')
        require(a['parent']=='BA-FAIR' and a['root']=='ROOT-BA' and a['relation']=='REVISION' and a['requires']=='REFUTED' and a['goal']=='PROVE','BA_GUARD_PARENT')
        require(spec['previous']=='BA-FAIR@1' and spec['step']=='BatchFair.step' and spec['target']=='BatchFair.guardLaw' and spec['negation']=='BatchFair.guardFailure','BA_GUARD_DIRECTION')
        require(all(dom[key]==old[key] for key in ('anchors','versions','entry','units','endpoint','observations','witness')) and len(v['rows'])==300,'BA_GUARD_DOMAIN')
        require({'Task.negation','Task.regression','Task.joint'}<=set(k['targets']) and any(r['claim']=='BA-FAIR' for r in m['regressions']),'BA_GUARD_REPLAY')
        require(m['phase']=='ADMIT' or {'Task.stepLink','Task.gridBudget','Task.economics','Task.activeDirect','Task.frontier','Task.minimax','Task.balanceCase','Task.prove'}<=set(k['targets']),'BA_GUARD_TARGETS')
    if i=='LP-FRONT':
        parent_dom=load(C/'bindings/LP-JOINT.json')
        require(family=='LP' and a['parent']=='LP-JOINT' and a['requires']=='REFUTED' and
                a['root']=='ROOT-LP' and a['relation']=='REVISION' and spec['previous']=='LP-JOINT@1' and
                spec['target']=='LPJoint.front' and spec['negation']=='LPJoint.frontFailure','LP_FRONT_PARENT')
        require(all(dom[key]==parent_dom[key] for key in
                    ('name','versions','anchors','entry','roles','observations','witness')) and
                dom['external'][:4]==parent_dom['external'] and
                h(dom['witness'])=='39ce98581a82803a4c9bb831fd3f12df5102274167419e597ba2be71ecb2e703',
                'LP_FRONT_BINDING')
        require({'Task.admit','Task.negation','Task.pairs','Task.edge'}<=set(k['targets']) and
                (m['phase']=='ADMIT' or {'Task.parent','Task.winners','Task.budget','Task.price',
                 'Task.decision','Task.depth','Task.prove'}<=set(k['targets'])),'LP_FRONT_THEOREMS')
        require([z[2] for z in v['mandatory'][:2]]==
                [[1,10,54,3156,15777,28401],[1,8,54,3945,12622,28402]],'LP_FRONT_PAIRS')
    if i=='RT-DEFER':
        require(a['parent']=='RT-FEES' and a['requires']=='PROVED' and a['relation']=='CONDITIONAL'
                and any(r['claim']=='RT' for r in m['regressions']),'RT_DEFER_LINEAGE')
        require({'Task.admit','Task.parent','Task.recover','Task.joint','Task.negation'}<=set(k['targets'])
                and (m['phase']=='ADMIT' or {'Task.hull','Task.rates','Task.optimal','Task.prove',
                    'Task.breakEven','Task.funded','Task.triple'}<=set(k['targets'])),'RT_DEFER_TARGETS')
        pts={tuple(w):s for w,s in zip(v['rows'],v['expected'],strict=True)}
        require([pts[q,x] for q,x in [(0,0),(200,200),(235,235),(350,0),(351,200)]]==
                [[0,0,0,0,1],[240,0,45,195,1],[274,0,45,229,1],[0,350,10,340,1],[240,151,55,336,1]]
                and [pts[q,q][3] for q in (199,201,234,236)]==[193,195,228,229]
                and pts[351,0]==[0,351,10,341,0],'RT_DEFER_VERTEX')
    if i=='RP-SIZE':
        prior=load(C/'bindings'/'RP-BURN.json')
        require(a['parent']=='RP-BURN' and a['requires']=='REFUTED' and a['root']=='ROOT-RP-SWEEP' and any(r['claim']=='RP-BURN' for r in m['regressions']),'RP_SIZE_PARENT')
        require(all(dom[key]==prior[key] for key in ('name','entry','anchors','witness','observations')) and spec['target']=='RocketSweep.sizeLaw' and 'Task.negation' in k['targets'],'RP_SIZE_BINDING')
        require(m['phase']=='ADMIT' or {'Task.prove','Task.greedy','Task.information','Task.deadline','Task.minimumRealized','Task.comparable','Task.exactGrid'}<=set(k['targets']),'RP_SIZE_PROOF')
        require({(n,q) for n in range(4) for q in (1000,2800,4999,5000,5001)}<={tuple(z['input']) for z in j['claims']},'RP_SIZE_GRID')
    if i=='LRC-FLOOR':
        prior=load(C/'bindings/LRC-ORDER.json')
        require(family=='LRC' and a['parent']=='LRC-ORDER' and a['root']=='ROOT-LRC' and
                a['requires']=='REFUTED' and a['relation']=='REVISION' and a['goal']=='PROVE' and
                spec['target']=='RecoveryOrder.exitFloor' and 'Task.negation' in k['targets'],'LRC_CHILD')
        require(all(dom[z]==prior[z] for z in ('name','anchors','entry','observations','witness')) and
                spec['step']=='RecoveryOrder.step','LRC_ORDERED_REPLAY')
        if m['phase']!='ADMIT':
            require({'Task.frontier','Task.inverse','Task.attained','Task.closed','Task.bands',
                     'Task.rounding','Task.limitingOrder','Task.reversal','Task.examples','Task.prove'}
                    <=set(k['targets']),'LRC_EXIT_FLOOR')
    if m['phase'] in ('PROVE','REFUTE'):require(m['phase']==a['goal'],'DIRECTION')
    require(m['phase']=='ADMIT' or m['prior'],'NO_ADMIT')
    require(m['reservation']>0 and now_s()<m['expires'],'LEASE_EXPIRY')
    return j,m,i,a,spec,route,dom,v,k,pol,roles,raw

def now_s():return int(time.time())
def build():
    j,m,i,a,spec,route,dom,v,k,pol,roles,raw=verify()
    pins={x['path']:x['digest'] for x in m['paths']}
    source=spec['sources_digest'];witness=h(v['mandatory'])
    if j['family']=='ECP':ref=ecp.vector_reference(source,raw,dom,pins)
    elif j['family']=='OPO':ref=opo.vector_reference(source,raw,dom,pins)
    elif j['family']=='UMB':ref=umb.vector_reference(source,raw,dom,pins)
    elif j['family']=='DRC':ref=drc.vector_reference(source,raw,dom,pins)
    elif j['family']=='OSR':ref=osr.vector_reference(source,raw,dom,pins)
    elif j['family']=='DFX':ref=dfx.vector_reference(source,raw,dom,pins)
    elif j['family']=='BGT':ref=bgt.vector_reference(source,raw,dom,pins)
    elif j['family']=='DRB':ref=drb.vector_reference(source,raw,dom,pins)
    elif j['family']=='OIF':
        family_files=[(p,v) for p,v in sorted(pins.items()) if p.startswith('control/refs/OIF/')]
        ref=dict(mode='VECTORS',source_digest=source,artifact_digest=h(raw['programs']),
                 fixture_digest=h([raw['files']['OIF/known.json'],raw['source']]),evm_fork=None,
                 reference_entry=dom['entry'],build_lock=h(family_files),
                 vector_provenance=h([source,raw['files'],raw['source'],raw['compiler'],pins['control/diff.py']]))
    else:ref={'mode':'BYTECODE','source_digest':source,'artifact_digest':h(raw['programs']),'build_lock':pins['control/refs/package-lock.json'],'fixture_digest':h(raw['setup']),'evm_fork':raw['fork'],'reference_entry':dom['entry'],'vector_provenance':None}
    if j['family']=='VE':ref['build_lock']=ve.build_lock(pins)
    if j['family']=='CJX':
        ref['build_lock']=h([ref['build_lock'],pins['control/refs/cjx/solc-lock.json'],raw['files']['solc-linux-amd64']])
    strata=[dict(id=name,min_in_scope=32,obligations=[name,'JOINT'] if name!='REVERT' or j['family'] in ['ST','LQ','YRD','CT','VEST','RP','ROLL','CJX','VE','SR','DVS'] else ['CONTROL','JOINT']) for name in pol['mandatory']]
    mutations=[dict(id=z[0],field=dom['observations'][z[2]],trigger_vector=z[3],expected=sr.SR_TYPES[z[0]] if j['family']=='SR' else 'STATE') for z in v['mutations']]
    harness=[(path,val) for path,val in sorted(pins.items()) if path.startswith('control/refs/') or path in {'control/diff.py','control/diff_extra.py','control/LP_diff.py','control/wq_decode.py','control/ct_projection.py','control/vest_diff.py','control/rp_projection.py','control/ecp_diff.py','control/cjx_diff.py','control/sr_projection.py','control/vpr_diff.py','control/drb_diff.py'}]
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
    if j['family']=='ECP':ecp.manifest(d)
    if j['family']=='OPO':opo.manifest(d)
    if j['family']=='UMB':umb.manifest(d)
    if j['family']=='DRC':drc.manifest(d)
    if j['family']=='OSR':osr.manifest(d)
    if j['family']=='DFX':dfx.manifest(d)
    if j['family']=='BGT':bgt.manifest(d)
    if j['family']=='DRB':drb.manifest(d)
    if j['family']=='OIF':
        for item,tag in zip(strata,('INVALID','BILL_BREACH','GAP_BREACH','FULL_COVER'),strict=True):
            item['obligations'].append(tag)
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
        spec=a['spec_digest'],route_digest=h(route),premises=h(spec['assumptions']),charge=m['reservation'],diff=short,kernel=k,evidence=h(report),roles=rc,proposal=j['proposal'],
        replays=[dict(id=row['id'],outcome='STILL_BAD' if row['claim']==i else 'SOURCE_REPLAYED',evidence=witness) for row in m['regressions']])
    save(OUT/'bundle.json',bundle);print('ATTESTATIONS_READY',len(rc),'checked roles')
def submit():
    j=load(OUT/'job.json');m=j['meta'];b=load(OUT/'bundle.json')
    r=registry('seal',{'ticket':m['ticket'],'promotion_ticket':m['promotion'],'bundle':b})
    require(r['state']=='PENDING' and r['ticket']==m['ticket'],'SIGNAL')
    print('PENDING · awaiting independent GitHub completion check')
