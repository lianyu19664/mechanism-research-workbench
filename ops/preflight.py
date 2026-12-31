"""Read-only publication costs and the existing phase-two controller bridge.

Ordinary CLI output is a capacity report. It never invents a ranking or lease.
The optional pipe protocol asks the controller for one fresh rank response.
"""
import argparse
from datetime import datetime
import hashlib
import json
from pathlib import Path
import sys
import os
import stat
import time

if __package__:
    from . import root_budget as rb
    from .planner import CAT_FIELDS
else:
    import root_budget as rb
    from planner import CAT_FIELDS

def _number(n, *, positive=False):
    if type(n) is not int or n < int(positive):
        raise ValueError("invalid byte count, allowance or margin")
    return n


def _load(path):
    return json.loads(Path(path).read_bytes())


def _digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _price(source, claim, allowance, estimate, expected_model, phase):
    """A declared size or estimate is advisory. Only an actual folder can be issued."""
    _number(allowance)
    if estimate is not None:
        _number(estimate,positive=True)
    if type(source) is int:
        size, core, kind = _number(source,positive=True), None, "DECLARED"
    else:
        folder = Path(source)
        names = rb.candidate_files(folder, phase)
        if _digest(names["Model.lean"]) != expected_model:
            raise ValueError("publication binding " + claim)
        core = sum(names[k].stat().st_size for k in rb.required_files(phase))
        size,kind = sum(p.stat().st_size for p in names.values()),"MEASURED"
        if estimate is not None and names.keys() != rb.required_files(phase) | rb.OPTIONAL:
            size += estimate
            kind = "ESTIMATE"
    cost = max(2000,size+allowance)
    if kind=="MEASURED" and rb.legal_cost(cost):
        if rb.measure(source,allowance,phase=phase)["token_ceiling"]!=cost:
            raise ValueError("files changed while pricing " + claim)
    return dict(kind=kind,core_bytes=core,submission_bytes=size,allowance=allowance,
                attachments=None if not core or size is None else size-core,token_ceiling=cost)


def _spec(path, meta, root):
    claim = meta["id"]
    spec_path = path.parent/"spec"/(claim+".json")
    if _digest(spec_path)!=meta["spec_digest"]:
        raise ValueError("spec digest " + claim)
    spec = _load(spec_path)
    cap = spec["budget"]
    if (not meta["live"] or meta.get("goal") not in rb.GOALS or
            spec["claim"]!=claim+"@1" or cap["root"]!=root["root"] or spec["root"]!=root["root"] or
            cap["cap_tokens"]!=root["token_limit"] or meta["tokens"]!=root["token_limit"] or
            cap["cap_cpu_s"]!=root["cpu_limit"] or meta["cpu"]!=root["cpu_limit"] or
            cap["wall_s"]!=rb.ROOT_TIME):
        raise ValueError("catalog or hard budget " + claim)
    deadline = datetime.fromisoformat(cap["deadline"].replace("Z","+00:00"))
    if deadline.tzinfo is None:
        raise ValueError("missing deadline timezone " + claim)
    return spec["model_digest"],int(deadline.timestamp())


def publication(state, index, cases, *, allowance, estimate=None, allowances=None, attempts=None):
    """Pin one coherent control/index.json. No overlay merging or implicit cycle reset."""
    archive = state.get("archive",{})
    if archive.get("full") and not archive.get("complete"):
        raise ValueError("incomplete public archive")
    index = Path(index)
    catalog = rb.unique(_load(index)["claims"],"id")
    installed = rb.unique(state["catalog"],"id")
    budgets = rb.unique(state["budgets"],"root")
    queued = rb.unique(state["queue"],"claim")
    nodes = rb.unique(state["nodes"],"id")
    for c, live in installed.items():
        if c not in catalog or any(live.get(k)!=catalog[c].get(k) for k in CAT_FIELDS):
            raise ValueError("published catalog drift " + c)
    allowances,attempts = allowances or {},attempts or {}
    if ((not cases and catalog) or not (allowances.keys()|attempts.keys()) <= cases.keys()
            or not cases.keys() <= catalog.keys()):
        raise ValueError("unknown or empty list of cases")
    output,quotes,deadlines,measured = {},{},{},{}
    for c,source in cases.items():
        a = catalog[c]
        root = a["root"]
        if root not in budgets:
            raise ValueError("no existing root " + c)
        model,end = _spec(index,a,budgets[root])
        deadlines[root] = min(end,deadlines.get(root,end))
        parent,lead = a.get("parent"),a.get("formalizes")
        if parent:
            p = catalog.get(parent,{})
            if (lead or p.get("root")!=root or a.get("requires")!=rb.GOALS.get(p.get("goal")) or
                    a.get("relation") not in ("CONDITIONAL","REVISION")):
                raise ValueError("parent metadata " + c)
        if lead:
            n = nodes.get(lead,{})
            pin = a.get("lead_digest") or catalog.get(lead,{}).get("spec_digest")
            if not pin or n.get("root")!=root or pin!=n.get("spec_digest"):
                raise ValueError("lead metadata " + c)
        # Only an uninstalled case may be previewed without a queue entry.
        phase = queued.get(c, {}).get("phase", "ADMIT" if c not in installed else None)
        if phase not in ("ADMIT", a["goal"], "REPLAY"):
            raise ValueError("unknown submission phase " + c)
        price = _price(source,c,allowances.get(c,allowance),estimate,model,phase)
        price["phase"] = phase
        mode = attempts.get(c,"22")
        if mode not in ("11","12","21","22"):
            raise ValueError("attempts must be 11, 12, 21 or 22")
        price.update(id=c,root=root,goal=a["goal"],parent=parent,requires=a.get("requires"),
                     lead=lead,priority=a["priority"],installed=c in installed,attempts=mode)
        output[c]=price
        value = price["token_ceiling"]
        if c in installed and price["kind"]=="MEASURED" and rb.legal_cost(value):
            # Future solve slots are provisional. Reprice the proof after admission.
            quotes[c]={a["goal"]:[value]*int(mode[1])}
            if phase == "ADMIT":
                quotes[c]["ADMIT"]=[value]*int(mode[0])
            folder = Path(source)
            measured[c] = (folder,{k:_digest(p) for k,p in rb.candidate_files(folder, phase).items()})
    return dict(cases=output,quotes=quotes,deadlines=deadlines,baseline=state["baseline"],measured=measured)


def _limit(tokens, cpu, wall, na, ns, step):
    """Highest uniform slot covering every prefix, including the post-admit floor."""
    n = na+ns
    if n*rb.CPU>cpu or n*step>wall:
        return 0
    x = min(40000,tokens//n)
    if na:
        x = min(x,(tokens-rb.FOLLOW_TOKENS)//na)
    elif tokens<rb.FOLLOW_TOKENS:
        return 0
    return x if rb.legal_cost(x) else 0


def _path(price, cash, cpu, end, now, na, ns, margin, blocked):
    step = rb.TTL+margin
    n = na+ns
    value,core = price["token_ceiling"],price["core_bytes"]
    max_price = _limit(cash,cpu,end-now,na,ns,step)
    needed = None if value is None else na*value+max(rb.FOLLOW_TOKENS,ns*value)
    fits = None if blocked or value is None else value<=max_price
    result = dict(admissions=na,solves=ns,max_slot=max_price,required_tokens=needed,
                  required_cpu=n*rb.CPU,latest_start=end-n*step,fits=fits)
    if core is not None:
        result["max_attachments"] = max_price-core-price["allowance"]
    if fits:
        # Any temporary solve floor above the actual envelope is released on settlement.
        remainder = cash-n*value
        result.update(debit_after_all_attempts=n*value,tokens_after=remainder,cpu_after=cpu-n*rb.CPU,
                      child_two_max_slot=_limit(remainder,cpu-n*rb.CPU,end-now-n*step,1,1,step),
                      child_four_max_slot=_limit(remainder,cpu-n*rb.CPU,end-now-n*step,2,2,step))
    return result


def _outcome(c, nodes, proofs):
    n = nodes.get(c,{})
    t = proofs.get(n.get("result_id"),{})
    if (t.get("claim")==c and t.get("state")=="CERTIFIED" and t.get("variant")=="NORMAL" and
            t.get("active")==1 and t.get("polarity")==n.get("stage")==rb.GOALS.get(t.get("phase"))):
        return n["stage"]


def _combine(publication, extra):
    extra = extra or {}
    if publication["quotes"].keys() & extra.keys():
        raise ValueError("sibling quote cannot replace measured quote")
    return {**extra,**publication["quotes"]}


def report(state, published, *, siblings=None, previous=None, now=None, window=None, margin=0, repair=False):
    """Individual capacity bounds, with no provisional allocation across siblings."""
    if state["baseline"]!=published["baseline"]:
        raise ValueError("stale publication")
    now = state["asof"] if now is None else now
    quotes = _combine(published,siblings)
    common = dict(baseline=state["baseline"],previous=previous,window=window,
                  now=now,margin=margin,deadlines=published["deadlines"])
    base = rb.allocate(state,quotes,ready=[],**common)
    eligible = rb.allocate(state,quotes,ready=published["quotes"],repair=repair,**common)
    nodes = rb.unique(state["nodes"],"id")
    proofs = rb.unique(state["proofs"],"id")
    queue = rb.unique(state["queue"],"claim")
    busy = [t for t in state["tracking"] if t["state"] in rb.ACTIVE]
    active = {t["claim"]:t for t in busy if t["variant"]=="NORMAL"}
    interval = any(t["attempt"]==1 and t["phase"] in rb.RESEARCH for t in active.values())
    prepared = {v["claim"] for v in eligible["selection"]}
    cases = []
    for c,item in published["cases"].items():
        root,parent = item["root"],item["parent"]
        bank = base["roots"][root]
        # A registered waiting solve may use its own local commitment, never
        # the ones already reserved for its siblings.
        own = base["obligations"].get(c,(0,0,0))
        tokens,cpu = bank["tokens"]+own[0],bank["cpu"]+own[1]
        unknown = set(bank["unknown"])-{c}
        extra,conditions = {},[]
        actual = _outcome(parent,nodes,proofs) if parent else None
        if parent and actual!=item["requires"]:
            conditions.append("PARENT_REQUIRED")
            t = active.get(parent)
            if t and rb.GOALS.get(t["phase"])==item["requires"]:
                # These are two mutually exclusive outcomes. D1 already
                # subtracted the live lease. Only a possible repair is extra.
                prior = base["obligations"].get(parent,(0,0,0))
                tokens,cpu = tokens+prior[0],cpu+prior[1]
                unknown.discard(parent)
                extra["conditional_on_current_parent_success"]=True
                if t["attempt"]==1:
                    extra["parent_retry_same_price_scenario"]=dict(assumed_price=t["charge"],
                        tokens=tokens-t["charge"],cpu=cpu-rb.CPU,
                        two_slot_limit=_limit(tokens-t["charge"],cpu-rb.CPU,
                                               bank["effective_end"]-max(now,t["expires"])-rb.TTL-margin,
                                               1,1,rb.TTL+margin))
        if not item["installed"]:
            conditions.append("NOT_INSTALLED")
            if bank["nodes_left"]<1:
                conditions.append("NODE_LIMIT")
        if item["kind"]!="MEASURED":
            conditions.append("MEASURE_SUBMISSION")
        if item["token_ceiling"] is not None and not rb.legal_cost(item["token_ceiling"]):
            conditions.append("TOKEN_ENVELOPE")
        if bank["stopped"]:
            conditions.append("ROOT_STOP")
        if unknown:
            conditions.append("UNPRICED_SIBLING")
        if base["unfilled"] == 0:
            conditions.append("WINDOW_FULL")
        if c in eligible["deferred"]:
            conditions.append(eligible["deferred"][c])
        if c in prepared:
            conditions.append("REPAIR_PREFLIGHT_ONLY")
        q = queue.get(c,{})
        solve = q.get("phase") in rb.GOALS
        start = max(now,active[parent]["expires"]) if extra else now
        modes = [(0,1),(0,2)] if solve else [(1,1),(1,2),(2,1),(2,2)]
        remaining = ("0" if solve else item["attempts"][0])+item["attempts"][1]
        if q.get("state")=="REPAIR":
            remaining = "01" if solve else "1"+remaining[1]
            modes = [(0,1)] if solve else [(1,1),(1,2)]
            if item["attempts"][int(solve)]!="2":
                conditions.append("REPAIR_DISABLED")
                remaining = None
        elif q.get("state") in ("LEASED","OPEN","CONFLICT","DONE") or any(
                t["claim"]==c for t in base["unconfirmed"]):
            conditions.append("CLOSED_OR_BUSY")
            modes,remaining = [],None
        paths = {str(a)+str(b):_path(item,tokens,cpu,bank["effective_end"],start,a,b,
                                       margin,bank["stopped"] or bool(unknown)) for a,b in modes}
        if remaining and paths[remaining]["fits"] is False:
            conditions.append("REQUESTED_PATH_UNAFFORDABLE")
        cases.append({**item,**extra,"remaining_mode":remaining,"parent_outcome":actual,
                      "tokens_for_path":tokens,"cpu_for_path":cpu,
                      "unknown_siblings":sorted(unknown),"hard_end":bank["hard_end"],
                      "end_if_started_now":bank["effective_end"],"paths":paths,
                      "gates":list(dict.fromkeys(conditions))})
    return dict(schema="publication-cost/1",baseline=state["baseline"],asof=state["asof"],now=now,
                window=window,in_flight=len(busy),unconfirmed=len(base["unconfirmed"]),
                free_slots=base["unfilled"],first_interval_open=interval,
                mode="CAPACITY_ONLY",rank_called=False,
                cases=sorted(cases,key=lambda v:(-v["priority"],v["id"])))


def prepare_cases(queue, journal, state, published, descriptors, *, baseline,
                  siblings=None, clock=time.time, **options):
    """Only measured, installed claims can join the ranked controller batch."""
    if state["baseline"]!=baseline or published["baseline"]!=baseline:
        raise ValueError("baseline changed")
    queued = rb.unique(state["queue"], "claim")
    bound = []
    for d in descriptors:
        c = d["claim"]
        if c not in published["quotes"]:
            raise ValueError("measure submission on the installed baseline " + c)
        price = published["cases"][c]
        phase = price["phase"]
        if d.get("phase") != phase or queued.get(c, {}).get("phase") != phase:
            raise ValueError("submission phase changed " + c)
        counts = {k:price[k] for k in ("submission_bytes","allowance","token_ceiling")}
        folder,digests = published["measured"][c]
        if (rb.measure(folder,price["allowance"],phase=phase)!=counts or
                {k:_digest(p) for k,p in rb.candidate_files(folder, phase).items()}!=digests):
            raise ValueError("submitted files changed " + c)
        if any(k in d and d[k]!=v for k,v in counts.items()):
            raise ValueError("descriptor price differs from submitted bytes " + c)
        bound.append({**d,**counts})
    return rb.prepare(queue,journal,state,_combine(published,siblings),bound,baseline=baseline,
                      clock=clock,deadlines=published["deadlines"],**options)


def _pairs(values,convert=str):
    result={}
    for arg in values:
        name,eq,value=arg.partition("=")
        if not eq or not name or not value or name in result:
            raise ValueError("expected distinct CLAIM=value inputs")
        result[name]=convert(value)
    return result


class _Pipe:
    """One private JSON-lines interaction with the operator's existing transport."""
    def __init__(self,window,reader,writer):
        self.window,self.reader,self.writer=window,reader,writer
        for stream in (reader,writer):
            if stream.isatty():
                raise ValueError("controller bridge requires private pipes")
            try:
                mode=os.fstat(stream.fileno()).st_mode
            except (OSError,AttributeError):
                continue   # In-memory streams in offline tests
            if not (stat.S_ISFIFO(mode) or stat.S_ISSOCK(mode)):
                raise ValueError("controller bridge must not log rank material to a file")

    def send(self,op,data):
        print(json.dumps(dict(op=op,data=data),separators=(",",":")),file=self.writer,flush=True)

    def control(self,operation,payload):
        if operation!="rank" or payload!={}:
            raise ValueError("rank only")
        self.send("rank",{})
        reply=json.loads(self.reader.readline())
        if set(reply)!={"status","body"}:
            raise ValueError("expected status and body from controller")
        return reply["status"],reply["body"]


def main(argv=None,*,reader=None,writer=None,clock=time.time):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("state",type=Path)
    parser.add_argument("--index",type=Path,default=Path(__file__).resolve().parents[1]/"control/index.json")
    parser.add_argument("--release",action="append",type=Path,default=[],help="directory of claim folders")
    parser.add_argument("--case",action="append",default=[],help="CLAIM=folder with Lean files and optional attachments")
    parser.add_argument("--size",action="append",default=[],help="CLAIM=declared total bytes for this submission")
    parser.add_argument("--allowance",type=int,required=True,help="separately approved reasoning allowance")
    parser.add_argument("--case-allowance",action="append",default=[],help="CLAIM=reasoning allowance")
    parser.add_argument("--estimate-attachments",type=int,help="hypothetical combined bytes for missing files")
    parser.add_argument("--attempts",action="append",default=[],help="CLAIM=11, 12, 21, or 22")
    parser.add_argument("--siblings",type=Path,help="other registered commitments by claim and phase")
    parser.add_argument("--window",type=int,help="optional positive local concurrency limit")
    parser.add_argument("--margin",type=int,default=0)
    parser.add_argument("--repair",action="store_true")
    parser.add_argument("--journal",type=Path,help="read-only for a report, write-ahead for controller pipes")
    parser.add_argument("--baseline",help="independently verified main SHA")
    parser.add_argument("--descriptors",type=Path,help="branch metadata for measured, installed claims")
    parser.add_argument("--controller-stdio",action="store_true",help="private rank and prepared-batch protocol")
    parser.add_argument("--denied",action="append",default=[],help="one confirmed unissued claim")
    args=parser.parse_args(argv)
    state=_load(args.state)
    if args.baseline is not None and state["baseline"]!=args.baseline:
        raise ValueError("baseline changed")
    sources=_pairs(args.case,Path)
    def add(name,source):
        if name in sources:
            raise ValueError("duplicate input " + name)
        sources[name]=source
    for name,size in _pairs(args.size,int).items():
        add(name,size)
    for directory in args.release:
        for path in sorted(directory.iterdir()):
            if path.is_dir() and not path.is_symlink():
                add(path.name,path)
    p=publication(state,args.index,sources,allowance=args.allowance,estimate=args.estimate_attachments,
                  allowances=_pairs(args.case_allowance,int),attempts=_pairs(args.attempts))
    siblings=_load(args.siblings) if args.siblings else None
    reader,writer=reader or sys.stdin,writer or sys.stdout
    if args.controller_stdio:
        if not (args.baseline and args.descriptors and args.journal):
            raise ValueError("controller mode requires independent baseline, descriptors and journal")
        pipe=_Pipe(args.window,reader,writer)
        b=prepare_cases(pipe,args.journal,state,p,_load(args.descriptors),baseline=args.baseline,
                        siblings=siblings,clock=clock,window=args.window,margin=args.margin,repair=args.repair,denied=args.denied)
        pipe.send("prepared",{k:b[k] for k in ("baseline","selection","queue_bodies","deferred","window","unfilled","joining")})
    else:
        if args.descriptors or args.denied:
            raise ValueError("descriptors and denial reconciliation are controller-only")
        previous=_load(args.journal) if args.journal else None
        output=report(state,p,siblings=siblings,previous=previous,window=args.window,
                      margin=args.margin,repair=args.repair)
        print(json.dumps(output,indent=2,ensure_ascii=False),file=writer)


if __name__=="__main__":
    main()
