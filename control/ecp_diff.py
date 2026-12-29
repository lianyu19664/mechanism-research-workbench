"""Electra balance projection and source bindings for the remote controller.

Every sampled w includes both extreme distributions. All amounts in the raw
trace are Gwei unless the field explicitly belongs to the four-column result.
"""
import random
import re
from common import C, h, load

BASE = C / "refs" / "ECP"
MUTANTS = "POOL SWAP NOMINAL TWO ACTIVE ROUND CAP HYSTERESIS MIDPOINT"
MUTATION_TYPES = {"SWAP": "ORDER", "MIDPOINT": "TIME", "HYSTERESIS": "STATE"}
EPOCH = 1_000_000
ETH = 10**9
STEP = 100_000
FIELDS = ["lowAfter", "highAfter", "portfolioAfter", "actualDebit"]
ANCHORS = ["ECP01", "ECP02", "ECP03", "ECP04", "ECP05"]
WITNESS = [(200,0), (9921,2500), (9922,0), (9922,2496), (9922,2497),
           (9922,2500), (9975,0), (9976,0), (9990,0), (9990,320),
           (9990,321), (9990,1242), (9990,1243), (9990,2500), (9999,2500),
           (10000,0), (10000,1562), (10000,1563), (10000,2500), (11000,2500)]

def require(condition, key):
    if not condition:
        raise ValueError("ECP_" + key)

def domain(w, x):
    require(type(w) is int and type(x) is int and 200 <= w <= 11000 and 0 <= x <= 2500, "DOMAIN")

def sample(r, g):
    if g == 0:
        return r.randint(200, 9921), r.randint(0, 2500)
    if g == 1:
        w = r.randint(9922, 9999)
        return w, 32*(10000-w) + r.choice((-1, 0, 1))
    if g == 2:
        w = r.randint(9976, 9999)
        return w, 1563 - 32*(10000-w) + r.choice((-1, 0, 1))
    return r.randint(10000, 11000), r.randint(0, 2500)

def generated(seed, binding):
    require([tuple(v) for v in binding["witness"]] == WITNESS, "WITNESS")
    r = random.Random(int(seed, 16))
    groups = [set() for _ in range(4)]
    for g, group in enumerate(groups):
        for _ in range(15000):
            pair = sample(r, g)
            domain(*pair)
            if all(pair not in other for other in groups):
                group.add(pair)
            if len(group) == 32:
                break
        require(len(group) == 32, "GENERATION")
    return WITNESS + [pair for group in groups for pair in sorted(group)], list(map(len, groups))

def paired(pairs):
    # Called after all prior seeds and the candidate's extra inputs are included.
    return [(w,k) for w,_ in pairs for k in (0,2500)]

def predict(pair, mut=""):
    """Algebraic projection. Mutations are alternative grid-level rules."""
    w, x = pair
    domain(w, x)
    require(not mut or mut in MUTANTS.split(), "MUTANT")
    paid = min(32*w, 320000)
    if mut == "CAP":
        paid = 32*w
    elif mut == "TWO":
        paid = min((64*w)//3, 320000)
    elif mut == "MIDPOINT":
        paid = 0
    elif mut == "ACTIVE":
        paid = min(32*w*600000//602048, 320000)
    elif mut == "ROUND":
        paid -= paid % 10000
    residue = 320000 - paid
    a, b = max(0, residue-x), max(0, residue+x)
    portfolio = 64*max(0, residue) + 32*max(0, x-abs(residue))
    if mut == "HYSTERESIS" and x == 2500:
        a = max(0, 320000-x-paid*31//32)
        portfolio = 32*(a+b)
    elif mut == "SWAP":
        a, b = b, a
    elif mut == "POOL":
        portfolio = 64*max(0, residue)
    debit = 64*paid if mut == "NOMINAL" else 20480000-portfolio
    return [a, b, portfolio, debit]

def check_source(item, raw):
    name = item["filename"]
    require(name in {"ECP01.md","ECP02.md","ECP03.yaml","ECP04.yaml","ECP05.yaml"}
            and name.split(".")[0] == item["id"], "SOURCE_NAME")
    data = (BASE / "upstream" / name).read_bytes()
    require(len(data) == item["bytes"] and h(data) == item["raw_sha256"] == raw["files"][name],
            "SOURCE_BODY")

def check_setup(raw, binding):
    version = re.fullmatch(r"CPython 3\.([0-9]+)\.[0-9]+", raw["compiler"])
    require(raw["fork"] == "electra" and version and int(version.group(1)) >= 10, "FORK")
    require(binding["entry"] == "process_slashings" and binding["anchors"] == ANCHORS
            and binding["observations"] == FIELDS and binding["name"] == "Electra", "BINDING")
    require(raw["setup"] == {
        "activeEth":[[292,2048],[1,1984]], "probe":[31*ETH,32*ETH],
        "preset":{"HYSTERESIS_QUOTIENT":4, "HYSTERESIS_DOWNWARD_MULTIPLIER":1,
                  "HYSTERESIS_UPWARD_MULTIPLIER":5, "EFFECTIVE_BALANCE_INCREMENT":ETH,
                  "SLOTS_PER_EPOCH":32, "EPOCHS_PER_SLASHINGS_VECTOR":8192,
                  "PROPORTIONAL_SLASHING_MULTIPLIER_BELLATRIX":3,
                  "MIN_ACTIVATION_BALANCE":32*ETH, "MAX_EFFECTIVE_BALANCE_ELECTRA":2048*ETH}
    }, "SETUP")
    lock = load(BASE / "lock.json")
    require(lock["sources_sha256"] == h((BASE/"sources.json").read_bytes()) and
            lock["entry"] == binding["entry"] and lock["version"] == binding["versions"] and
            lock["mode"] == "VECTORS" and lock["fork"] == raw["fork"], "LOCK")
    require(h((BASE/"ecp_ref.py").read_bytes()) == raw["source"] == lock["runner_sha256"], "RUNNER")
    sources = load(BASE / "sources.json")
    catalog = {item["id"]:item for item in load(C / "sources.json")}
    require([catalog[n] for n in ANCHORS] == sources, "SOURCE_METADATA")
    require(set(raw["files"]) == {item["filename"] for item in sources}, "FILES")
    for item in sources:
        check_source(item, raw)
    require(len(lock["regions"]) == 12 and set(raw["programs"]) == set(lock["regions"]), "PROGRAMS")
    for key, (name, start, stop, digest) in lock["regions"].items():
        require(name in {"ECP01.md","ECP02.md"} and 0 < start <= stop, "REGION")
        lines = (BASE/"upstream"/name).read_bytes().splitlines(keepends=True)
        part = b"".join(lines[start-1:stop])
        require(part.startswith(("def "+key+"(").encode()) and h(part) == digest == raw["programs"][key],
                "PROGRAM_PIN")

def account_layout(groups, marked, tail, amounts):
    """Expand compressed successive account runs into the state the rule reads."""
    actual = []
    for size, flag, activated, exit_at, withdraw_at, effective, balance, prefix in groups:
        require(type(size) is int and 1 <= size <= 500 and type(flag) is bool, "RUN")
        require(type(activated) is int and type(effective) is int and type(balance) is int, "FIELDS")
        actual.extend([(flag, activated, exit_at, withdraw_at, effective, balance, prefix)] * size)
    end = str(EPOCH-1024)
    never = str(2**64-1)
    expected = [(marked,1,end,str(EPOCH+4096),32*ETH,b,"02") for b in tail]
    expected += [(True,1,end,str(EPOCH+4094),n*ETH,n*ETH,"02") for n in amounts]
    expected += [(False,1,never,never,n*ETH,n*ETH,"02") for n in [2048]*292 + [1984]]
    require(actual == expected, "LEDGER_LAYOUT")

def check_reference(pair, row):
    w, x = pair
    domain(w, x)
    require(row["row"] == pair and row["active"] == 600000*ETH, "ACTIVE")
    amounts = row["others"]
    require(all(type(b) is int and 32 <= b <= 2048 for b in amounts), "OUTSIDE")
    count = (20*w-2049)//2048 + 1
    quotient, rem = divmod(20*w-2048, count)
    require(amounts == [quotient+1]*rem + [quotient]*(count-rem) and
            sum(amounts) + 2048 == 20*w, "WINDOW_TOTAL")
    require(row["window"] == sorted([[(EPOCH-4096)%8192, 2048*ETH],
                                     [(EPOCH-4098)%8192, sum(amounts)*ETH]]), "WINDOW_COHORTS")
    require(row["withdrawable"] == [EPOCH+4096]*64 and row["effective"] == [32*ETH]*64, "ELIGIBILITY")
    original = [32*ETH-x*STEP]*32 + [32*ETH+x*STEP]*32
    account_layout(row["groupsBefore"], True, original, amounts)
    logs = row["log"]
    require(len(logs) == 4, "LENGTH")
    for i, (offset, marked) in enumerate(((-1,True),(1,True),(0,False),(0,True))):
        op = logs[i]
        require(op["epoch"] == EPOCH+offset and op["marked"] is marked, "MIDPOINT")
        require(op["slot"] == 32*op["epoch"]+31 and op["returned"] is None, "CALL")
        require(op["otherAfter"] == (600000+sum(amounts))*ETH, "OTHER_BALANCES")
        if i < 3:
            require(op["calls"] == [] and op["totalAfter"] == 2048*ETH, "CONTROL")
            account_layout(op["groupsAfter"], marked, original, amounts)
    op = logs[-1]
    require(len(op["calls"]) == 64, "COUNT")
    ends, debit = [], 0
    for i, rec in enumerate(op["calls"]):
        idx, before, amount, after = rec
        require(all(type(n) is int and 0 <= n < 2**64 for n in rec), "UINT")
        require(idx == i and before == original[i], "ACCOUNT")
        require(amount == 32*STEP*min(10000,w), "NOMINAL")
        require(before == after + min(before,amount) and after % STEP == 0, "DEBIT")
        debit += before-after
        ends.append(after)
    account_layout(op["groupsAfter"], True, ends, amounts)
    require(len(set(ends[:32])) == len(set(ends[32:])) == 1, "GROUPS")
    require(op["totalAfter"] == sum(ends) == 2048*ETH-debit, "CONSERVATION")
    projected = [ends[0]//STEP, ends[-1]//STEP, sum(ends)//STEP, debit//STEP]
    require(row["result"] == projected and all(type(z) is int for z in row["result"]), "PROJECTION")
    baseline = 64*max(0,320000-32*w)
    require(baseline <= projected[2] <= baseline+80000, "SHARP")
    require((projected[2] != baseline) == (x > max(0,320000-32*w)), "SPLIT")
    require((projected[2] >= 50000) == (w <= 9975 or x+max(0,320000-32*w) >= 1563), "COVER")

def coverage(rows, outputs):
    values = dict(zip(map(tuple,rows),outputs,strict=True))
    require(len(values) == len(rows) and list(values)[:len(WITNESS)] == WITNESS, "ROW_ORDER")
    groups = [0] * 4
    for (w,x), actual in values.items():
        low, high = values[(w,0)], values[(w,2500)]
        require(low[2] <= actual[2] <= high[2] <= low[2]+80000, "PAIRED_BOUND")
        require(actual[2]-low[2] == 32*max(0,x-max(0,320000-32*w)), "PAIRED_EXCESS")
        require(actual[2]-low[2] == low[3]-actual[3], "PAIRED_DEBIT")
        require((low[2] >= 50000) == (w <= 9975), "GUARANTEE")
        # Count unique observed rows. Extra pairs outside the bands remain checked.
        r = 32*(10000-w)
        if w <= 9921 and actual[0] > 0 and actual[2] == low[2]:
            groups[0] += 1
        elif 9922 <= w <= 9999 and abs(x-r) <= 1 and actual[0] == max(0,r-x):
            groups[1] += 1
        elif 9976 <= w <= 9999 and abs(x+r-1563) <= 1 and actual[2] == 32*(r+x):
            groups[2] += 1
        elif w >= 10000 and actual[:3] == [0,x,32*x]:
            groups[3] += 1
    require(min(groups) >= 32, "OBSERVED_COVERAGE")
    for key, total in [((9922,2496),159744), ((9922,2497),159776),
                       ((9975,0),51200), ((9976,0),49152),
                       ((9990,0),20480), ((9990,2500),90240),
                       ((9990,1242),49984), ((9990,1243),50016),
                       ((10000,0),0), ((10000,2500),80000), ((11000,2500),80000)]:
        require(values[key][2] == total, "MANDATORY_THRESHOLD")
    return groups

def vector_reference(source, raw, binding, pins):
    # Bind the generation procedure here. Each actual run also binds its exact
    # input sequence and reference outputs in the controller's run/2 report.
    lock = pins["control/refs/ECP/lock.json"]
    provenance = h([source, raw["files"], raw["programs"], raw["source"], lock,
                    pins["control/ecp_diff.py"], pins["control/diff.py"]])
    return dict(mode="VECTORS", source_digest=source, artifact_digest=h(raw["programs"]),
                build_lock=lock, fixture_digest=h(raw["setup"]), evm_fork=None,
                reference_entry=binding["entry"], vector_provenance=provenance)

def manifest(diff):
    # Four calls and 64 nested debit operations. REVERT is the controller's
    # standard control slot, bound to a no-debit check by audit.py.
    diff["max_steps"] = 68
    bands = ("NO_CLIP", "FIRST_ZERO", "FIVE_ETH", "SATURATION")
    for row, band in zip(diff["strata"], bands, strict=True):
        row["obligations"].append(band)
    for row in diff["mutants"]:
        row["expected"] = MUTATION_TYPES.get(row["id"], "AMOUNT")
