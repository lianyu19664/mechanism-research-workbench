"""ROLL-END controller integration. Source decoding and prediction have separate inputs."""
from common import require
from .projection import MUTANTS, generated, predict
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
