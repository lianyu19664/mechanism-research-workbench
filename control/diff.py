"""Executed exclusively by the pinned remote jobs. No live chain or market feed."""
import os,random,json,hashlib,subprocess,sys,math,resource
from pathlib import Path
from common import *
import LP_diff as lp, diff_extra, wq_decode
import yearn_diff as yrd
import ct_projection as ct
import vest_diff
from refs.OCX import projection as ocx
import ecp_diff as ecp
import rp_projection as rp
from refs import ROLL as roll
from refs.LRC import diff_lrc as lrc
import cjx_diff as cjx
import sr_projection as sr
from refs import VE as ve
from refs.DVS import diff_dvs as dvs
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
EXTENDED={'BGT':bgt,'DFX':dfx,'OSR':osr,'DRC':drc,'UMB':umb,'LFO':lfo,'OPO':opo,'OIF':oif,'DRB':drb,'VPR':vpr,'DVS':dvs,'CT':ct,'VEST':vest_diff,'OCX':ocx,'ECP':ecp,'RP':rp,'ROLL':roll,'LRC':lrc}
def generated(f,seed,domain):
    if f=='CJX':return cjx.generated(seed,domain)
    if f=='SR':return sr.sr_generated(seed,domain)
    if f in EXTENDED:return EXTENDED[f].generated(seed,domain)
    if f=='YRD':return yrd.generated(seed,domain)
    if f=='LP':return lp.generated(seed,domain)
    if f in diff_extra.MUTANTS:return diff_extra.generated(f,seed,domain)
    r=random.Random(int(seed,16))
    groups=[set() for _ in range(4)]
    for g in range(4):
        choices=0
        while len(groups[g])<32:
            choices+=1
            require(choices<15000,'GENERATION_BUDGET')
            if f=='ST':
                i=r.randint(1,2);x=r.randint(2880,4320);y=r.randint(x,4320)
                if g==1:x=r.choice([2880,2881,3599,3600,3601,3801,3802,4319,4320]);y=r.choice([x,4320])
                if g==3:y=x
                v=(i,x,y,r.randrange(2),int(g==2))
            elif f=='PF':
                s=r.randrange(1,1001)*(1 if g==0 else -1)
                if g==1:s=r.choice([-1000,-999,0,999,1000])
                if g==2:s=0
                p=r.randrange(1000,3001) if g!=3 else 2000
                v=(s,p)
            elif f=='RT':
                q=r.randrange(50,350);x=r.randint(0,q)
                if g==1:x=r.choice([0,1,q,q-1])
                if g==2:x=q
                if g==3:x=r.choice([min(q,199),min(q,200),min(q,201)])
                v=(q,x)
            else:
                d=r.randrange(1000,1801)*2
                z=[r.randrange(1,d//2+1),max(1,d//2-1000+r.choice([-1,0,1])),d//2+r.randrange(1,9),d//2][g]
                v=(d,z)
            if not any(v in a for a in groups):groups[g].add(v)
    firm=list(map(tuple,domain['witness']))
    if f=='RT':firm.extend((q,x) for q in [350,351] for x in range(q+1))
    if f=='ST':
        firm.extend((2,x,4320,1,1) for x in [2880,3599,3600,3601,3801,3802,4320])
        firm.extend([(1,4320,4320,1,1),(2,4320,4320,1,1)])
    if f=='LQ':firm.extend([(2000,1000),(3600,800),(3600,801)])
    return firm+[v for g in groups for v in sorted(g)],list(map(len,groups))

def inputs(job,dom):
    f=job['family'];m=job['meta'];groups,cov=generated(f,job['seed'],dom)
    for prev in m['priorSeeds']:
        groups+=generated(f,prev['seed'],dom)[0]
    if job['id']=='CT-SIZE':
        groups.extend(tuple(x[:2]) for x in load(C/'refs/ct-size.json')['cases'])
    groups+=list(map(tuple,job['extra']))
    if f=='CJX':groups,cov=cjx.paired_inputs(groups)
    if f=='ECP':groups+=ecp.paired(groups)
    if f=='OPO':groups+=opo.paired(groups)
    return [list(v) for v in dict.fromkeys(groups)],cov

def predict(f,w,mut=''):
    if f=='CJX':return cjx.predict_checkpoint(w,mut)
    if f=='SR':return sr.sr_predict(w,mut)
    if f in EXTENDED:return EXTENDED[f].predict(w,mut)
    if f=='YRD':return yrd.predict(w,mut)
    if f=='LP':return lp.predict(w,mut)
    if f in diff_extra.MUTANTS:return diff_extra.predict(f,w,mut)
    if f=='ST':
        i,x,y,third,veto=w
        require(i in [1,2] and 2880<=x<=y<=4320 and third in [0,1] and veto in [0,1],'ST_DOMAIN')
        cells=[0,0,0];shares=0;reward=96;active=[0,1,1]
        o=[0 if mut=='VETO' else veto]
        for j,t in [(i,x),(3-i,y)]:
            if mut=='ORDER' and x==y:j=3-j
            elapsed=t-(960 if j==1 else 0)
            numerator=elapsed*(3 if j==1 else 4)
            den=8*(2880 if mut=='STOP' else t)-(0 if mut=='DEN' else shares)
            if den<=0:den=1
            pay=(reward*numerator+(den-1 if mut=='ROUND' else 0))//den
            reward-=pay;shares+=numerator;cells[3-j if mut=='TO' else j]+=pay
            if mut!='LEDGER':active[j]=0
            o += [j,cells[1],cells[2],reward,shares,sum(active),active[1],active[2]]
        return o+[reward if mut!='REFUND' else 0]
    if f=='PF':
        s,p=w
        require(-1000<=s<=1000 and 1000<=p<=3000,'PF_DOMAIN')
        if mut=='SIGN':s=-s
        m=(2 if mut=='VELOCITY' else 3)*s
        t=2*m if mut=='ORDER' else 0
        a=(1 if mut=='SIZE' else 10)*m*(2000 if mut=='PRICE' else p)
        return [m,t,a,a+(0 if mut=='OMIT' else (m+t)*20000)]
    if f=='LQ':
        d,z=w;require(2000<=d<=3600 and d%2==0 and z>0,'LQ_DOMAIN')
        a=d//2 if mut!='CLOSE' else d
        if z>d-a and mut!='CAP':return [2,0,0,0,0,0]
        b=d-a-z;c=109*d-(107 if mut=='BONUS' else 108)*(a+z)
        if b!=0 and min(c,b*100)<(100001 if mut=='EQUAL' else 100000) and mut!='DUST':return [1,0,0,0,0,0]
        return [0,a,b,c,int(b==0 or 9*c>=(1000*b+(1 if mut=='HEALTH' else 0))),(7 if mut=='FEE' else 8)*(a+z)]
    q,x=w;require(0<=x<=q<=351,'RT_DOMAIN')
    a=(1440*x+(999+x if mut=='CEIL' else 0))//((999 if mut=='CURVE' else 1000)+x)
    b=q-x;c=(45 if x>0 or mut=='INACTIVE' else 0)+(10 if b and mut!='FEE' else 0)
    return [a,b,c,max(0,a+b-(0 if mut=='NET' else c)),int(b<(350 if mut=='BOUND' else 351))]
MUTANTS={'ST':'VETO ORDER DEN TO ROUND LEDGER STOP REFUND','LQ':'CLOSE CAP DUST EQUAL BONUS HEALTH FEE','PF':'SIGN VELOCITY ORDER PRICE SIZE OMIT','RT':'CEIL CURVE INACTIVE FEE NET BOUND'}
MUTANTS.update(diff_extra.MUTANTS)
MUTANTS.update(CJX=cjx.MUTATIONS,SR=sr.SR_MUTANTS,VE=ve.MUTANTS)
MUTANTS['LP']=lp.MUTANTS
MUTANTS['YRD']=yrd.MUTANTS
MUTANTS.update({family:module.MUTANTS for family,module in EXTENDED.items()})
def kill(f,rows,outs):
    hits=[]
    for m in MUTANTS[f].split():
        for i in (sorted(range(len(rows)),key=lambda i:rows[i]) if f in ['BA','WQ','LP'] else range(len(rows))):
            v,out=rows[i],outs[i]
            alt=predict(f,v,m)
            if alt!=out:
                col=next(c for c,z in enumerate(alt) if z!=out[c])
                hits.append([m,i,col,h(v),out[col],alt[col]])
                break
        else:raise ValueError('SURVIVING_MUTATION '+m)
    return hits

def check_reference(q,w,row):
    f=q['family']
    if f=='SR':return sr.sr_trace(w,row,require)
    if f=='LRC':return lrc.check_reference(row,w)
    if f in EXTENDED:return EXTENDED[f].check_reference(w,row)
    ops=row['log']
    if f=='LP':
        lp.check_reference(w,row)
        expect=lp.edges(w)
        path=lp._path(*w)
        for i,(op,obs) in enumerate(zip(row['edges'],expect,strict=True)):
            require(op['ok'] and not op['logs'] and op['who']==ops[0]['who'] and op['to']==ops[0]['to'] and op['t']==0,'LP_EDGE_CONTEXT')
            require(op['data'][10:]==''.join('%064x'%n for n in path[i:i+2]),'LP_EDGE_INPUT')
            require(op['ret']=='0x'+''.join('%064x'%n for n in obs),'LP_EDGE_RAW')
        return
    if f in diff_extra.MUTANTS:
        diff_extra.check_reference(q,w,row)
        require(ops[0]['data'][10:]==''.join('%064x'%n for n in w) and int(ops[0]['who'],16)==4099,'SUBCALL_DATA')
        if f=='WQ':require(wq_decode.decode_wq(ops[0],w)==row['result'],'WQ_LOGS')
        else:require(not ops[0]['logs'] and ops[0]['t']==0,'BA_LOGS')
        return
    require(len(ops)>0 and row['row']==w,'RAW_TRACE')
    if f=='ST':
        good=[(i,z) for i,z in enumerate(ops) if z['ok'] and len(z['logs'])==1]
        require(len(good)==3 and sum(not z['ok'] for z in ops)==1+w[4],'EVENT_LENGTH')
        order,first,last,third,veto=w
        out=[int(not ops[0]['ok'] and ops[0]['t']==2879)]
        for (k,z),token,when in zip(good[:2],[order,3-order],[first,last],strict=True):
            topics=z['logs'][0][1]
            require(len(topics)==3 and int(topics[1],16)==token and z['t']==when and int(z['who'],16)==4096+(3 if third else token),'CALLER_OR_ORDER')
            readings=[s['ret'][2:] for s in ops[k+1:k+9]]
            require(len(readings)==8 and all(len(b)%64==0 for b in readings),'ABI_LAYOUT')
            vals=[[int(b[i:i+64],16) for i in range(0,len(b),64)] for b in readings]
            u,seconds,n=vals[0]
            require(seconds%2**125==0 and vals[7][0]==96 and vals[3][0]==4097 and vals[4][0]==4098,'Q128_OR_AUTHORITY')
            out.extend([token,vals[1][0],vals[2][0],u,seconds//2**125,n,vals[3][1],vals[4][1]])
        out.append(int(good[-1][1]['ret'],16))
        require(out==row['result'],'RAW_READINGS')
    else:
        require(len(ops)==1,'EXTRA_CALL')
        z=ops[0];s=z['ret'][2:];words=[int(s[i:i+64],16) for i in range(0,len(s),64)]
        if f=='PF':
            out=[v-(1<<256) if v>>255 else v for v in words]
        elif f=='LQ':
            if z['ok']:out=[0]+words
            else:
                why=bytes.fromhex(s)[68:].rstrip(b'\0')
                require(why in [b'DUST',b'CAP'],'UNKNOWN_REVERT')
                out=[1 if why==b'DUST' else 2,0,0,0,0,0]
        else:
            q0,x=w;gross=words[0];b=q0-x;fee=45*(x!=0)+10*(x!=q0)
            out=[gross,b,fee,max(gross+b-fee,0),int(x<=q0 and b<=350)]
        require(out==row['result'],'REFERENCE_PROJECTION')
def reference(job,dom,raw):
    if job['family']=='VE':return ve.reference(job,dom,raw)
    if job['family']=='SR':sr.sr_setup(raw,require)
    if job['family']=='DVS':dvs.check_envelope(raw)
    if job['family']=='CJX':
        cjx.check_assets(raw,dom,{z['id']:z for z in load(C/'sources.json')})
        cjx_ctx=cjx.check_cjx_setup(raw)
    if job['family']=='CT':ct.check_setup(raw)
    if job['family']=='VEST':vest_diff.check_sources(dom,raw)
    if job['family']=='OCX':ocx.check_envelope(raw)
    if job['family']=='LRC':lrc.check_envelope(raw)
    if job['family']=='ROLL':roll_setup=roll.check_setup(raw)
    if job['family']=='ECP':ecp.check_setup(raw,dom)
    if job['family']=='OPO':opo.check_setup(raw,dom)
    if job['family']=='OIF':oif.check_envelope(raw,dom)
    if job['family']=='VPR':vpr.check_sources(dom,raw)
    if job['family']=='LFO':lfo_context=lfo.check_setup(raw,dom)
    if job['family']=='UMB':umb.check_setup(raw,dom)
    if job['family']=='DRC':drc.check_setup(raw,dom)
    if job['family']=='OSR':osr.check_setup(raw,dom)
    if job['family']=='DFX':dfx.check_setup(raw,dom)
    if job['family']=='BGT':bgt.check_setup(raw,dom)
    if job['family']=='DRB':drb.check_setup(raw,dom)
    engine={'BGT':bgt.FORK,'DFX':dfx.FORK,'OSR':osr.FORK,'DRC':drc.FORK,'UMB':umb.FORK,'OPO':'spot-rules','OIF':oif.FORK,'DRB':drb.FORK,'ECP':'electra'}.get(job['family'],'shanghai')
    rows,cov=inputs(job,dom)
    require(len(rows)==len(raw['raw']) and min(cov)>=32 and raw['fork']==engine,'COVERAGE')
    yrd_ctx=yrd.check_setup(raw) if job['family']=='YRD' else None
    outs=[];used=set()
    for i,(w,r) in enumerate(zip(rows,raw['raw'],strict=True)):
        if yrd_ctx is not None:yrd.check_reference(w,r,yrd_ctx)
        elif job['family']=='CJX':cjx.check_checkpoint(w,r,cjx_ctx)
        elif job['family']=='ROLL':roll.check_reference(roll_setup,w,r)
        elif job['family']=='LFO':lfo.check_reference(w,r,lfo_context)
        else:check_reference(job,w,r)
        got=r['result'];want=predict(job['family'],w)
        require(len(got)==len(dom['observations']) and got==want,'MODEL_MISMATCH row='+str(w)+' got='+str(got)+' expected='+str(want))
        outs.append(got)
        for k,name in enumerate(dom['observations']):
            used.add((i,k,name))
    require(len(used)==len(rows)*len(dom['observations']),'FIELD_MISSING')
    for extra in job['claims']:
        require(extra['input'] in rows and outs[rows.index(extra['input'])]==extra['expect'],'CANDIDATE_DIFFERENCE')
    must=[[rows.index(v),v,outs[rows.index(v)]] for v in dom['witness']]
    if job['family']=='LP':require(lp.coverage(rows,outs)==cov,'LP_OBSERVED_COVERAGE')
    if job['family']=='YRD':cov=yrd.check_evidence(rows,outs,must)
    if job['family']=='BA':
        rowsIn=[s for w,s in zip(rows,outs) if 291<=w[0]<=320 and 96<=w[1]<=105]
        require(len(rowsIn)==300 and sum(s[0] for s in rowsIn)==270 and sum(s[10] for s in rowsIn)==242 and sum(s[10]*s[11] for s in rowsIn)==56 and sum(s[10]*s[11]*(1-s[9]) for s in rowsIn)==49,'BA_CENSUS')
    if job['family']=='WQ':
        require(len(rows)==441 and sum(s[5] for s in outs)==100 and sum(s[0]+s[1]>=2002 and not s[5] for s in outs)==90,'WQ_CENSUS')
    if job['family']=='CJX':
        require(cjx.coverage(rows,outs)==cov,'CJX_OBSERVED_COVERAGE')
        cjx.check_triggers(rows,outs)
    elif job['family']=='SR':cov=sr.sr_coverage(rows,outs,require)
    elif job['family']=='DVS':cov=dvs.coverage(rows,outs,raw,dom)
    elif job['family']=='RP':require(rp.coverage(rows,outs,dom,raw)==cov,'RP_OBSERVED_COVERAGE')
    elif job['family']=='LRC':require(lrc.coverage(job['seed'],rows,outs)==cov,'LRC_OBSERVED_COVERAGE')
    elif job['family']=='ROLL':require(roll.coverage(rows,outs)==cov,'ROLL_OBSERVED_COVERAGE')
    elif job['family'] in EXTENDED:cov=EXTENDED[job['family']].coverage(rows,outs)
    hits=kill(job['family'],rows,outs)
    links=[[k,v,outs[k]] for k,v in enumerate(rows)]
    obs=[[i,name,k,value] for i,o in enumerate(outs) for k,(name,value) in enumerate(zip(dom['observations'],o,strict=True))]
    reports=dict(schema='run/2',input_sequence_digest=h(rows),reference_raw_digest=h(raw),model_raw_digest=h(outs),actual_universe_digest=h(sorted(used)),actual_compared_digest=h(obs),actual_exclusions_digest=h([]),actual_behavior_digest=h([[v[0],o[0],len(r['log'])] for v,o,r in zip(rows,outs,raw['raw'],strict=True)]),coverage_mutants_digest=h([cov,hits]),lean_constants_map_digest=h(links),shards_digest=h([[i,min(i+16,len(rows))] for i in range(0,len(rows),16)]),witness_bindings_digest=h(must),execution_report_digest=h([raw['compiler'],raw['programs'],raw['files'],raw['source']]))
    if job['family']=='ECP':
        reports['actual_behavior_digest']=h([[v,y,[len(z['calls']) for z in r['log']]] for v,y,r in zip(rows,outs,raw['raw'],strict=True)])
    if job['family'] in ('OIF','OPO','DRB','BGT','DFX','OSR','DRC','UMB'):
        reports['actual_behavior_digest']=h([[w,y,r['log']] for w,y,r in zip(rows,outs,raw['raw'],strict=True)])
    return dict(rows=rows,expected=outs,mandatory=must,mutations=hits,coverage=cov,reports=reports)
def run():
    job=load(OUT/'job.json');dom=load(C/'bindings'/f"{job['id']}.json")
    if job['family']=='VE':return ve.run(job,dom)
    rows,_=inputs(job,dom)
    save(OUT/'inputs.json',rows)
    runner={'BGT':'BGT/run.cjs','DFX':'DFX/run.cjs','OSR':'OSR/run.cjs','DRC':'DRC/run.cjs','UMB':'UMB/run.cjs','OIF':'OIF/run.cjs','OPO':'OPO/run.cjs','DRB':'DRB/run.cjs','LP':'LP/run.cjs','OCX':'OCX/run.cjs','CT':'run-ct.cjs','CJX':'cjx/cjx_ref.cjs','SR':'run-sr.cjs','DVS':'DVS/run.cjs','RP':'RP/run-rp.cjs','ROLL':'ROLL/run.cjs','LRC':'LRC/run.cjs'}.get(job['family'],'run.cjs')
    command=[sys.executable,'-I','-B','ECP/ecp_ref.py'] if job['family']=='ECP' else ['node',runner,job['family']]
    ref=subprocess.run([*command,str(OUT/'inputs.json'),str(OUT/'reference.json')],cwd=C/'refs',capture_output=True,timeout=900)
    require(ref.returncode==0,'REFERENCE_ENGINE '+ref.stderr.decode(errors='replace')[:1600])
    raw=load(OUT/'reference.json')
    report=reference(job,dom,raw)
    save(OUT/'evidence.json',report)
    print('DIFF_OK',job['id'],len(rows),'reference executions;',len(report['mutations']),'mutants detected, zero mismatches')
if __name__=='__main__':
    require(os.environ.get('GITHUB_ACTIONS')=='true','REMOTE_ONLY')
    run()
