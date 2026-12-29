"""Independent piecewise projection and paired replay for LRC-ORDER."""
from random import Random
from common import require
from .raw import D, M, U, envelope, words, check_source

MUTANTS = ('EQUALITY FROZEN_MODE REVERSE FULL_COLLATERAL NO_GAS NO_PLUS_ONE '
           'POST_PRODUCT IGNORE_REMAINDER FREE_EXIT')
MANDATORY = [(i,h) for h in (13500,14399,14400,14999,15000,15899) for i in (1,2)]

def groups(seed):
    """Disjoint ranges. Every sampled collateral has two separately reset batch calls."""
    rng=Random(int(seed,16))
    edge=[]
    for cut in (14400,15000):
        edge += [cut+j for j in (-2,-1,0,1,2)]
        edge += rng.sample([cut+j for j in range(-16,17) if abs(j)>2],3)
    grids=[rng.sample(range(13520,14380),16), edge,
           rng.sample(range(15020,15880),16), rng.sample(range(14420,14980),16)]
    return [[(i,h) for h in sorted(grid) for i in (1,2)] for grid in grids]

def generated(seed,domain):
    mandatory=[tuple(w) for w in domain['witness']]
    require(mandatory==MANDATORY,'LRC_WITNESS_SET')
    strata=groups(seed)
    samples=[w for group in strata for w in group]
    require(len(set(samples))==len(samples)==128,'LRC_STRATA')
    return list(dict.fromkeys(mandatory+samples)),[len(g) for g in strata]

def predict(w,mut=''):
    require(not mut or mut in MUTANTS.split(),'LRC_MUTANT')
    i,h=w
    require(i in (1,2) and 13500<=h<15900,'LRC_DOMAIN')
    first=3-i if mut=='REVERSE' else i
    gate=15000 if first==1 else 14400
    start=(11100+h)*U//18000
    post=(7500+h)*U//15000 if first==1 else (3600+h)*U//12000
    more=h<gate or (mut=='EQUALITY' and h==gate) or mut=='FROZEN_MODE'
    d=9000 if more else 3000*first
    posted={3000:36000,6000:75000,9000:111000}[d]
    capped=posted if mut=='FULL_COLLATERAL' else 11*d
    gas=0 if mut=='NO_GAS' else capped//200
    sent=capped-gas
    per=sent*M//12000
    product=(12000-d)*U//12000-int(mut!='NO_PLUS_ONE')
    remain=4000*product
    gain=sent*M//3
    if mut=='POST_PRODUCT':
        gain=gain*product//U
    target=(40000 if mut=='FREE_EXIT' else 40020)*U
    threshold=1+(target-1-(0 if mut=='IGNORE_REMAINDER' else remain))//gain
    return [i,h,*divmod(start,D),*divmod(post,D),int(more),d,sent,gas,posted-capped,
            12000-d,per,*divmod(product,D),*divmod(remain,D),gain//M,threshold]

def check_envelope(raw):
    envelope(raw)

def check_reference(row,w):
    out=words(row,w)
    i,h=w
    before=out[2]*D+out[3]
    post=out[4]*D+out[5]
    more,d,sent,gas,surplus,balance,unit=out[6:13]
    product=out[13]*D+out[14]
    remaining=out[15]*D+out[16]
    gain=out[17]*M
    threshold=out[18]
    first_debt=3000*i
    first_coll=36 if i==1 else 75
    remaining_coll=(111-first_coll)*100+h
    remaining_debt=18000-first_debt
    require(before*18000<=(11100+h)*U<(before+1)*18000 and
            post*remaining_debt<=remaining_coll*U<(post+1)*remaining_debt,'LRC_TCR_FLOOR')
    require(all(out[j]<D for j in (3,5,14,16)) and 125*U//100<before<150*U//100
            and post>125*U//100 and more==int(post<150*U//100),'LRC_MODE')
    require(d==(9000 if more else first_debt) and d<=11999 and balance==12000-d and
            sent+gas+surplus=={3000:36000,6000:75000,9000:111000}[d] and
            (sent+gas)==d*11 and gas*200==sent+gas,'LRC_BALANCE')
    require(unit*12000==sent*M and product>=D and (product+1)*12000==balance*U and
            remaining==4000*product and remaining<=balance*U-U and
            balance*U-remaining-8000*product==12000 and
            gain==4000*unit and gain*3==sent*M,'LRC_TWO_DEPOSITS')
    require(threshold>0 and remaining+(threshold-1)*gain<40020*U<=remaining+threshold*gain,
            'LRC_CUTOFF')

def check_cases(rows,outs):
    table={tuple(w):out for w,out in zip(rows,outs,strict=True)}
    require(len(table)==len(rows) and list(table)[:len(MANDATORY)]==MANDATORY,'LRC_REPLAY_ORDER')
    # Concrete retained amounts and prices are required even if the random sequence changes.
    expected={
        13500: ((9000,32835,1189),(9000,32835,1189)),
        14399: ((9000,32835,1189),(9000,32835,1189)),
        14400: ((9000,32835,1189),(6000,21890,1737)),
        14999: ((9000,32835,1189),(6000,21890,1737)),
        15000: ((3000,10945,3383),(6000,21890,1737)),
        15899: ((3000,10945,3383),(6000,21890,1737)),
    }
    for h,both in expected.items():
        for i,triplet in enumerate(both,1):
            out=table[i,h]
            require((out[7],out[17],out[18])==triplet,'LRC_EDGE_AMOUNTS')
    for h in {w[1] for w in table}:
        if (1,h) not in table or (2,h) not in table:
            continue
        a,b=table[1,h],table[2,h]
        require(a[2:4]==b[2:4] and (a[18]<b[18])==(14400<=h<15000)
                and (b[18]<a[18])==(h>=15000),'LRC_RANK')
        floor=max(a[18],b[18])
        require(floor==(1189 if h<14400 else 1737 if h<15000 else 3383),'LRC_ROBUST')
        def both_hit(p):
            return all(o[15]*D+o[16]+o[17]*M*p>=40020*U for o in (a,b))
        require(both_hit(floor) and not both_hit(floor-1),'LRC_PRICE_ADJACENCY')
    return table

def coverage(seed,rows,outs):
    table=check_cases(rows,outs)
    sizes=[]
    for g,group in enumerate(groups(seed)):
        require(set(group)<=table.keys() and len(set(group))==32,'LRC_OBSERVED_GROUP')
        for i,h in group:
            out=table[i,h]
            if g==0:
                require(out[6:8]==[1,9000],'LRC_NORMAL')
            elif g==1:
                require(min(abs(h-14400),abs(h-15000))<=16,'LRC_BOUNDARY')
                if h==(15000 if i==1 else 14400):
                    require(out[4:7]==[1500000000,0,0],'LRC_CCR_EQUALITY')
            elif g==2:
                require(out[6:8]==[0,3000*i],'LRC_CONTROL')
            else:
                require(table[1,h][6:8]==[1,9000] and table[2,h][6:8]==[0,6000],
                        'LRC_SEQUENCE')
        sizes.append(len(set(group)))
    return sizes
