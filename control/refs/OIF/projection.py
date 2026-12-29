"""Analytic projection of the conditional two-account stress ledger."""
import random
import re
from itertools import accumulate
from common import C, h, load, require

BASE = C / "refs" / "OIF"
FORK = "okx-rulebook/1"
MUTANTS = ("POLARITY ENTRY TERMINAL SHORT_SIGN NO_FEE FIXED_RESERVE POST_ONLY "
           "PRE_ONLY POOL BILLS_ONLY AT_PAR RATE_ONLY CASH_ONLY")
FILES = ("run.cjs", "projection.py", "rules.json", "known.json", "proposal.json", "sources.json")
OBS = ("longExtra shortExtra sumBp longNetPaid paidAfter1 paidAfter2 paidAfter3 "
       "minBillLong minBillShort minAllLong minAllShort status").split()
LEAD = "066e2474814b8a62ffcd2ceda590391bfde83378de6c7976d14500d1807dadf7"
SOURCES = ("OIF01", "OIF02", "OIF03", "OIF04")
PINS = {
    "sources.json":"cf054e15046742427bb9f979bbd65ec793a252b610ae07725edd4239982f83da",
    "rules.json":"cf522798cd6e450779fd3ca6b8d4ddba965f1fcd7160f412d99401a568168a77",
    "known.json":"3dfbe19248a879874f7720e3b67d6d4589a4ee38cb12ad17f07703863eaf3124",
}
PLANS = ((243700,261901), (243701,261901), (249300,261901), (249301,261901),
         (249301,261900), (0,0), (252801,252801), (255601,255601))
L, H, STRIDE = 9860, 10140, 11521


def encode(mark, rate):
    return (rate+20)*281 + mark-L


def generated(seed, dom):
    fixed = load(BASE / "known.json")["witness"]
    require(dom["witness"] == fixed, "OIF_WITNESS")
    rng = random.Random(int(seed, 16))
    groups = [[] for _ in range(4)]
    for delta in rng.sample(range(1,141),32):
        groups[0].append((4*STRIDE+encode(10000+delta,20),
                          rng.randrange(8)*STRIDE+encode(rng.randint(L,9999),-20)))
    for i, second in enumerate(rng.sample(range(STRIDE),32)):
        first = encode(L,20) if i%2 == 0 else encode(H,-20)
        groups[1].append((rng.randrange(3)*STRIDE+first, 5*STRIDE+second))
    for delta in rng.sample(range(1,141),32):
        groups[2].append((rng.choice((0,1,3))*STRIDE+encode(10000+delta,20),
                          STRIDE+encode(rng.randint(10001,H),20)))
    for first in rng.sample(range(STRIDE),32):
        groups[3].append((rng.randrange(3)*STRIDE+first, 3*STRIDE+rng.randrange(STRIDE)))
    generated_rows = [pair for group in groups for pair in group]
    require(len(set(generated_rows)) == 128, "OIF_STRATA")
    return list(map(tuple,fixed))+generated_rows, list(map(len,groups))


def layout(row):
    require(len(row)==2 and all(type(n) is int for n in row), "OIF_PAIR")
    u,v = row
    require(0 <= u <= 69125 and 0 <= v <= 92167, "OIF_DOMAIN")
    tag, first = divmod(u, STRIDE)
    plan, second = divmod(v, STRIDE)
    ra, ma = divmod(first,281)
    rb, mb = divmod(second,281)
    a,b,r,s = L+ma, L+mb, ra-20, rb-20
    marks = [(a,b,b,a), (a,b,a,b), (a,a,b,b), (a,b,(a+b)//2,(a+b+1)//2),
             (a,b,a,b), (a,a,b,b)][tag]
    rates = [(r,s,-s,-r), (r,s,-r,-s), (r,-r,s,-s), (r,s,-r,-s),
             (r,s,-s,-r), (r,r,s,s+1)][tag]
    return marks, rates, PLANS[plan]


def prefix(marks, rates):
    return list(accumulate((m*r for m,r in zip(marks,rates,strict=True)),initial=0))


def predict(row, mut=""):
    require(not mut or mut in MUTANTS.split(), "OIF_MUTANT")
    marks,rates,(x,y) = layout(row)
    z = prefix(marks,rates)
    head = [x,y,sum(rates),z[4],*z[1:4]]
    if (any(abs(r)>20 for r in rates) or
            (mut!="CASH_ONLY" and sum(rates)!=0) or (mut!="RATE_ONLY" and z[4]!=0)):
        return head+[0]*5
    if mut=="POLARITY":
        z = [-i for i in z]
    elif mut=="ENTRY":
        z = prefix([10000]*4,rates)
    elif mut=="TERMINAL":
        z = [0]*5
    def pair(m,d):
        k = 450000 if mut=="FIXED_RESERVE" else (40 if mut=="NO_FEE" else 45)*m
        return (x-98000000+10000*m-k-d,
                y+102000000-10000*m-k+(-d if mut=="SHORT_SIGN" else d))
    sides = {"POST_ONLY":(1,), "PRE_ONLY":(0,)}.get(mut,(0,1))
    observed = [pair(m,z[i+j]) for i,m in enumerate(marks) for j in sides]
    p,q = (min(values) for values in zip(*observed))
    ends = [pair(m,d) for m in (L,H) for d in z[1:4]]
    l,s = (min(values) for values in zip(*observed,*ends))
    if mut=="BILLS_ONLY":
        l,s = p,q
    bound = -1 if mut=="AT_PAR" else 0
    status = 1 if min(p,q)<=bound else 2 if min(l,s)<=bound else 3
    if mut=="POOL":
        status = (1 if min(map(sum,observed))<=0 else
                  2 if min(map(sum,ends))<=0 else 3)
    return head+[p,q,l,s,status]


def check_reference(row, item):
    marks,rates,(x,y) = layout(row)
    ticks = [list(t) for t in zip(marks,rates,strict=True)]
    z = prefix(marks,rates)
    bad = sum(not (L<=m<=H and -20<=r<=20) for m,r in ticks)
    def observation(m,d):
        return [10*m,10000*m,40*m,5*m,(m-10000)*10000,
                2000000+x-d,2000000+y+d,
                x-98000000+9955*m-d,y+102000000-10045*m+d]
    log = []
    if bad or sum(rates) or z[-1]:
        log.append(["X",bad,sum(rates),z[-1]])
    else:
        for k,(m,r) in enumerate(ticks,1):
            log.append(["B",k,m,r,z[k]-z[k-1],observation(m,z[k-1]),observation(m,z[k])])
            if k<4:
                strip = [observation(t,z[k]) for t in range(L,H+1)]
                log.append(["G",k,281,strip[0],strip[-1],strip[0][7],strip[-1][8],h(strip)])
    expected = dict(row=list(row),ticks=ticks,log=log,result=predict(row))
    require(h(item)==h(expected), "OIF_LEDGER_"+str(row))


def coverage(rows, outs):
    require(len(rows)==len(outs)==len(set(map(tuple,rows))), "OIF_SIZE")
    known = load(BASE / "known.json")
    require(rows[:len(known["witness"])]==known["witness"], "OIF_WITNESS_ORDER")
    observed = dict(zip(map(tuple,rows),outs,strict=True))
    for row,result in known["anchors"]:
        require(observed.get(tuple(row))==result, "OIF_KNOWN")
    for mut,row,original,alternative in known["status_controls"]:
        require(observed[tuple(row)][-1]==original!=alternative and
                predict(row,mut)[-1]==alternative, "OIF_STATUS_"+mut)
    require([line[0] for line in known["status_controls"]]==MUTANTS.split(), "OIF_CONTROLS")
    counts = [sum(o[-1]==status for o in outs) for status in range(4)]
    require(sum(counts)==len(rows) and min(counts)>=32, "OIF_COVERAGE")
    for row in ((280,69406),(280,80927)):
        require(observed[row][-1]==1 and observed[row][8]<0, "OIF_SPLIT")
    require(observed[(11520,23041)][:4]==observed[(34562,23041)][:4] and
            observed[(11520,23041)][-1]==2 and observed[(34562,23041)][-1]==3, "OIF_ORDER")
    return counts


def check_source(source, raw):
    anchors = {r["id"]:r for r in load(BASE/"sources.json")}
    require(source["id"] in SOURCES and source==anchors[source["id"]], "OIF_SOURCE")
    require(raw["files"]["OIF/sources.json"]==h((BASE/"sources.json").read_bytes()),
            "OIF_FACT_FILE")
    require(source["url"].startswith("https://www.okx.com/en-us/help/") and
            re.fullmatch("[0-9a-f]{64}",source["raw_sha256"]) and source["locator"],
            "OIF_RULE_ID")
    for part in source["paragraphs"]:
        require(part["blocks"] and part["locator"] and part["bytes"]>0 and
                re.fullmatch("[0-9a-f]{64}",part["sha256"]) and
                h(part["summary"].encode())==part["summary_sha256"], "OIF_FACT_PIN")


def check_envelope(raw, dom):
    files = {"OIF/"+n:h((BASE/n).read_bytes()) for n in FILES}
    require(all(files["OIF/"+k]==d for k,d in PINS.items()), "OIF_DOCUMENT_PINS")
    require(set(raw)=={"family","fork","compiler","programs","files","source","raw"} and
            raw["family"]=="OIF" and raw["fork"]==FORK and
            raw["compiler"]=="node:integer-rule-projection/1" and
            raw["programs"]=={"OIF":files["OIF/run.cjs"]} and raw["files"]==files and
            raw["source"]==files["OIF/rules.json"], "OIF_PROGRAMS")
    require(dom["entry"]=="OIF" and dom["name"]=="IsoPath" and
            dom["anchors"]==list(SOURCES) and dom["observations"]==OBS, "OIF_BINDING")
    require(h(load(BASE/"proposal.json"))==LEAD, "OIF_LEAD")
    registry = {r["id"]:r for r in load(C/"sources.json")}
    for key in SOURCES:
        check_source(registry[key],raw)
    table = load(BASE/"rules.json")
    require(table["schema"]=="oif-public-rules/1" and
            {v[0] for v in table["translation"]}==set(SOURCES), "OIF_TABLE")
    require(table["conditional"]==dict(baseUnits=10,multiplier=1,entryUSDT=100000,
            leverage=50,maintenanceBp=40,feeBp=5,centPerUSDT=100,bpDenominator=10000,
            markUnitUSDT=10,minMark=L,maxMark=H,absRateBp=20,
            depositsCent=list(map(list,PLANS))), "OIF_GRID")


def audit(job, metadata, dom, raw, evidence, cert, spec):
    check_envelope(raw,dom)
    require(job["id"]=="OIF-PATH" and metadata["root"]=="ROOT-OIF" and
            metadata["formalizes"]=="OIF" and metadata["lead_digest"]==LEAD and
            metadata["engine"]=="vectors" and metadata["goal"]=="PROVE" and
            metadata["certificate"]=="Task.prove", "OIF_EDITION")
    require(spec["primary_anchor"]["kind"]=="RULE" and
            spec["economic_endpoint"]["usability"]=="LEDGER_ONLY" and
            spec["kind"]=="FORALL" and spec["entry"]=="IsoPath.admissible" and
            spec["target"]=="IsoPath.frontier" and spec["negation"]=="IsoPath.failure",
            "OIF_SCOPE")
    expected = {"Task.admit","Task.negation"}
    if job["meta"]["phase"]!="ADMIT":
        expected |= {"Task.payment","Task.extremes","Task.billReserve","Task.gapReserve",
                     "Task.billFloor","Task.gapFloor","Task.prove"}
    require(expected<=set(cert["targets"]), "OIF_TARGETS")
    require(evidence["coverage"]==coverage(evidence["rows"],evidence["expected"]),
            "OIF_COVERAGE_AUDIT")
