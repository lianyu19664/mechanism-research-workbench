"""Independent closed-form inventory projection for the BGT-FLEX synthetic contract."""
import random
import re
from common import C, h, load, require

BASE = C / "refs" / "BGT"
FORK = "bitget-dogs/1"
LEAD = "99aaadd2378792de87356982732d68bc8a0f6b21583ccdf931689322606d3eb1"
SOURCES = ["BGT01", "BGT02"]
PINS = {
    "known.json":"6a009b808f2800beec04ac07cf3e3577dcb0e087715f664033e54e1badbba062",
    "proposal.json":"1248c977670b1e0d7fa36a9bba23c34fd9d3dbb0ba59856878e810a18aa1b3c2",
    "rules.json":"3c41c32b3e24c532680e04aa70b1d974a79badbc1780b76a8871ff020575279f",
    "sources.json":"075c0287b1ada00131c73a71e4fa47715ceebcfb500c694365cddbd3ac2dc9fa",
}
FILES = (*PINS, "run.cjs", "projection.py")
FIELDS = ("mappedQty reserveK redirectR orderUSDT depositUSDT blindMin earlyMin "
          "redirectFloor defaultA sentA netTransfer availableA availableB status").split()
MUTANTS = ("NO_MAP REPRICE UNLOCK PENDING NO_LAG LEAK NO_NEWS NO_LINK UNKNOWN_ONLY "
           "ONE_SIDED ROUND_DOWN EARLY_LOSS NO_DEBIT AT_PAR")
BUDGET = (5000,5700,4999,5699,9700,9699,0,11200,16200,11199)


def generated(seed, dom):
    known = load(BASE/"known.json")
    require(dom["witness"]==known["witness"], "BGT_WITNESS")
    rng = random.Random(int(seed,16))
    pools = [[],[],[],[]]
    # Hold x and r fixed across both signals, both losses and the no-reserve control.
    for delta in rng.sample(range(3301,4000),32):
        rights = rng.randint(2350,4699)
        pools[0].extend([(22000+delta,rights),(33000+delta,rights)])
        pools[1].append((delta,rights))
        pools[2].append((delta,60000+rights))
        pools[3].append((11000+delta,rights))
    rows = [tuple(w) for w in known["witness"]]+[w for group in pools for w in group]
    require(len(rows)==len(set(rows)), "BGT_DUP")
    return rows,list(map(len,pools))


def decode(row):
    require(len(row)==2 and all(type(n) is int for n in row),"BGT_PAIR")
    u,v=row
    label,rem=divmod(u,11000)
    tier,r=divmod(v,10000)
    high=27500 if label>=4 else 21000
    x=17000+rem
    require(0<=label<8 and x<=high and 0<=tier<len(BUDGET),"BGT_DOMAIN")
    return high,x,BUDGET[tier],r,label%4>=2,label%2==1


def predict(row,mut=""):
    require(not mut or mut in MUTANTS.split(),"BGT_MUTANT")
    high,x,K,r,early,lateB=decode(row)
    A,B=high-16300,5000
    span=A+B
    movable=span-(r if mut=="ONE_SIDED" else 2*r)
    known=max(4000,A,B,movable)
    blind=max(known,5700)
    if mut=="UNKNOWN_ONLY":
        blind=known
    if mut=="EARLY_LOSS":
        known=blind
    need=max(0,(span-K+int(mut!="ROUND_DOWN"))//2)
    if mut=="NO_MAP":
        x=5000
    amount=x*44//100 if mut=="REPRICE" else 2200
    deposit=0 if mut=="UNLOCK" else 2200
    start=min(K,max(0,A-r))
    informed=(early or mut=="LEAK") and mut!="NO_NEWS"
    effective=18000 if informed and lateB else 16000
    sent=min(K,max(0,A-2*r,x-effective-300))
    i,j=((0,2000) if lateB else (2000,0))
    if mut=="NO_LAG":
        i,j=0,0
    rawA=18000+sent-i+(2000 if mut=="PENDING" else 0)
    rawB=x+K-sent-j
    transfer=0 if mut=="NO_LINK" else max(0,min(300,x-rawA,rawB-20000))
    a=rawA+transfer
    b=rawB-(0 if mut=="NO_DEBIT" else transfer)
    target=known if early else blind
    at=int(mut=="AT_PAR")
    status=0 if a<x+at else 1 if b<20000+at else 2 if K<target else 3
    return [x,K,r,amount,deposit,blind,known,need,start,sent,transfer,a,b,status]


def check_reference(row,item):
    high,x,K,r,early,lateB=decode(row)
    out=predict(row)
    blind,known,need,u,k,t,a,b,status=out[5:]
    i,j=(0,2000) if lateB else (2000,0)
    signal=int(lateB) if early else -1
    require(0<=u<=K and 0<=k<=K and abs(u-k)<=r and 0<=t<=300 and
            a+b==16000+x+K and a==18000-i+k+t and b==x-j+K-k-t,"BGT_BOOK")
    require((not t or (a<=x and b>=20000)) and
            (status!=3 or (a>=x and b>=20000)),"BGT_COVER")
    log=[["map",5000,x,2200,2200,2000,0],["reserve",high,K,r,u,K-u],
         ["dispatch",signal,k,K-k],["arrival",i,j,a-t,b+t],
         ["transfer",t,a,b],["due",x,20000,a>=x,b>=20000],
         ["cover",blind,known,need,status]]
    require(h(item)==h(dict(row=list(row),log=log,result=out)),"BGT_RECEIPT_"+str(row))


def coverage(rows,outs):
    known=load(BASE/"known.json")
    require(len(rows)==len(set(map(tuple,rows)))==len(outs) and
            rows[:len(known["witness"])]==known["witness"],"BGT_REPLAY_ORDER")
    data=dict(zip(map(tuple,rows),outs,strict=True))
    require(all(data[tuple(case["input"])]==case["expect"] for case in known["cases"]),
            "BGT_KNOWN")
    require([c[0] for c in known["controls"]]==MUTANTS.split(),"BGT_CONTROLS")
    for mutation,row,col in known["controls"]:
        require(data[tuple(row)][col]!=predict(row,mutation)[col],"BGT_SENSITIVITY_"+mutation)
    counts=[sum(o[-1]==v for o in outs) for v in (3,2,0,1)]
    require(sum(counts)==len(rows) and min(counts)>=32,"BGT_STRATA")
    pairs=0
    for (d,r),a in data.items():
        if not (3301<=d<4000 and 2350<=r<4700):
            continue
        keys=[(d+11000,r),(d+22000,r),(d+33000,r),(d,r+60000)]
        if not all(w in data for w in keys):
            continue
        b,c,f,zero=(data[w] for w in keys)
        require([z[-1] for z in (a,b,c,f,zero)]==[2,1,3,3,0] and
                a[8]==b[8]==c[8]==f[8] and a[9]==b[9]==c[9]==f[9]+2000 and
                b[12]==19300 and a[5:7]==[5700,5000] and a[10]==f[10]==300,
                "BGT_INFORMATION")
        pairs+=1
    require(pairs>=32,"BGT_PAIRED")
    require(data[54500,92500][11]==27499 and data[54500,72500][11]==27500 and
            data[54500,92500][-1]==0 and data[54500,72500][-1]==3,"BGT_DELIVERY")
    require(data[35000,2349][6]==data[35000,2350][6]+2 and
            data[35000,2350][6]==data[35000,2351][6],"BGT_MARGINAL")
    return counts


def check_source(item,raw):
    registry={s["id"]:s for s in load(BASE/"sources.json")}
    key=item["id"]
    require(key in SOURCES and item==registry[key] and
            raw["files"]["BGT/sources.json"]==PINS["sources.json"] and
            h((BASE/"sources.json").read_bytes())==PINS["sources.json"],"BGT_SOURCE")
    link={"BGT01":"12560603814440","BGT02":"12560603814858"}[key]
    require(item["url"]=="https://www.bitget.com/support/articles/"+link and
            re.fullmatch("[0-9a-f]{64}",item["raw_sha256"]) and item["bytes"]>0 and
            item["locator"] and item["hash_basis"] and len(item["paragraphs"])==2,"BGT_LINK")
    for f in item["paragraphs"]:
        require(f["bytes"]>0 and re.fullmatch("[0-9a-f]{64}",f["sha256"]) and
                h(f["summary"].encode())==f["summary_sha256"],"BGT_FACT")


def check_setup(raw,dom):
    files={"BGT/"+n:h((BASE/n).read_bytes()) for n in FILES}
    require(all(files["BGT/"+k]==val for k,val in PINS.items()),"BGT_PINS")
    require(set(raw)=={"family","fork","compiler","files","programs","source","setup","raw"} and
            raw["family"]=="BGT" and raw["fork"]==FORK and raw["files"]==files and
            raw["compiler"]=="node:interval-ledger/1" and raw["source"]==files["BGT/rules.json"] and
            raw["programs"]=={"BGT":files["BGT/run.cjs"]},"BGT_PROGRAM")
    require(dom["name"]=="Bgt" and dom["anchors"]==SOURCES and dom["observations"]==FIELDS and
            dom["entry"]=="BGT" and h(load(BASE/"proposal.json"))==LEAD,"BGT_BINDING")
    require(raw["setup"]==dict(historical=[5000,27500,2200,2200],eligiblePending=0,
            spot="2024-08-26T12:00:00Z",delivery="2024-08-26T16:00:00Z"),"BGT_TIMELINE")
    table=load(BASE/"rules.json")
    registry={s["id"]:s for s in load(C/"sources.json")}
    for key in SOURCES:
        check_source(registry[key],raw)
    require(table["schema"]=="bitget-dogs-inventory/1" and table["translation"]==[
        [key,f["locator"],f["summary"]] for key in SOURCES for f in registry[key]["paragraphs"]],
        "BGT_TRANSLATION")
    require(table["conditional"]==dict(a=18000,b=20000,s=2000,q=300,lo=17000,upper=[21000,27500],
            pendingBuy=2000,budgets=list(BUDGET),pathRadix=11000,rightsRadix=10000),"BGT_CONTRACT")


def vector_reference(source,raw,dom,pins):
    keys=["control/refs/BGT/"+n for n in FILES]
    require(all(pins[p]==raw["files"][p.removeprefix("control/refs/")] for p in keys),"BGT_LOCK")
    return dict(mode="VECTORS",source_digest=source,artifact_digest=h(raw["programs"]),
                fixture_digest=h([raw["setup"],raw["source"],PINS["known.json"]]),evm_fork=None,
                reference_entry=dom["entry"],build_lock=h([(p,pins[p]) for p in sorted(keys)]),
                vector_provenance=h([source,raw["files"],raw["programs"],raw["compiler"],pins["control/diff.py"]]))


def manifest(d):
    d["max_steps"]=7
    labels=("EARLY_COVER","LOCAL_ONLY","A_SHORT","B_SHORT")
    for row,name in zip(d["strata"],labels,strict=True):
        row["obligations"].append(name)
    for z in d["mutants"]:
        z["expected"]="STATE" if z["field"]=="status" else "AMOUNT"


def audit(job,meta,dom,raw,evidence,cert,spec):
    check_setup(raw,dom)
    require(job["id"]=="BGT-FLEX" and meta["root"]=="ROOT-BGT-MAP" and
            meta["formalizes"]=="BGT-MAP" and meta["lead_digest"]==LEAD and
            spec["entry"]=="Bgt.admissible" and spec["target"]=="Bgt.frontier" and
            spec["negation"]=="Bgt.failure" and spec["economic_endpoint"]["usability"]=="LEDGER_ONLY",
            "BGT_SCOPE")
    declared=load(C/"obligations.json")[job["id"]]
    names=set(declared["admit"])
    if job["meta"]["phase"]!="ADMIT":
        names.update(declared["final"])
    require(names<=set(cert["targets"]) and
            evidence["coverage"]==coverage(evidence["rows"],evidence["expected"]),"BGT_AUDIT")
