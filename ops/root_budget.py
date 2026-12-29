"""Finite phase-two controller preflight. Only the injected rank read is used.

Call prepare() before Queue.run(). No dispatcher, remote writes or credentials.
Use allocate() for an ephemeral preview. Never persist its direction key.
"""
from collections import Counter, defaultdict
from copy import deepcopy
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile
import time

if __package__:
    from .planner import ACTIVE, CPU, FOLLOW_TOKENS, GOALS, ROOT_TIME, TTL, envelope, legal_cost, plan, queue_bodies, unique
else:
    from planner import ACTIVE, CPU, FOLLOW_TOKENS, GOALS, ROOT_TIME, TTL, envelope, legal_cost, plan, queue_bodies, unique

RESEARCH = {"ADMIT", *GOALS}
FILES = {"Model.lean", "Admission.lean", "Proof.lean", "vectors.json", "audits.json", "proposal.json"}
MAX_ADDITIONS, MAX_DEPTH, MAX_BRANCHING = 24, 5, 4   # policy.json and design/01
SCHEMA = "root-budget/1"


def measure(folder, allowance):
    """One complete six-file submission, including the proof in both phases."""
    files = {p.name: p for p in Path(folder).iterdir()}
    if files.keys() != FILES or any(p.is_symlink() or not p.is_file() for p in files.values()):
        raise ValueError("need exactly six submission files")
    sizes = [p.stat().st_size for p in files.values()]
    if not all(0 < n <= 64000 for n in sizes):
        raise ValueError("invalid submission size")
    total = sum(sizes)
    return dict(submission_bytes=total, allowance=allowance, token_ceiling=envelope(total, allowance))


def _prices(current, old, catalog):
    book = deepcopy(old)
    for c, quote in current.items():
        if c not in catalog or not isinstance(quote, dict) or not quote:
            raise ValueError("unknown or unpriced claim " + c)
        for phase, values in quote.items():
            if phase not in ("ADMIT", catalog[c].get("goal")):
                raise ValueError("undeclared phase " + c)
            # A scalar protects both attempts. A one-element array opts out of repair.
            values = values if isinstance(values, list) else [values, values]
            if len(values) not in (1, 2) or not all(map(legal_cost, values)):
                raise ValueError("invalid attempt quote " + c)
            prior = book.setdefault(c, {}).get(phase)
            if prior and len(prior) != len(values):
                raise ValueError("cannot change committed attempt count " + c)
            book[c][phase] = list(values)
    return book


def _ranking(control, baseline, consumed, queue, catalog, interval, last):
    status, r = control("rank", {})
    if status != 200:
        raise RuntimeError("rank unavailable " + str(status))
    joining = r.get("active", interval)
    if type(joining) is not bool or joining != interval:
        raise ValueError("rank activity changed, refresh snapshot")
    if (r.get("baseline") != baseline or type(r.get("wave")) is not int or r["wave"]<=0 or
            r["wave"] < consumed or r["wave"] == consumed and not joining or
            not isinstance(r.get("key"),str) or not re.fullmatch("[0-9a-f]{64}", r["key"])):
        raise ValueError("stale or unbound rank")
    fingerprint = hashlib.sha256(r["key"].encode("ascii")).hexdigest()
    if joining and last and r["wave"]==last["wave"] and fingerprint!=last["fingerprint"]:
        raise ValueError("changed active rank key")
    by_claim = unique(r["ranked"], "claim")
    order, weights = [], {}
    for c, row in by_claim.items():
        spec, q = catalog.get(c, {}), queue.get(c, {})
        root, points, bps, score = (row[k] for k in ("root", "rank", "weight_bps", "score"))
        if (spec.get("live") is not True or spec["root"] != root or q.get("state") != "QUEUED" or
                q["phase"] != row["phase"] or q["phase"] not in ("ADMIT", spec["goal"]) or
                not all(type(v) is int for v in (bps, score, points)) or q["rank"] != points or
                not 7000 <= bps <= 13000 or weights.setdefault(root, bps) != bps or
                not 0 <= score < 2**53 or points*bps != score):
            raise ValueError("rank disagrees with snapshot " + c)
        order.append((-score, c))
    if order != sorted(order):
        raise ValueError("rank order")
    details = {c:dict(position=i,**{k:row[k] for k in ("rank","weight_bps","score")})
               for i,(c,row) in enumerate(by_claim.items(),1)}
    return r["wave"], r["key"], details, dict(wave=r["wave"],fingerprint=fingerprint)


def _validate(state, previous, denied, nodes, budgets, queue):
    """Reconcile actual charges, including closed leases removed from tracking on install."""
    baseline = state["baseline"]
    same = not previous or previous["baseline"] == baseline
    counts = state.get("counts", {})
    for name in ("nodes", "queue", "budgets", "links", "proofs"):
        if name in counts and counts[name] != len(state[name]):
            raise ValueError("truncated " + name)
    if nodes.keys() != queue.keys():
        raise ValueError("incomplete queue")
    n_runs = counts.get("runs")
    full = n_runs == len(state["runs"]) or (n_runs is None and len(state["runs"]) < 45)
    if n_runs is not None and n_runs < len(state["runs"]):
        raise ValueError("bad run count")
    node_counts = Counter(n["root"] for n in nodes.values())
    active, history = {}, defaultdict(list)
    held, hold_cpu, paid, busy = Counter(), Counter(), Counter(), 0
    for t in state["tracking"]:
        c = t["claim"]
        root = nodes[c]["root"]
        if (t["cap"] != CPU or not legal_cost(t["charge"]) or type(t["attempt"]) is not int or
                t["attempt"] not in (1, 2) or t["baseline"] != baseline):
            raise ValueError("tracking mismatch " + c)
        if t["variant"] == "NORMAL" and t["phase"] in RESEARCH:
            history[c, t["phase"]].append(t)
        if t["state"] in ACTIVE:
            busy += 1
            if t["finished"] is not None:
                raise ValueError("closed active lease " + c)
            held[root] += t["charge"]
            hold_cpu[root] += t["cap"]
            if t["variant"] == "NORMAL":
                if c in active or queue[c]["state"] != "LEASED" or queue[c]["phase"] != t["phase"]:
                    raise ValueError("lease mismatch " + c)
                active[c] = t
        elif t["state"] in ("FAILED", "EXPIRED", "CERTIFIED", "CONFLICT") and type(t["finished"]) is int:
            paid[root] += t["charge"]
        else:
            raise ValueError("incomplete tracking " + c)
    if counts.get("busy", busy) != busy or {c for c,q in queue.items() if q["state"] == "LEASED"} != active.keys():
        raise ValueError("unidentified lease")
    for (c, _), rows in history.items():
        rows.sort(key=lambda t:t["attempt"])
        if ([t["attempt"] for t in rows] not in ([1], [1,2]) or
                len(rows)==2 and rows[0]["state"] not in ("FAILED","EXPIRED")):
            raise ValueError("lineage mismatch " + c)
    # The recent feed may be truncated. Every visible current NORMAL row must
    # still be present in the authoritative tracking set, never the reverse
    # unless this is a full run list.
    def index(rows):
        fields = ("claim","phase","variant","baseline","attempt","created","finished","state")
        return Counter(tuple(t[k] for k in fields) for t in rows
                       if t["baseline"]==baseline and t["variant"]=="NORMAL" and t["phase"] in RESEARCH)
    visible, tracked_rows = index(state["runs"]), index(state["tracking"])
    if visible-tracked_rows or full and tracked_rows-visible:
        raise ValueError("missing current attempt")
    for c,n in nodes.items():
        if n["admission_current"] and not any(t["state"]=="CERTIFIED" for t in history[c,"ADMIT"]):
            raise ValueError("missing current admission " + c)
    prior = previous or {}
    old = prior.get("balances", {})
    if not old.keys() <= budgets.keys():
        raise ValueError("root disappeared")
    for root, b in budgets.items():
        before = old.get(root)
        if (b["token_hold"] != held[root] or b["cpu_hold"] != hold_cpu[root] or
                b["tokens_spent"] < paid[root] or b["blocked"] not in (0,1) or
                (b["hard_end"] is None and (b["tokens_spent"] or held[root] or b["cpu_spent"]))):
            raise ValueError("budget tracking mismatch " + root)
        if before and (b["token_limit"] != before["token_limit"] or b["cpu_limit"] != before["cpu_limit"]
                or b["tokens_spent"] < before["tokens_spent"] or b["cpu_spent"] < before["cpu_spent"]
                or b["tokens_spent"]+b["token_hold"] < before["tokens_spent"]+before["token_hold"]
                or before["hard_end"] is not None and b["hard_end"] != before["hard_end"]):
            raise ValueError("root renewed or regressed " + root)
    prior_requests = unique(prior.get("pending",[]), "claim")
    if isinstance(denied,str) or not set(denied) <= prior_requests.keys():
        raise ValueError("unknown non-issue")
    pending, consumed = {}, prior.get("consumed_wave",0)
    charged = Counter()
    for c, req in prior_requests.items():
        if req["root"] != nodes[c]["root"]:
            raise ValueError("pending root changed " + c)
        rows = history[c,req["phase"]] if same else state["runs"]
        match = [t for t in rows if (t["claim"],t["phase"],t["attempt"],t["variant"],t["baseline"]) ==
                 (c,req["phase"],req["attempt"],"NORMAL",prior["baseline"])]
        if match:
            if (len(match)!=1 or c in denied or (same and match[0]["charge"] != req["token_ceiling"])
                    or (not same and (match[0]["state"] in ACTIVE or match[0].get("finished") is None))):
                raise ValueError("pending charge mismatch " + c)
            if req["attempt"] == 1:
                consumed = max(consumed, req["wave"])
            charged[req["root"]] += req["token_ceiling"]
        elif c not in denied:
            if not same:
                raise ValueError("unreconciled prior baseline " + c)
            if c in active or queue[c]["phase"] != req["phase"]:
                raise ValueError("unresolved attempt changed " + c)
            pending[c] = req
    for root, amount in charged.items():
        before, after = old[root], budgets[root]
        if after["tokens_spent"]+after["token_hold"] < before["tokens_spent"]+before["token_hold"]+amount:
            raise ValueError("lost charge " + root)
    return same, history, active, pending, consumed, node_counts


def _graph(c, catalog, nodes, links, proofs, branches, queue):
    """Require an actual active outcome along every ordinary edge, even across editions."""
    root, seen = nodes[c]["root"], set()
    while True:
        a, n = catalog.get(c,{}), nodes.get(c,{})
        if c in seen or len(seen)>MAX_DEPTH:
            return "DEPTH_OR_CYCLE"
        seen.add(c)
        if (a.get("live") is not True or a.get("goal") not in GOALS or
                a["root"] != root or n.get("root") != root or not a.get("spec_digest")
                or n.get("spec_digest") != a["spec_digest"]):
            return "INVALID_CATALOG"
        parent, lead = a.get("parent"), a.get("formalizes")
        if lead:
            source, link = nodes.get(lead,{}), links.get((lead,c),{})
            pin = a.get("lead_digest") or catalog.get(lead,{}).get("spec_digest")
            if (parent or a.get("requires") or a.get("relation") or not pin or source.get("stage")!="LINKED"
                    or pin != source.get("spec_digest") or pin==a["spec_digest"] or source.get("formal_id")!=c
                    or source.get("root") != root or source.get("admitted") or source.get("result_id")
                    or queue.get(lead,{}).get("state")!="DONE"
                    or link.get("relation")!="FORMALIZES" or link.get("back")!="ROUTE_ONLY"):
                return "INVALID_LEAD"
        if not parent:
            return None
        required = a.get("requires")
        p, link = nodes.get(parent,{}), links.get((parent,c),{})
        result = proofs.get(p.get("result_id"),{})
        if (branches[parent]>MAX_BRANCHING or required not in GOALS.values()
                or link.get("relation") != a.get("relation") or not a.get("relation")
                or link["relation"]=="FORMALIZES" or link.get("back")!="ROUTE_ONLY"
                or p.get("stage")!=required or result.get("claim")!=parent
                or result.get("polarity")!=required or result.get("active")!=1
                or result.get("state")!="CERTIFIED" or result.get("variant")!="NORMAL"
                or result.get("phase")!=catalog.get(parent,{}).get("goal") or GOALS.get(result.get("phase"))!=required):
            return "PARENT_REQUIRED"
        c = parent


def _stage(c, q, n, a, proofs, history, baseline):
    phase, state = q["phase"], q["state"]
    if phase not in RESEARCH:
        return "NO_AUTOMATIC_REPLAY"
    if state not in ("QUEUED","REPAIR") or n["stage"] not in ("READY","ADMITTED") or n.get("result_id"):
        return "CLOSED_OR_WAITING"
    admission = proofs.get(n.get("admitted"),{})
    known = (admission.get("claim")==c and admission.get("polarity")=="ADMITTED" and
             admission.get("phase")=="ADMIT" and admission.get("variant")=="NORMAL" and
             admission.get("state")=="CERTIFIED" and admission.get("active")==1 and admission.get("baseline"))
    if n["stage"]=="ADMITTED":
        if not known or n["admission_current"] != int(admission["baseline"]==baseline):
            return "INVALID_ADMISSION"
        if phase=="ADMIT":
            if n["admission_current"]:
                return "ALREADY_ADMITTED"
        elif not n["admission_current"] or phase!=a["goal"]:
            return "STALE_SOLVE" if state=="QUEUED" else "STALE_REPAIR"
    elif phase!="ADMIT" or n.get("admitted") or n["admission_current"]:
        return "ADMISSION_REQUIRED"
    rows = history[c,phase]
    if state=="REPAIR":
        if len(rows)!=1 or rows[0]["attempt"]!=1 or rows[0]["state"] not in ("FAILED","EXPIRED"):
            return "STALE_REPAIR"
    elif rows:
        return "LINEAGE_CLOSED"
    return None


def _cost(steps, floor=0):
    """Peak serial exposure, including the minimum after each admission."""
    paid, peak = 0, floor
    for _,phase,_,value in steps:
        paid += value
        peak = max(peak, paid + (FOLLOW_TOKENS if phase=="ADMIT" else 0))
    return (peak, CPU*len(steps), len(steps))


def _walk(c, phase, attempt, book, tail, catalog, nodes, queue, links, branches, history):
    steps, seen = [], set()
    ancestor = catalog[c].get("parent")
    while ancestor:
        if ancestor in seen or len(seen)>=MAX_DEPTH:
            raise ValueError("depth or cycle")
        seen.add(ancestor)
        ancestor = catalog[ancestor].get("parent")
    while True:
        if c in seen or len(seen)>MAX_DEPTH:
            raise ValueError("bad continuation")
        seen.add(c)
        goal = catalog[c]["goal"]
        for p in (["ADMIT",goal] if phase=="ADMIT" else [goal]):
            costs = book[c][p]
            if attempt>len(costs):
                raise IndexError("repair disabled")
            steps.extend((c,p,i,costs[i-1]) for i in range(attempt,len(costs)+1))
            attempt = 1
        if c not in tail:
            return steps
        child = tail[c]
        b, n, q, link = catalog[child], nodes[child], queue[child], links.get((c,child),{})
        if (b.get("parent")!=c or b.get("formalizes") or b.get("relation") not in ("CONDITIONAL","REVISION")
                or b.get("requires")!=GOALS[goal] or b["root"]!=catalog[c]["root"] or n["root"]!=b["root"]
                or link.get("relation")!=b["relation"] or link.get("back")!="ROUTE_ONLY" or b["live"] is not True
                or b["goal"] not in GOALS or n["stage"]!="READY" or n["admitted"] or n["result_id"]
                or b["spec_digest"]!=n["spec_digest"] or branches[c]>MAX_BRANCHING
                or q["state"]!="DEPENDENCY" or q["phase"]!="ADMIT" or history[child,"ADMIT"]):
            raise ValueError("ineligible continuation " + child)
        c, phase = child, "ADMIT"


def allocate(state, quotes, *, baseline, control=None, ready=None, repair=False,
             window=None, now=None, previous=None, denied=(), continuations=None, margin=0, deadlines=None):
    """Prepare one direction interval OR one repair-only batch.

    No caller-supplied or cached preview. A fresh call to control('rank', {})
    is mandatory for first attempts, including joins, and prohibited for repairs.
    A missing window allows every affordable eligible candidate. 'ready' limits
    consideration to the supplied materials. Each continuation is a single
    optional, currently dormant dependent whose costs are reserved locally.
    """
    if (state.get("phase")!=2 or not re.fullmatch("[a-f0-9]{40}",baseline) or state["baseline"]!=baseline
            or type(margin) is not int or margin<0 or type(repair) is not bool):
        raise ValueError("phase, baseline or options")
    now = state["asof"] if now is None else now
    if previous and (previous.get("schema")!=SCHEMA or now<previous["now"] or state["asof"]<previous["asof"]):
        raise ValueError("checkpoint or snapshot regressed")
    nodes, catalog = (unique(state[k],"id") for k in ("nodes","catalog"))
    queue, budgets = unique(state["queue"],"claim"), unique(state["budgets"],"root")
    proofs = unique(state["proofs"],"id")
    links = {(k["parent"],k["child"]):k for k in state["links"]}
    branches = Counter(p for (p,c),k in links.items() if k["relation"]!="FORMALIZES")
    same, history, active, pending, consumed, node_counts = _validate(state, previous, denied, nodes, budgets, queue)
    old = previous if previous and same else {}
    unissued = {c for c in denied if queue[c]["state"]=="QUEUED" and queue[c]["phase"]=="ADMIT"}
    book = _prices(quotes, {c:v for c,v in old.get("book",{}).items() if c not in unissued}, catalog)
    desired = set(quotes) if ready is None else set(ready)
    if not desired <= quotes.keys():
        raise ValueError("ready claim requires current quote")
    existing = {c:v for c,v in old.get("continuations",{}).items() if c not in unissued}
    tail = {**existing, **(continuations or {})}
    if not (tail.keys() | set(tail.values())) <= catalog.keys():
        raise ValueError("unknown continuation")
    carry = None
    if pending:
        carry = {**old, "phase":2, "selection":list(pending.values()), "unconfirmed":[]}
    common = dict(window=window,baseline=baseline,now=now,previous=carry)
    empty = plan(state,ceilings={},**common)
    deadlines = deadlines or {}
    if not deadlines.keys() <= budgets.keys() or any(type(v) is not int or v<=0 for v in deadlines.values()):
        raise ValueError("invalid absolute deadlines")
    ledger, gates, obligations, reasons = {}, {}, {}, {}
    for root, projected in empty["projected_roots"].items():
        b = budgets[root]
        end = now+ROOT_TIME if projected["clock_basis"]=="not started" else projected["hard_end"]
        effective_end = min(end, deadlines.get(root,end))
        ledger[root] = dict(tokens=projected["tokens"], cpu=projected["cpu"], effective_end=effective_end,
                            nodes_left=MAX_ADDITIONS-max(0,node_counts[root]-1),
                            hard_end=end, clock_basis=projected["clock_basis"], unknown=[],
                            committed=[0,0,0], added=[0,0,0],
                            stopped=bool(b["blocked"] or b["no_gain"]>=2))
    def charge(root, values, kind):
        bank = ledger[root]
        for i,k in enumerate(("tokens","cpu")):
            bank[k] -= values[i]
        bank[kind] = [prior+new for prior,new in zip(bank[kind],values)]
    def path(c, p, attempt):
        return _walk(c,p,attempt,book,tail,catalog,nodes,queue,links,branches,history)
    # Reserve future work exactly once. Current holds and unconfirmed charges
    # were already subtracted from 'projected'. Stale repairs carry no floor.
    for c,a in catalog.items():
        if not a.get("live"):
            continue
        q, n, root = queue[c], nodes[c], a["root"]
        running = active.get(c) or pending.get(c)
        stage_error = _stage(c,q,n,a,proofs,history,baseline)
        gates[c] = stage_error or _graph(c,catalog,nodes,links,proofs,branches,queue)
        p = q["phase"]
        if running:
            if p not in RESEARCH:
                continue
            attempt = running["attempt"]
        elif (not stage_error and (q["state"]=="REPAIR" or p in GOALS)):
            attempt = 2 if q["state"]=="REPAIR" else 1
        else:
            if (n["stage"]=="ADMITTED" and n["admission_current"] and q["state"] in ("REPAIR","QUEUED")
                    and p in GOALS):
                ledger[root]["unknown"].append(c)
            continue
        floor = FOLLOW_TOKENS if p=="ADMIT" or not running else 0
        if c in pending and p in GOALS:
            floor = max(0, FOLLOW_TOKENS-running["token_ceiling"])
        try:
            if running and p in GOALS and attempt==2 and c not in tail:
                steps = []
            else:
                steps = path(c,p,attempt)[int(bool(running)):]
            cost = _cost(steps,floor)
        except IndexError:
            if running:
                raise ValueError("unexpected repair in flight " + c)
            # D1 retains the floor on current unsolved admissions, even if the
            # controller has explicitly disabled that solve's repair.
            cost = (FOLLOW_TOKENS,CPU,1) if p in GOALS else (0,0,0)
            gates[c] = "REPAIR_DISABLED"
        except KeyError:
            ledger[root]["unknown"].append(c)
            continue
        obligations[c] = cost
        charge(root,cost,"committed")
    candidates = {}
    # Only visible live first leases establish a join. Unconfirmed intents
    # retain their own root holds and claim exclusivity, never a global lock.
    interval = any(t["attempt"]==1 and t["phase"] in RESEARCH for t in active.values())
    for c in sorted(desired):
        q, a = queue[c], catalog[c]
        p, root = q["phase"], a["root"]
        bank = ledger[root]
        issue = gates.get(c,"NOT_LIVE")
        if c in active or c in pending:
            issue = "BUSY"
        elif not issue:
            if repair != (q["state"]=="REPAIR"):
                issue = "SEPARATE_BATCH"
            elif bank["stopped"]:
                issue = "ROOT_STOP"
            elif bank["nodes_left"]<0 and p=="ADMIT" and not repair:
                issue = "NODE_LIMIT"
            elif bank["unknown"]:
                issue = "UNPRICED_COMMITMENT"
            elif p not in quotes[c]:
                issue = "CURRENT_QUOTE_REQUIRED"
        if issue:
            reasons[c] = issue
            continue
        attempt = 2 if repair else 1
        try:
            steps = path(c,p,attempt)
        except (KeyError,IndexError):
            reasons[c] = "INCOMPLETE_PRICE"
            continue
        cost = _cost(steps, FOLLOW_TOKENS if p in GOALS else 0)
        delta = tuple(x-y for x,y in zip(cost,obligations.get(c,(0,0,0))))
        if min(delta)<0:
            raise ValueError("negative commitment " + c)
        latest = bank["effective_end"]-len(steps)*(TTL+margin)
        if latest < now:
            reasons[c] = "PATH_DEADLINE"
            continue
        candidates[c] = dict(root=root,delta=delta,latest=latest,steps=steps,cost=cost)
    def affordable(c):
        info = candidates[c]
        bank = ledger[info["root"]]
        for i,k in enumerate(("tokens","cpu")):
            if bank[k] < info["delta"][i]:
                reasons[c] = "PATH_"+k.upper()
                return False
        return True
    eligible = {c for c in candidates if affordable(c)}
    slots = empty["unfilled"]
    wave = key = None
    last, ranking = old.get("last_rank"), {}
    if slots == 0:
        order = []
        reasons.update(dict.fromkeys(eligible,"WINDOW_FULL"))
    elif repair:
        order = sorted(eligible,key=lambda c:(-queue[c]["rank"],c))
    elif control is not None and eligible:
        wave,key,ranking,last = _ranking(control,baseline,consumed,queue,catalog,interval,last)
        order = list(ranking)
        reasons.update(dict.fromkeys(eligible-set(order),"NOT_RANKED"))
    else:
        order = []
        reasons.update(dict.fromkeys(eligible,"RANK_REQUIRED"))
    selected = {}
    for c in order:
        if c not in eligible:
            continue
        if slots is not None and len(selected)>=slots:
            reasons[c] = "WINDOW_FULL"
        elif affordable(c):
            item = candidates[c]
            charge(item["root"],item["delta"],"added")
            selected[c] = item["steps"][0][3]
    # Independently enforce the frozen registry planner's graph and reservation gates.
    checked = plan(state,ceilings=selected,**common)
    rows = unique(checked["selection"],"claim")
    if rows.keys()!=selected.keys():
        raise ValueError("registry planner rejected selection " + ",".join(sorted(selected.keys()-rows.keys())))
    selection = [{**rows[c],"latest_start":candidates[c]["latest"],"wave":wave,
                  **ranking.get(c,{"rank":queue[c]["rank"]})} for c in selected]
    retained = set(obligations) | set(selected) | set(pending) | set(active)
    for c in tuple(retained):
        while c in tail and tail[c] not in retained:
            c = tail[c]
            retained.add(c)
    for root,bank in ledger.items():
        bank["unknown"].sort()
        bank["clock_basis"] = checked["projected_roots"][root]["clock_basis"]
        if bank["clock_basis"]=="not started":
            bank["hard_end"] = None
    journal = dict(schema=SCHEMA, baseline=baseline, asof=state["asof"], now=now,
                   balances=budgets, projected_roots=checked["projected_roots"], last_rank=last,
                   pending=list(pending.values())+selection, consumed_wave=consumed,
                   book={c:book[c] for c in retained if c in book},
                   continuations={c:v for c,v in tail.items() if c in retained})
    return dict(baseline=baseline, asof=state["asof"], now=now, selection=selection,
                unconfirmed=list(pending.values()), deferred=reasons, roots=ledger,
                obligations=obligations, paths=candidates, window=window,
                unfilled=None if slots is None else slots-len(selected),
                joining=bool(interval and selected and not repair),
                wave=wave if selected else None, direction_key=key if selected else None,
                repairs=repair, checkpoint=deepcopy(journal))


def bodies(batch, descriptors, *, now):
    """Only selected descriptors, with a measured six-file cost and matching attempt."""
    if type(now) is not int or now<batch["now"] or any(now>t["latest_start"] for t in batch["selection"]):
        raise ValueError("dispatch window expired")
    by_claim = unique(descriptors,"claim")
    rows = queue_bodies(batch,descriptors)
    for item,task in zip(rows,batch["selection"]):
        d = by_claim[task["claim"]]
        if (type(d.get("attempt")) is not int or d["attempt"]!=task["attempt"] or
                envelope(d.get("submission_bytes"),d.get("allowance"))>task["token_ceiling"]):
            raise ValueError("unpriced or stale descriptor")
        if task["attempt"]==1:
            if not batch["direction_key"] or batch["repairs"]:
                raise ValueError("missing fresh rank")
            item["direction_key"] = batch["direction_key"]
        elif not batch["repairs"]:
            raise ValueError("mixed attempts")
    return rows


def _save(path, checkpoint):
    fd,tmp = tempfile.mkstemp(prefix="."+path.name+".",dir=path.parent)
    try:
        with os.fdopen(fd,"w",encoding="utf-8") as f:
            json.dump(checkpoint,f,sort_keys=True)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp,path)
        directory = os.open(path.parent,os.O_RDONLY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    finally:
        Path(tmp).unlink(missing_ok=True)


def prepare(queue, journal, state, quotes, descriptors, *, baseline, clock=time.time, window=None, **options):
    """One local write-ahead checkpoint. The caller alone may issue queue_bodies."""
    journal = Path(journal)
    available = unique(descriptors,"claim")
    with journal.with_name(journal.name+".lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX | fcntl.LOCK_NB)
        old = json.loads(journal.read_bytes()) if journal.exists() else None
        batch = allocate(state,quotes,baseline=baseline,control=queue.control,ready=available,
                         now=int(clock()),window=window,previous=old,**options)
        chosen = [available[t["claim"]] for t in batch["selection"]]
        batch["queue_bodies"] = bodies(batch,chosen,now=int(clock()))
        _save(journal,batch["checkpoint"])
        return batch
