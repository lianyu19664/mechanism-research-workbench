"""Offline, deterministic planning for one Worker snapshot or successive snapshots.

plan() is advisory. It has no I/O, network client, clock, dispatch or mutation.
Pass its previous result to advance() to carry unresolved dispatches across a
refresh. A forecast is never a task. Only an active result in the next snapshot
can unlock its dependent. The controller and D1 remain authoritative.
"""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import re

TTL, ROOT_TIME, CPU, FOLLOW_TOKENS = 4800, 32400, 3600, 4000
ACTIVE = {"QUEUED", "RUNNING", "PENDING"}
SOLVED = {"PROVED", "REFUTED"}
GOALS = {"PROVE": "PROVED", "REFUTE": "REFUTED"}
CAT_FIELDS = ("root", "live", "goal", "parent", "requires", "relation",
              "formalizes", "lead_digest", "spec_digest", "formation_digest", "route_digest")


def unique(rows, key):
    by_key = {row[key]: row for row in rows}
    if len(by_key) != len(rows):
        raise ValueError("duplicate " + key)
    return by_key


def legal_cost(x):
    return type(x) is int and 2000 <= x <= 40000


def envelope(submission_bytes, allowance):
    """Mirror ops.orchestrator.ceiling without reading submission files."""
    if any(type(n) is not int or n < 0 for n in (submission_bytes, allowance)):
        raise ValueError("nonnegative integer byte count and allowance required")
    cost = max(2000, submission_bytes + allowance)
    if not legal_cost(cost):
        raise ValueError("task exceeds envelope")
    return cost


def _catalog(state, index):
    public = unique(state["catalog"], "id") if "catalog" in state else None
    if index is None:
        if public is None:
            raise ValueError("snapshot lacks catalog, provide matching control/index.json")
        return public
    local = unique(index["claims"], "id")
    if public is not None and (local.keys() != public.keys() or any(
            local[c].get(k) != public[c].get(k) for c in local for k in CAT_FIELDS)):
        raise ValueError("index differs from public catalog")
    return local


def eligible_claims(state, policy, index=None):
    """Mirror the Worker's version-bound value gate for new tasks.

    A legacy snapshot without grades can still be read. A supplied local
    assessment must agree with every public assessment, including its pin.
    """
    live = {c: spec.get("spec_digest") for c, spec in policy.items() if spec.get("live") is True}
    mode = state.get("assessment_mode")
    if mode not in (None, "LEGACY", "ACTIVE"):
        raise ValueError("invalid assessment mode")
    public = state.get("assessments")
    if mode == "LEGACY" and public == []:
        public = None
    if (mode == "ACTIVE" and public is None) or (mode == "LEGACY" and public is not None):
        raise ValueError("inconsistent assessment mode")
    local = (index or {}).get("assessments")
    if (public is None and mode != "LEGACY" and "assessments" in state or
            local is None and "assessments" in (index or {})):
        raise ValueError("null assessments")
    rows = None
    for source in (public, local):
        if source is None:
            continue
        if not isinstance(source, list) or not all(isinstance(r, dict) for r in source):
            raise ValueError("invalid assessments")
        grades = unique(source, "claim")
        if grades.keys() != live.keys() or (rows is not None and grades != rows):
            raise ValueError("assessment coverage or catalog mismatch")
        for c, row in grades.items():
            if (set(row) != {"claim", "grade", "question", "group", "reason", "spec_digest"}
                    or not isinstance(live[c], str) or not re.fullmatch(r"[0-9a-f]{64}", live[c])
                    or row["spec_digest"] != live[c]
                    or row["grade"] not in ("KEEP", "MERGE", "REDESIGN", "DROP")
                    or any(not isinstance(row[k], str) or not row[k].strip()
                           for k in ("group", "question", "reason"))):
                raise ValueError("invalid assessment " + c)
        rows = grades
    return set(live) if rows is None else {c for c, r in rows.items() if r["grade"] == "KEEP"}


def _carry(previous, denied, state, history, nodes):
    if not isinstance(denied, (list, tuple, set)) or any(not isinstance(c, str) for c in denied):
        raise ValueError("denied must list claim IDs")
    if previous is None:
        if denied:
            raise ValueError("denied requires previous plan")
        return []
    if previous["baseline"] != state["baseline"] or previous["phase"] != state["phase"]:
        raise ValueError("previous plan belongs to a different baseline or phase")
    if previous["asof"] > state["asof"]:
        raise ValueError("snapshot regressed")
    old = unique(previous["selection"] + previous.get("unconfirmed", []), "claim")
    if not set(denied) <= old.keys():
        raise ValueError("denial does not match a pending claim")
    carry = []
    for c, request in old.items():
        if (c not in nodes or request["root"] != nodes[c]["root"] or request["variant"] != "NORMAL" or
                request["attempt"] not in (1, 2) or not legal_cost(request["token_ceiling"]) or
                request["cpu_cap"] != CPU):
            raise ValueError("invalid pending reservation " + c)
        matched = any(r["attempt"] == request["attempt"]
                      for r in history[c, request["phase"]])
        if c not in denied and not matched:
            carry.append(dict(request))
    return carry


def plan(state, index=None, *, ceilings=None, now=None, window=None, baseline=None, weights=None,
         previous=None, denied=()):
    """Select NORMAL tasks only. A ceiling is a per-claim integer for the
    current phase or a map of phase to integer. If ceilings is supplied,
    unspecified tasks are excluded. A specified solve envelope increases the
    minimum future reserve. The default selection is a capacity check at 40,000.
    Phase one is serial. Phase two has no local cap unless window is supplied.
    A null unfilled value means the caller did not set a local window.
    """
    if window is not None and (type(window) is not int or window <= 0):
        raise ValueError("window must be None or a positive integer")
    phase = state["phase"]
    if type(phase) is not int or phase not in (1, 2) or not state["baseline"]:
        raise ValueError("no active baseline")
    if baseline is not None and state["baseline"] != baseline:
        raise ValueError("baseline changed")
    asof = state["asof"]
    now = asof if now is None else now
    if type(asof) is not int or type(now) is not int or now < asof:
        raise ValueError("clock precedes snapshot")
    cap = 1 if phase == 1 else window
    weights = {} if weights is None else weights
    if not isinstance(weights, dict) or any(type(w) is not int or w < 0 for w in weights.values()):
        raise ValueError("invalid priority weight")
    if ceilings is not None and not isinstance(ceilings, dict):
        raise ValueError("ceilings must be a map")
    policy = _catalog(state, index)
    eligible = eligible_claims(state, policy, index)
    if not policy and any(state.get(k) for k in
                          ("nodes", "queue", "budgets", "links", "proofs", "runs", "tracking")):
        raise ValueError("empty catalog has residual work")
    nodes = unique(state["nodes"], "id")
    queue = unique(state["queue"], "claim")
    budgets = unique(state["budgets"], "root")
    if not queue.keys() <= nodes.keys():
        raise ValueError("unknown queued claim")
    links = {(r["parent"], r["child"]): r for r in state["links"]}
    if len(links) != len(state["links"]):
        raise ValueError("duplicate route")
    proofs = {(r["claim"], r["id"]): r for r in state["proofs"]
              if r.get("active", 1) == 1}
    admitted = {c for (c, rid), r in proofs.items()
                if r["polarity"] == "ADMITTED" and c in nodes
                and nodes[c].get("admitted", rid) == rid
                and nodes[c].get("admission_current", 1) == 1
                and r.get("baseline", state["baseline"]) == state["baseline"]}

    def outcome(c):
        n = nodes.get(c, {})
        r = proofs.get((c, n.get("result_id")), {})
        value = r.get("polarity")
        return value if value in SOLVED and n.get("stage") == value else None

    def solve_floor(c):
        # A scalar quote refers only to the next phase. Nested quotes allow
        # protecting a known larger solve cost during admission.
        quote = (ceilings or {}).get(c)
        cost = quote.get(policy.get(c, {}).get("goal")) if isinstance(quote, dict) else None
        return max(FOLLOW_TOKENS, cost) if legal_cost(cost) else FOLLOW_TOKENS

    # tracking includes all active leases and current NORMAL history. Older
    # Workers expose only a bounded recent feed and no root deadlines.
    runs = state["runs"]
    complete = "tracking" in state
    truncated = len(runs) >= 45
    first, active, history = {}, Counter(), defaultdict(list)
    busy, normal, follow, missing = set(), set(), set(), set()
    held_tokens, held_cpu = Counter(), Counter()
    for r in state.get("tracking", runs):
        claim = r["claim"]
        root = nodes[claim]["root"]
        first[root] = min(first.get(root, r["created"]), r["created"])
        if r["state"] in ACTIVE:
            active[root] += 1
            busy.add(claim)
            if complete:
                held_tokens[root] += r["charge"]
                held_cpu[root] += r["cap"]
            if r["variant"] == "NORMAL":
                if claim in normal:
                    raise ValueError("duplicate NORMAL lease " + claim)
                normal.add(claim)
                if r["phase"] == "ADMIT":
                    follow.add(claim)
        if r["variant"] == "NORMAL" and r.get("baseline", state["baseline"]) == state["baseline"]:
            history[claim, r["phase"]].append(r)
    for claim, q in queue.items():
        if q["state"] == "LEASED" or q.get("lease"):
            if claim not in normal:
                root = nodes[claim]["root"]
                active[root] += 1
                if complete:
                    missing.add(root)
            busy.add(claim)
            if q["phase"] == "ADMIT":
                follow.add(claim)
        elif (nodes[claim]["stage"] == "ADMITTED" and q["state"] in ("QUEUED", "REPAIR")
              and q["phase"] in GOALS and claim in admitted):
            follow.add(claim)

    # Carry a request until D1 accounts for this exact attempt or the caller
    # confirms that no reservation was created. Age alone cannot release it.
    unresolved = _carry(previous, denied, state, history, nodes)
    pending_tokens, pending_cpu, gaps = Counter(), Counter(), Counter()
    for item in unresolved:
        c, root = item["claim"], item["root"]
        if c in busy:
            missing.add(root)
        busy.add(c)
        pending_tokens[root] += item["token_ceiling"]
        pending_cpu[root] += CPU
        if item["phase"] == "ADMIT":
            follow.add(c)
        elif item["phase"] in GOALS:
            # Another request may reach D1 first. A small solve quote cannot
            # free any of its old floor until its own lease is visible.
            if c in follow:
                gaps[root] += max(0, FOLLOW_TOKENS-item["token_ceiling"])
            follow.discard(c)

    ledger = {}
    protected, reserve = Counter(), Counter()
    for claim in follow:
        root = nodes[claim]["root"]
        protected[root] += 1
        reserve[root] += solve_floor(claim)
    if not (set(active) | set(pending_tokens) | set(protected)) <= budgets.keys():
        raise ValueError("unbudgeted lease or admission")
    for root, b in budgets.items():
        keys = ("token_limit", "cpu_limit", "tokens_spent", "cpu_spent",
                "token_hold", "cpu_hold", "no_gain")
        if any(type(b[k]) is not int or b[k] < 0 for k in keys):
            raise ValueError("invalid budget " + root)
        held = (b["cpu_hold"] + CPU - 1) // CPU
        if complete and (b["token_hold"] != held_tokens[root] or b["cpu_hold"] != held_cpu[root]):
            missing.add(root)
        if held > active[root]:
            missing.add(root)
            active[root] = held
        tokens = b["token_limit"] - b["tokens_spent"] - b["token_hold"]
        cpu = b["cpu_limit"] - b["cpu_spent"] - b["cpu_hold"]
        if min(tokens, cpu) < 0:
            raise ValueError("overdrawn budget " + root)
        end, basis = b.get("hard_end"), "explicit"
        if end is None:
            if root not in first and not (b["tokens_spent"] or b["cpu_spent"] or held):
                basis = "not started"
            elif root in first and not truncated and not complete:
                end, basis = first[root] + ROOT_TIME, "earliest subject"
            else:
                basis = "unknown"
        if pending_cpu[root] and basis == "not started":
            end, basis = previous["projected_roots"][root]["hard_end"], "unconfirmed first reservation"
        ledger[root] = dict(tokens=tokens-pending_tokens[root], cpu=cpu-pending_cpu[root],
                            hard_end=end, clock_basis=basis, protected_solves=protected[root],
                            protected_tokens=reserve[root], pending_tokens=pending_tokens[root],
                            pending_cpu=pending_cpu[root], planned_tokens=0, planned_cpu=0,
                            parallel_buffer=gaps[root])

    in_flight = sum(active.values())
    occupied = in_flight + len(unresolved)
    chosen, deferred = [], {}

    def score(c):
        return queue[c]["rank"] * weights.get(nodes[c]["root"], 10000)

    def ordinary_link(spec):
        parent, child = spec.get("parent"), spec["id"]
        link = links.get((parent, child))
        return (link is not None and link.get("relation") != "FORMALIZES"
                and link.get("relation", spec.get("relation")) == spec.get("relation", link.get("relation"))
                and nodes.get(parent, {}).get("root") == spec["root"])

    for c in sorted(queue, key=lambda c: (-score(c), c)):
        q, n, spec = queue[c], nodes[c], policy.get(c)
        p, root = q["phase"], n["root"]
        b, left = budgets.get(root), ledger.get(root)
        quote = 40000 if ceilings is None else ceilings.get(c)
        cost = quote.get(p) if isinstance(quote, dict) else quote
        reasons = []
        if not spec or spec.get("live") is not True:
            deferred[c] = ["NOT_LIVE"]
            continue
        if c not in eligible and p != "REPLAY":
            reasons.append("VALUE_BLOCKED")
        if root != spec["root"] or not b:
            deferred[c] = ["ROOT_MISMATCH"]
            continue
        if spec.get("spec_digest") and n.get("spec_digest", spec["spec_digest"]) != spec["spec_digest"]:
            reasons.append("SPEC_DRIFT")
        if spec.get("goal") not in GOALS:
            reasons.append("MISSING_GOAL")
        if c in busy or root in missing:
            reasons.append("BUSY" if c in busy else "UNIDENTIFIED_HOLD")
        if q["state"] not in ("QUEUED", "REPAIR"):
            reasons.append(q["state"])
        if n["stage"] in ("OPEN", "CONFLICT", "LINKED") or (p != "REPLAY" and n["stage"] in SOLVED):
            reasons.append("TERMINAL")
        if reasons and q["state"] != "DEPENDENCY":
            deferred[c] = reasons
            continue
        if p == "ADMIT":
            renewing = n["stage"] == "ADMITTED" and n.get("admission_current") == 0
            if (n["stage"] != "READY" and not renewing) or c in admitted:
                reasons.append("NOT_READY")
            if isinstance(quote, dict) and spec.get("goal") in quote and not legal_cost(quote[spec["goal"]]):
                reasons.append("SOLVE_ENVELOPE")
        elif p in ("PROVE", "REFUTE", "REPLAY"):
            if c not in admitted:
                reasons.append("ADMISSION_REQUIRED")
            if p == "REPLAY":
                if not outcome(c):
                    reasons.append("NO_RESULT")
            elif p != spec.get("goal") or n["stage"] != "ADMITTED":
                reasons.append("GOAL_OR_STAGE")
        else:
            reasons.append("BAD_PHASE")
        parent = spec.get("parent")
        if parent:
            required = spec.get("requires")
            if required not in SOLVED or not ordinary_link(spec) or outcome(parent) != required:
                reasons.append("REQUIRES " + parent + " " + str(required))
        lead = spec.get("formalizes")
        if lead:
            source = nodes.get(lead, {})
            pin = spec.get("lead_digest") or policy.get(lead, {}).get("spec_digest")
            link = links.get((lead, c), {})
            if (parent or not pin or source.get("stage") != "LINKED" or source.get("root") != root
                    or source.get("formal_id") != c or source.get("result_id") or source.get("admitted")
                    or source.get("spec_digest") != pin or pin == spec.get("spec_digest")
                    or link.get("relation") != "FORMALIZES" or link.get("back") != "ROUTE_ONLY"):
                reasons.append("INVALID_LEAD")
        if reasons:
            deferred[c] = reasons
            continue
        prior = history[c, p]
        attempt = 1
        if prior:
            if any(r["attempt"] != 1 or r["state"] not in ("FAILED", "EXPIRED") for r in prior):
                reasons.append("LINEAGE_CLOSED")
            elif q["state"] != "REPAIR" or len(prior) != 1 or prior[0].get("finished") is None:
                reasons.append("AMBIGUOUS_RETRY")
            else:
                attempt = 2
        elif q["state"] == "REPAIR":
            reasons.append("RETRY_HISTORY_MISSING")
        if b.get("blocked") or b["no_gain"] >= 2:
            reasons.append("ROOT_STOP")
        future = int(p == "ADMIT")
        deadline = now + ROOT_TIME if left["clock_basis"] == "not started" else left["hard_end"]
        if deadline is None:
            reasons.append("CLOCK_UNKNOWN")
        elif now + TTL * (1 + future) > deadline:
            reasons.append("TIME_LIMIT")
        delta = future - int(c in follow)
        floors = left["protected_solves"] + delta
        guarded = left["protected_tokens"] + delta * solve_floor(c)
        if not legal_cost(cost):
            reasons.append("TOKEN_ENVELOPE")
        elif cost + guarded + left["parallel_buffer"] > left["tokens"]:
            reasons.append("TOKEN_LIMIT")
        if CPU * (1 + floors) > left["cpu"]:
            reasons.append("CPU_LIMIT")
        if cap is not None and occupied + len(chosen) >= cap:
            reasons.append("WINDOW_FULL")
        if reasons:
            deferred[c] = reasons
            continue
        if left["clock_basis"] == "not started":
            left.update(hard_end=deadline, clock_basis="projected first reservation")
        left["tokens"] -= cost
        left["cpu"] -= CPU
        left["planned_tokens"] += cost
        left["planned_cpu"] += CPU
        left["protected_solves"] = floors
        left["protected_tokens"] = guarded
        if c in follow and p in GOALS:
            spare = left["tokens"] - guarded - left["parallel_buffer"]
            left["parallel_buffer"] += min(spare, max(0, FOLLOW_TOKENS-cost))
        chosen.append(dict(claim=c, root=root, phase=p, variant="NORMAL", attempt=attempt,
                           token_ceiling=cost, cpu_cap=CPU, latest_start=deadline - TTL * (1 + future)))
    for left in ledger.values():
        left["free_tokens"] = left["tokens"] - left["protected_tokens"] - left["parallel_buffer"]
        left["free_cpu"] = left["cpu"] - left["protected_solves"] * CPU

    forecast = []
    for task in chosen:
        c, p = task["claim"], task["phase"]
        if p == "ADMIT":
            then = [{"claim": c, "phase": policy[c]["goal"]}]
        else:
            then = [{"claim": child, "phase": "ADMIT"} for child, spec in sorted(policy.items())
                    if p in GOALS and child in eligible and spec.get("parent") == c
                    and spec.get("requires") == GOALS[p] and ordinary_link(spec)
                    and queue.get(child, {}).get("state") == "DEPENDENCY"]
        if then:
            forecast.append(dict(after=c, polarity=GOALS.get(p, "ADMITTED"), conditional=then))
    return dict(asof=asof, now=now, phase=phase, baseline=state["baseline"], window=cap,
                in_flight=in_flight, unconfirmed=unresolved,
                unfilled=None if cap is None else max(0, cap-occupied-len(chosen)),
                history_may_be_truncated=truncated and not complete, selection=chosen, deferred=deferred,
                projected_roots=ledger, conditional_unlocks=forecast, advisory_only=True,
                quoted_phases={c: queue[c]["phase"] for c in (ceilings or {}) if c in queue},
                settings=dict(ceilings=ceilings, weights=weights, window=window))


def advance(previous, state, index=None, *, denied=(), **options):
    """Replan on a fresh snapshot. Prior selections are treated as submitted
    until their exact attempt appears. Only pass denied for confirmed non-issues.
    The old envelopes and weights persist. A local window is per call.
    """
    settings = {**previous.get("settings", {}), "window": None, **options}
    if "ceilings" not in options and isinstance(settings.get("ceilings"), dict):
        # A scalar prices one phase only. An admission quote cannot silently
        # become a solve quote on the following snapshot.
        old_phases = previous.get("quoted_phases", {})
        current = {q["claim"]: q["phase"] for q in state["queue"]}
        settings["ceilings"] = {c: v for c, v in settings["ceilings"].items()
                                if isinstance(v, dict) or current.get(c) == old_phases.get(c)}
    if settings.get("now") is None:
        settings["now"] = max(state["asof"], previous["now"])
    if settings["now"] < previous["now"]:
        raise ValueError("planning clock regressed")
    return plan(state, index, previous=previous, denied=denied, **settings)


def queue_bodies(result, descriptors):
    """Return verified dictionaries for Queue.run(), without invoking it.
    Each descriptor must match the planned claim, baseline, phase and envelope.
    A branch and head must already exist. This function has no remote access.
    """
    by_claim = unique(descriptors, "claim")
    if set(by_claim) != {r["claim"] for r in result["selection"]}:
        raise ValueError("descriptor set differs from selection")
    seen, bodies = set(), []
    for task in result["selection"]:
        d = by_claim[task["claim"]]
        branch, head = d.get("branch", ""), d.get("head", "")
        if (d.get("baseline") != result["baseline"] or d.get("phase") != task["phase"]
                or d.get("variant", "NORMAL") != "NORMAL" or task["variant"] != "NORMAL"
                or not legal_cost(d.get("token_ceiling")) or d["token_ceiling"] != task["token_ceiling"]
                or d.get("attempt", task["attempt"]) != task["attempt"]
                or not re.fullmatch(r"submit/[a-z0-9][a-z0-9-]{1,62}", branch)
                or not re.fullmatch(r"[0-9a-f]{40}", head) or branch in seen):
            raise ValueError("stale or malformed descriptor " + task["claim"])
        if ("submission_bytes" in d or "allowance" in d) and envelope(
                d.get("submission_bytes"), d.get("allowance")) > task["token_ceiling"]:
            raise ValueError("descriptor exceeds planned ceiling")
        seen.add(branch)
        bodies.append({**{k: task[k] for k in ("claim", "phase", "variant", "token_ceiling")},
                       "branch": branch, "head": head})
    return bodies


def main():
    parser = argparse.ArgumentParser(description=__doc__, argument_default=argparse.SUPPRESS)
    parser.add_argument("state", type=Path)
    parser.add_argument("index", type=Path, nargs="?", default=None, help="required when state has no catalog")
    parser.add_argument("--ceilings", type=json.loads, help="JSON map from claim to cost or phase costs")
    parser.add_argument("--weights", type=json.loads, help="JSON map of root to priority basis points")
    parser.add_argument("--now", type=int)
    parser.add_argument("--window", type=int, help="optional positive local concurrency limit")
    parser.add_argument("--baseline")
    parser.add_argument("--previous", type=Path)
    parser.add_argument("--denied", type=json.loads, help="JSON array of definitely unissued claims")
    parser.add_argument("--descriptors", type=Path)
    args = vars(parser.parse_args())
    def read(name):
        p = args.pop(name, None)
        return json.loads(p.read_text(encoding="utf-8")) if p else None
    state, index, prev, desc = (read(k) for k in ("state", "index", "previous", "descriptors"))
    result = (advance(prev, state, index, **args) if prev is not None else plan(state, index, **args))
    if desc is not None:
        result["queue_bodies"] = queue_bodies(result, desc)
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
