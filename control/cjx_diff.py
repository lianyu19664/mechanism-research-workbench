"""Independent affine payment model and raw ABI replay for CJX."""
from dataclasses import dataclass
import hashlib
import re
from pathlib import Path
from random import Random
from common import h, load

REF = Path(__file__).resolve().parent / "refs" / "cjx"
COMPILER = "c7effacf28b9d64495f81b75228fbf4266ac0ec87e8f1adc489ddd8a4dd06d89"
WITNESS_N = (0,1,1000,2500,2883,2884,2885,3000,5000,5999,6000,6001,10000)
FIELDS = ("preFinalRate","accountDue","reserves","firstGuard","firstPayment",
          "firstRemainingDebt","topUp","terminalWallet")

MUTATIONS = "NO_CHECKPOINT STATIC_RATE SIMPLE RECOUNT RESERVE STRICT PRINCIPAL_ONLY PARTIAL TOPUP CREDIT"
M, U, T = 10**18, 10**6, 100000
P, CASH, LIQUID, FUND = 1000000*U, 250000*U, 1100000*U, 200000*U
START, MID, MAX = 1, 400000, 2**256-1
A, B, C = 4097, 4098, 4099
TRANSFER = "Transfer(address,address,uint256)"
ACCRUE = "AccrueInterest(uint256,uint256,uint256,uint256)"
REPAY = "RepayBorrow(address,address,uint256,uint256,uint256)"
MINT = "Mint(address,uint256,uint256)"
BORROW = "Borrow(address,uint256,uint256,uint256)"
APPROVAL = "Approval(address,address,uint256)"
COMPTROLLER = "NewComptroller(address,address)"
IRM = "NewMarketInterestRateModel(address,address)"
FACTOR = "NewReserveFactor(uint256,uint256)"
PARAMS = "NewInterestParams(uint256,uint256,uint256,uint256)"

def require(ok, key):
    if not ok:
        raise ValueError("CJX_"+key)

def domain(n, m):
    require(type(n) is type(m) is int and 0 <= n <= 10000 and m in (0,1), "DOMAIN")

def count_buckets(rows):
    sizes = [0]*4
    for n,m in rows:
        domain(n,m)
        bucket = 0 if n <= 2884 else 1+m if n <= 6000 else 3
        sizes[bucket] += 1
    return sizes

def paired_inputs(rows):
    unique = list(dict.fromkeys(rows + [(n,1-m) for n,m in rows]))
    return unique, count_buckets(unique)

def generated(seed, dom):
    """Mandatory pairs remain a stable prefix across admissions and replays."""
    rng = Random(int(seed,16))
    anchors = [(n,m) for n in WITNESS_N for m in (0,1)]
    require(anchors == list(map(tuple,dom["witness"])), "WITNESS_SET")
    require(tuple(dom["observations"]) == FIELDS, "OBSERVATIONS")
    # Keep 16 actual paired times on the inside of each reversal endpoint,
    # plus seeded pairs in the interior and on both sides of the interval.
    times = (rng.sample(range(2885),16) + list(range(2885,2901))
             + rng.sample(range(2901,5985),16) + list(range(5985,6001))
             + rng.sample(range(6001,10001),16))
    rows, sizes = paired_inputs(anchors+[(n,m) for n in times for m in (0,1)])
    require(min(sizes)>=32 and sum(sizes)==len(rows), "GENERATION")
    return rows, sizes

def predict_checkpoint(pair, mut=""):
    n,m = pair
    domain(n,m)
    require(not mut or mut in MUTATIONS.split(),"UNKNOWN_MUTANT")
    if mut == "NO_CHECKPOINT":
        m = 0
    rate = 1 + m
    slope = 100 + 108*m
    if m and mut == "STATIC_RATE":
        slope, rate = 104, 1
    if m and mut == "SIMPLE":
        slope = 200
    d = 10400000 + slope*(n + int(mut=="RECOUNT"))
    reserve = 0 if mut == "RESERVE" else (d-10000000)//4
    wallet = 10000000 if mut == "PRINCIPAL_ONLY" else 11000000
    fail = d > wallet or (mut == "STRICT" and d == wallet)
    paid = d if not fail else (wallet if mut == "PARTIAL" else 0)
    gap = max(d-wallet,0)
    return [rate,d,reserve,int(fail),paid,d-paid,
            max(0,gap-int(mut == "TOPUP")), max(wallet-d,0)+(gap if mut == "CREDIT" else 0)]

def hexnum(x):
    require(type(x) is str and re.fullmatch("0x[0-9a-f]{40}",x), "ADDRESS")
    return int(x,16)

def data(*numbers):
    return "0x"+"".join(f"{n:064x}" for n in numbers)

def word(buf):
    require(type(buf) is str and re.fullmatch("0x[0-9a-f]{64}",buf), "WORD")
    return int(buf,16)

@dataclass(frozen=True)
class Book:
    debt: int
    reserves: int
    index: int
    wallet: int
    cash: int
    outside: int

INITIAL = Book(P,0,M,LIQUID,CASH,FUND)
MIDDLE = Book(1040000*U,10000*U,104*M//100,LIQUID,CASH,FUND)

class Trace:
    def __init__(self, entries, ctx):
        self.ptr, self.ops = 0, entries
        self.token, self.market, self.irm, self.selectors, self.topics = ctx

    def end(self):
        require(self.ptr == len(self.ops), "EXTRA_OPERATION")

    def op(self, dest, t, name, args=(), who=C, ok=True):
        require(self.ptr < len(self.ops), "MISSING_OPERATION")
        op = self.ops[self.ptr]
        self.ptr += 1
        require(hexnum(op["to"]) == dest and hexnum(op["who"]) == who and op["t"] == t, "ROUTE")
        require(type(op["t"]) is int and op["ok"] is ok and op["action"] == name, "ACTION")
        require(type(op["gas"]) is str and op["gas"].isdecimal() and
                0 < int(op["gas"]) <= 18000000, "GAS")
        require(type(op["logs"]) is list, "LOG_TYPE")
        require(op["data"] == self.selectors[name]+data(*args)[2:], "CALLDATA")
        return op

    def read(self, dest, t, name, *args):
        op = self.op(dest,t,name,args)
        require(not op["logs"], "READ_LOG")
        return word(op["ret"])

    def event(self, raw, addr, sig, fields, indexed=()):
        emitter, tags, body = raw
        require(hexnum(emitter) == addr and body == data(*fields), "EVENT_BODY")
        require(tags == [self.topics[sig]]+[data(a) for a in indexed], "EVENT_INDEX")

    def transfer_event(self, raw, sender, receiver, amount):
        self.event(raw,self.token,TRANSFER,(amount,),(sender,receiver))

    def ledger(self, t):
        token, ct = self.token, self.market
        account = self.read(ct,t,"borrowBalanceStored(address)",B)
        total = self.read(ct,t,"totalBorrows()")
        reserve = self.read(ct,t,"totalReserves()")
        index = self.read(ct,t,"borrowIndex()")
        block = self.read(ct,t,"accrualBlockNumber()")
        wallet = self.read(token,t,"balanceOf(address)",B)
        cash = self.read(token,t,"balanceOf(address)",ct)
        view = self.read(ct,t,"getCash()")
        outside = self.read(token,t,"balanceOf(address)",C)
        allowed = self.read(token,t,"allowance(address,address)",B,ct)
        require(total == account and block == START+t and allowed == MAX, "POSITION")
        require(account == 0 or account*M == index*P, "INDEX")
        require(cash == view and cash+wallet+outside == 1550000*U, "ASSET")
        return Book(account,reserve,index,wallet,cash,outside)

    def accrue(self, t, before, elapsed, rate):
        op = self.op(self.market,t,"accrueInterest()")
        require(word(op["ret"]) == 0 and len(op["logs"]) == int(elapsed>0), "ACCRUE")
        if not elapsed:
            return before
        interest = before.debt*rate*elapsed//M
        index = before.index + before.index*rate*elapsed//M
        after = Book(before.debt+interest,before.reserves+interest//4,index,
                     before.wallet,before.cash,before.outside)
        self.event(op["logs"][0],self.market,ACCRUE,(before.cash,interest,index,after.debt))
        return after

    def repay(self, t, before):
        ok = before.wallet >= before.debt
        op = self.op(self.market,t,"repayBorrow(uint256)",(MAX,),B,ok)
        if ok:
            require(word(op["ret"]) == 0 and len(op["logs"]) == 2, "REPAY")
            self.transfer_event(op["logs"][0],B,self.market,before.debt)
            self.event(op["logs"][1],self.market,REPAY,(B,B,before.debt,0,0))
            expected = Book(0,before.reserves,before.index,before.wallet-before.debt,
                            before.cash+before.debt,before.outside)
        else:
            marker = "0x08c379a0"+data(32,6)[2:]+b"BUDGET".hex().ljust(64,"0")
            require(op["ret"] == marker and not op["logs"], "BUDGET_REVERT")
            expected = before
        actual = self.ledger(t)
        require(actual == expected, "REPAYMENT_STATE")
        return actual, ok

    def fund(self, t, before, amount):
        require(0 < amount <= before.outside, "FUND_AMOUNT")
        op = self.op(self.token,t,"transfer(address,uint256)",(B,amount),C)
        require(word(op["ret"]) == 1 and len(op["logs"]) == 1, "FUND_TRANSACTION")
        self.transfer_event(op["logs"][0], C,B,amount)
        return Book(before.debt,before.reserves,before.index,
                    before.wallet+amount,before.cash,before.outside-amount)

def check_assets(raw, dom, catalog):
    """Bind all compiled source units to both the frozen catalog and raw build."""
    manifest = load(REF/"sources.json")
    anchors = {a["source_id"]:a for a in load(REF/"anchors.json")}
    ids = {f"CJX{i:02}" for i in range(1,12)}
    require({z["id"] for z in manifest} == set(dom["anchors"]) == set(anchors) == ids and
            len(manifest) == len(dom["anchors"]) == 11, "SOURCES")
    require(dom["anchors"][0] == "CJX02" and dom["entry"]=="CErc20Immutable", "ENTRY")
    expected = {}
    for item in manifest:
        key, name = item["id"], item["filename"]
        require(re.fullmatch(r"[a-zA-Z0-9]+[.]sol",name) and name not in expected, "SOURCE_NAME")
        body = (REF/"upstream"/name).read_bytes()
        require(all(item[k]==catalog[key][k] for k in ("id","url","locator","bytes","raw_sha256")),
                "CATALOG_PIN")
        require(item["url"].endswith("/contracts/"+name) and len(body)==item["bytes"] and
                h(body)==item["raw_sha256"], "SOURCE_BODY")
        require(anchors[key]==dict(source_id=key,uri=item["url"],version=dom["versions"],
                                    locator=item["locator"],raw_sha256=h(body),kind="CODE"), "ANCHOR")
        expected[name] = h(body)
    for filename in ("abi.json","anchors.json","solc-lock.json","cjx_ref.cjs","stage-solc.sh","sources.json"):
        expected[filename] = h((REF/filename).read_bytes())
    expected["package-lock.json"] = h((REF.parent/"package-lock.json").read_bytes())
    expected["solc-linux-amd64"] = COMPILER
    require(load(REF/"solc-lock.json")["sha256"] == COMPILER and
            expected == raw["files"] and raw["source"] == h((REF/"CJX.sol").read_bytes()), "BUILD_INPUTS")

def check_cjx_setup(raw):
    require(raw["fork"] == "shanghai" and "0.8.10+commit.fc410830" in raw["compiler"],"FORK")
    ops = raw["setup"]
    names = ["CjxCash","CjxPolicy","JumpRateModel","CErc20Immutable"]
    require(len(ops) == 28 and set(raw["programs"]) == set(names), "SETUP")
    require(raw["files"]["solc-linux-amd64"] == COMPILER, "COMPILER")
    for op,name in zip(ops[:4],names,strict=True):
        require(op["to"] == "CREATE" and op["action"] == "CREATE "+name and
                op["ok"] is True and hexnum(op["who"]) == C and op["t"] == 0 and
                type(op["gas"]) is str and op["gas"].isdecimal() and
                0 < int(op["gas"]) <= 18000000, "DEPLOY")
    token,policy,irm,ct = (hexnum(z["created"]) for z in ops[:4])
    require(len({token,policy,irm,ct,A,B,C}) == 7, "DISTINCT_ROLES")
    selectors, topics = raw["selectors"], raw["topics"]
    require(len(selectors) == len(set(selectors.values())) == 22 and
            all(re.fullmatch("0x[0-9a-f]{8}",v) for v in selectors.values()), "SELECTORS")
    require({"selectors":selectors,"topics":topics} == load(REF/"abi.json"), "ABI_PIN")
    require(set(topics) == {TRANSFER,ACCRUE,REPAY,MINT,BORROW,APPROVAL,COMPTROLLER,IRM,FACTOR,PARAMS} and
            all(re.fullmatch("0x[0-9a-f]{64}",v) for v in topics.values()),"TOPICS")
    ctx = (token,ct,irm,selectors,topics)
    s = Trace(ops[4:],ctx)
    require(ops[0]["data"].endswith(data(A,B)[2:]) and ops[1]["data"].endswith(data(A,B)[2:]), "ACTORS")
    params = data(42048000000000000,210240000000000000,16819200000000000000,8*M//10)
    require(ops[2]["data"].endswith(params[2:]), "MODEL_ARGUMENTS")
    def dynamic(value):
        return data(len(value))[2:]+value.hex().ljust(64,"0")
    market_args = data(token,policy,irm,M,256,320,6,C)[2:]+dynamic(b"Checkpoint Cash")+dynamic(b"cCJX")
    suffixes = [data(A,B)[2:],data(A,B)[2:],params[2:],market_args]
    for z,name,suffix in zip(ops[:4],names,suffixes,strict=True):
        require(z["data"].endswith(suffix), "CONSTRUCTOR_INPUT")
        info = raw["programs"][name]
        init = bytes.fromhex(z["data"][2:-len(suffix)])
        runtime = bytes.fromhex(z["ret"][2:])
        require(0 < len(runtime) <= 24576 and len(init) > 0, "CODE_SIZE")
        require(hashlib.sha256(init).hexdigest() == info["init"] and
                hashlib.sha256(runtime).hexdigest() == info["deployed"], "PROGRAM")
        if name != "CjxPolicy":
            require(info["deployed"] == info["runtime"],"RUNTIME")
    require([len(z["logs"]) for z in ops[:4]] == [3,0,1,2],"DEPLOY_EVENTS")
    s.event(ops[2]["logs"][0],irm,PARAMS,(20000000000,10**11,8*10**12,8*M//10))
    s.event(ops[3]["logs"][0],ct,COMPTROLLER,(0,policy))
    s.event(ops[3]["logs"][1],ct,IRM,(0,irm))
    for i,(who,val) in enumerate(((A,1250000*U),(B,100000*U),(C,FUND))):
        s.transfer_event(ops[0]["logs"][i],0,who,val)
    factor = s.op(ct,0,"_setReserveFactor(uint256)",(M//4,))
    supply = s.op(token,0,"approve(address,uint256)",(ct,1250000*U),A)
    mint = s.op(ct,0,"mint(uint256)",(1250000*U,),A)
    borrow = s.op(ct,0,"borrow(uint256)",(P,),B)
    approval = s.op(token,0,"approve(address,uint256)",(ct,MAX),B)
    require([word(x["ret"]) for x in (factor,supply,mint,borrow,approval)] == [0,1,0,0,1], "SETUP_RESULT")
    require([len(z["logs"]) for z in (factor,supply,mint,borrow,approval)]==[1,1,3,2,1], "INITIAL_LOGS")
    s.event(factor["logs"][0],ct,FACTOR,(0,M//4))
    s.event(supply["logs"][0],token,APPROVAL,(1250000*U,),(A,ct))
    s.event(approval["logs"][0],token,APPROVAL,(MAX,),(B,ct))
    s.transfer_event(mint["logs"][0],A,ct,1250000*U)
    s.event(mint["logs"][1],ct,MINT,(A,1250000*U,1250000*U))
    s.event(mint["logs"][2],ct,TRANSFER,(1250000*U,),(ct,A))
    s.transfer_event(borrow["logs"][0],ct,B,P)
    s.event(borrow["logs"][1],ct,BORROW,(B,P,P,P))
    for address,name,args,value in (
            (irm,"baseRatePerBlock()",(),20000000000),(irm,"multiplierPerBlock()",(),10**11),
            (irm,"jumpMultiplierPerBlock()",(),8*10**12),(irm,"kink()",(),8*M//10),
            (ct,"reserveFactorMantissa()",(),M//4),(ct,"borrowRatePerBlock()",(),10**11),
            (ct,"balanceOf(address)",(A,),1250000*U),(token,"balanceOf(address)",(A,),0),
            (token,"totalSupply()",(),1550000*U)):
        require(s.read(address,0,name,*args) == value,"PARAMETERS")
    require(s.ledger(0) == INITIAL, "START")
    s.end()
    return ctx

def check_checkpoint(pair, row, ctx):
    n,m = pair
    domain(n,m)
    require(type(row["row"]) is list and all(type(k) is int for k in row["row"])
            and row["row"] == pair, "INPUT_BINDING")
    require(type(row["result"]) is list and len(row["result"])==8 and
            all(type(v) is int and 0 <= v < 2**53 for v in row["result"]), "OUTPUT_TYPE")
    t = MID+100*n
    s = Trace(row["log"],ctx)
    start = INITIAL
    if m:
        changed = s.accrue(MID,INITIAL,MID,10**11)
        start = s.ledger(MID)
        require(changed == start == MIDDLE, "CHECKPOINT")
    rate = s.read(s.market,t,"borrowRatePerBlock()")
    util = start.debt*M//(start.cash+start.debt-start.reserves)
    require(util == [8*M//10,13*M//16][m], "UTILIZATION")
    require(rate == (1+m)*10**11 and rate <= 5*10**12, "JUMP")
    terminal = s.accrue(t,start,t-MID*m,rate)
    s.accrue(t,terminal,0,rate)
    before = s.ledger(t)
    require(before == terminal, "TERMINAL")
    first,success = s.repay(t,before)
    last = first
    if not success:
        gap = before.debt-before.wallet
        near = s.fund(t,first,gap-1)
        require(near.wallet == near.debt-1, "ONE_LESS")
        still,ok = s.repay(t,near)
        require(not ok and still == near, "SECOND_REVERT")
        exact = s.fund(t,still,1)
        last,ok = s.repay(t,exact)
        require(ok and last.wallet == 0, "EXACT")
    s.end()
    require(last.debt == 0 and last.cash == CASH+before.debt, "PAID")
    amounts = [before.debt,before.reserves,before.wallet-first.wallet,first.debt,
               before.outside-last.outside,last.wallet]
    require(all(x >= 0 and x%T == 0 for x in amounts), "GRID")
    result = [rate//10**11]+[x//T for x in amounts]
    result.insert(3,int(not success))
    require(result == row["result"] and len(row["log"]) == 24+11*m+24*int(not success), "PROJECTION")
    require(success == (n <= (2884 if m else 6000)), "DEADLINE")

def coverage(rows, outputs):
    """Classify observed first attempts separately from the input plan."""
    values = dict(zip(map(tuple,rows),outputs,strict=True))
    require(len(values)==len(rows), "DUPLICATE_ROW")
    sizes = [0]*4
    times = {n for n,m in values}
    require(set(WITNESS_N).issubset(times) and set(range(2885,2901)).issubset(times) and
            set(range(5985,6001)).issubset(times), "EDGES")
    for n in times:
        require((n,0) in values and (n,1) in values, "UNPAIRED")
        single, checkpoint = values[(n,0)], values[(n,1)]
        require(checkpoint[1]-single[1] == 108*n, "PAIR_SPREAD")
        require(checkpoint[2]-single[2] == 27*n, "PAIR_RESERVE")
        require(max(single[6],checkpoint[6]) == max(0,208*n-600000), "PAIR_CAPITAL")
        first = (single[3],checkpoint[3])
        if first == (0,0):
            require(n<=2884 and single[6]==checkpoint[6]==0, "BOTH_PAID")
            sizes[0] += 2
        elif first == (0,1):
            require(2885<=n<=6000 and single[4]==single[1] and single[6]==0 and
                    checkpoint[4]==0 and checkpoint[5]==checkpoint[1] and
                    checkpoint[6]>0, "REVERSAL")
            sizes[1] += 1
            sizes[2] += 1
        else:
            require(first==(1,1) and 6001<=n<=10000 and
                    checkpoint[6]>single[6]>0 and single[7]==checkpoint[7]==0, "BOTH_FUNDED")
            sizes[3] += 2
    require(min(sizes)>=32 and sum(sizes)==len(rows),"COVERAGE")
    require(values[2884,1][7]==128 and values[2885,1][6]==80 and values[6000,0][7]==0
            and values[6000,1][6]==648000 and values[6001,0][6]==100
            and values[10000,1][6]==1480000, "CAPITAL_EDGES")
    return sizes

# Besides global first-difference mutation detection, demand a specified
# economically relevant disagreement at each pinned adversarial replay.
TRIGGERS = {
    "NO_CHECKPOINT": ((6000,1),3),
    "STATIC_RATE": ((3000,1),3),
    "SIMPLE": ((2885,1),3),
    "RECOUNT": ((2884,1),3),
    "RESERVE": ((10000,1),2),
    "STRICT": ((6000,0),3),
    "PRINCIPAL_ONLY": ((0,0),3),
    "PARTIAL": ((6001,0),4),
    "TOPUP": ((6000,1),6),
    "CREDIT": ((10000,1),7)
}

def check_triggers(rows, outputs):
    values = dict(zip(map(tuple,rows),outputs,strict=True))
    require(list(TRIGGERS)==MUTATIONS.split(), "MUTANT_SET")
    for mutation, (pair, col) in TRIGGERS.items():
        require(pair in values and values[pair][col]!=predict_checkpoint(pair, mutation)[col],
                "TRIGGER_"+mutation)
