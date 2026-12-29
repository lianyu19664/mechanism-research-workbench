"""ROLL-END controller integration. Source decoding and prediction have separate inputs."""
from common import h, load, require
from .projection import MUTANTS, generated, predict
from .receipt import ROOT, source_list, COMPILER
from .trace import check_reference, check_setup


def coverage(rows,outs):
    """Recount using wallet, votes, pending and matured balances read from receipts."""
    cases = {tuple(w):z for w,z in zip(rows,outs,strict=True)}
    require(len(rows)==len(cases)==192 and set(cases)=={(t,s) for t in range(1,7) for s in range(32)},
            'ROLL_GRID')
    # Midpoint cash, locked, votes, pending, withdrawable, term and final cash.
    modes = [(100,0,0,0,0,0,100),(0,100,0,0,100,0,100),
             (0,100,100,0,0,16,0),(0,100,0,100,0,17,0)]
    counts = [0]*4
    signs = [0]*3
    for (t,s),z in cases.items():
        m,k = divmod(s,8)
        observed = tuple(z[4:10]+[z[13]])
        require(observed==modes[m] and z[0]==1,'ROLL_MODE')
        counts[modes.index(observed)] += 1
        require(z[2]==(7+t if k else 7) and z[3]==cases[t,k][3] and z[11]==z[3]+z[10],'ROLL_HORIZONS')
        require(z[11]+z[12]==98+14*k and z[14]==0,'ROLL_RECONCILE')
        if m:
            require(z[11]==z[12],'ROLL_EQUAL_SPLIT')
        else:
            require(z[10]==0,'ROLL_NO_TAIL')
        if k==0:
            require(z[3]==49 and z[10]==0,'ROLL_CONTROL')
        elif m==0:
            signs[0 if z[3]<49 else 1 if z[3]==49 else 2] += 1
    require(signs==[15,6,21] and counts==[48]*4,'ROLL_DIRECTIONS')
    require([cases[4,s][3] for s in (0,1,4,5)]==[49,40,49,52] and
            [cases[4,s][11] for s in (1,9,17,25)]==[40,56,56,56] and
            cases[1,7][3]==85 and cases[6,31][11]==98,'ROLL_WITNESSES')
    return counts


def audit(job,meta,dom,spec,raw,evidence):
    """Recheck identity, source inventory, mandatory replay, and raw actions at SEAL."""
    proposal = load(ROOT/'proposal.json')
    require(job['id']=='ROLL-END' and job['family']==meta['family']=='ROLL' and
            meta['formalizes']==proposal['id']=='ROLL' and meta['lead_digest']==h(proposal) and
            meta['root']=='ROOT-ROLL','ROLL_LEAD')
    require(spec['kind']=='FORALL' and spec['target']=='Rollover.noDrop' and
            spec['negation']=='Rollover.failure' and spec['entry']=='Rollover.admissible' and
            spec['step']=='Rollover.step' and meta['goal']=='REFUTE','ROLL_QUANTIFIERS')
    require(dom['entry']=='CvxLockerV2' and dom['anchors']==[s['id'] for s in source_list()] and
            len(dom['witness'])==19 and len(dom['observations'])==15,'ROLL_BINDING')
    rows,outs = evidence['rows'],evidence['expected']
    require(rows[:len(dom['witness'])]==dom['witness'] and
            evidence['coverage']==coverage(rows,outs),'ROLL_REPLAY')
    names = check_setup(raw)
    for w,z,receipt in zip(rows,outs,raw['raw'],strict=True):
        require(check_reference(names,w,receipt)==z,'ROLL_RAW_RECEIPT')
    for mutant,index,col,digest,before,after in evidence['mutations']:
        require(index<len(dom['witness']) and digest==h(rows[index]) and
                outs[index][col]==before and before!=after,'ROLL_TRIGGER')
