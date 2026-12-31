"""Reduce one authenticated Worker failure and its first-attempt Actions log.

No network, dispatch, artifact extraction, repository access or raw log output.
The calling transport verifies the repository and actor and isolates the failed
job. See ACTION_DIAGNOSTICS.md for the optional richer transport envelope.
"""
from datetime import datetime
import json
import re
import sys

if __package__:
    from . import action_routes as routes
    from . import planner
else:
    import action_routes as routes
    import planner


JOBS = routes.JOBS + routes.LEGACY_JOBS
FIELDS = ("claim", "phase", "variant", "attempt", "state", "code", "run")
STEPS = {step: stage for stages in (routes.STAGES, routes.LEGACY_STAGES)
         for stage, (_, step) in stages.items()}
SETUP = {
    "Install locked reference dependencies": "dependencies",
    "Retrieve compressed toolchain": "cache",
    "Check pinned release": "toolchain",
    "Cache Lean dependencies": "cache",
    "Check pinned release and sandbox": "toolchain",
    "Locked schema dependencies": "schemas",
}
ERROR_TYPES = routes.TIME | routes.TRANSPORT | routes.ENV | set("""
    ValueError TypeError IndexError KeyError NameError AttributeError AssertionError
    ImportError ModuleNotFoundError MemoryError CalledProcessError PermissionError
    UnicodeDecodeError OSError RuntimeError StopIteration""".split())
FAILED = {"failure", "cancelled", "timed_out"}
MAX_LOG = 2 * 1024 * 1024
ANSI = re.compile(r"(?:\x1b|\\u001[bB])\[[0-9;?]*[a-zA-Z]")
PREFIX = re.compile(r"^(?:\ufeff)?(?:[0-9]{4}-[0-9T:.+-]{10,38}Z\s+)?(?:##\[error\])?")
LOCATION = re.compile(r"(?<![\w.-])(Solution|Frozen|Challenge|JudgeImports)\.lean:([1-9][0-9]{0,5}):([0-9]{1,6}):")
REJECT = re.compile(r"LAKE_REJECTED (build|comparator|check) (-?[0-9]{1,3})")
FILES = {"wb", "prepare.py", "kernel.py", "lean_deps.py", "audit.py", "diff.py", "diff_extra.py",
         "LP_diff.py", "wq_decode.py", "common.py"}
INSPECT = set("""PIN_LIST BRANCH_MOVED PARENT CANDIDATE_PATHS BAD_CANDIDATE_OBJECT
    LEAK FROZEN_DEFINITION_CHANGED SPEC_HASH MODEL_HASH MISSING_AUDIT SHARED_AUDITOR
    AUDIT_FAIL SINGLE_THREAD DISCOVERY_CAP DISCOVERY_TRACE LOW_VALUE""".split())
AUDIT = set("""TARGET_QUANTIFIER DOMAIN_DRIFT COMPOSITION VISIBILITY PREMISE_DRIFT
    SOURCE_MISMATCH RULE_SOURCE RULE_PIN LP_SECONDARY SOURCE_BODY QUEUE_SOURCE
    LP_SOURCE LP_PATHS STAKER_PIN ROUTER_PIN EVIDENCE THRESHOLDS PENALTY FUNDING
    ALLOCATIONS BUDGET CORE_SCOPE COUNTEREXAMPLE_NOT_REPLAYED NO_VALID_PARENT
    PARENT_MODEL_DRIFT PREMISE_OR_REGRESSION_LOST DIRECTION NO_ADMIT LEASE_EXPIRY""".split())
SEAL = set("""BINDING_ERROR DIFF_INCOMPLETE KERNEL_INCOMPLETE MISSING_ROLES BAD_RECEIPT
    CHECK_FAILURE RECEIPT_TIMING CLAIM_MISMATCH CHANGED_DIFF_RULES SIGNAL""".split())
EXTRA = dict(claim={"TICKET", "SEED_OR_MANIFEST", "REF", "BROKEN_MANIFEST"},
             inspect=INSPECT, audit=AUDIT, seal=SEAL)
TAGS = (
    ("UNSOLVED_GOALS", "unsolved goals"), ("TYPE_MISMATCH", "type mismatch"),
    ("UNKNOWN_IDENTIFIER", "unknown identifier"), ("HEARTBEATS", "heartbeats"),
    ("RECURSION_DEPTH", "maximum recursion depth"), ("TACTIC", "tactic"),
    ("SYNTAX", "unexpected token"),
)


def require(ok):
    if not ok:
        raise ValueError("inconsistent diagnostics")


def positive(x, limit=999999):
    return type(x) is int and 1 <= x <= limit


def _jobs(brief):
    jobs = brief.get("jobs") or {}
    if isinstance(jobs, str) and len(jobs) <= 4096:
        jobs = routes.decode(jobs)
    require(isinstance(jobs, dict))
    if not jobs:
        return {}, None
    layout = routes.JOBS if "BUILD" in jobs else routes.LEGACY_JOBS
    require(set(layout) <= jobs.keys() <= {*layout, "failedStep"})
    bad = [j for j in layout if jobs[j] in FAILED]
    require(len(bad) <= 1)
    job = bad[0] if bad else None
    split = layout.index(job) if job else len(layout)
    require(all(j == job or jobs[j] == ("success" if i < split else "skipped")
                for i, j in enumerate(layout)))
    step = jobs.get("failedStep")
    require(step is None or (job and isinstance(step, str) and len(step) <= 256))
    return jobs, job


def _timing(brief, packet, jobs, failed):
    """Optional full run + attempt listing. Ignore API array ordering."""
    wf, listing = packet["workflow"], packet["listing"]
    rid = routes.public_id(brief["run"])
    sha = wf["head_sha"]
    require(isinstance(sha, str) and re.fullmatch("[0-9a-f]{40}", sha)
            and brief.get("baseline", sha) == sha and routes.public_id(wf["id"]) == rid
            and wf["path"] == ".github/workflows/verify.yml"
            and wf["event"] == "workflow_dispatch" and wf["head_branch"] == "main"
            and wf["status"] == "completed" and wf["conclusion"] in FAILED
            and positive(wf["run_attempt"], 1))
    if "ticket" in brief:
        require(wf.get("display_title") == "verify/" + brief["ticket"])
    layout = routes.JOBS if "BUILD" in jobs else routes.LEGACY_JOBS
    require(listing["total_count"] == len(layout) == len(listing["jobs"]))
    durations = {}
    step_no, secondary = None, 0
    for job in listing["jobs"]:
        name = job["name"]
        require(name in layout and name not in durations and routes.public_id(job["run_id"]) == rid
                and job["head_sha"] == sha and positive(job.get("run_attempt", 1), 1)
                and job["status"] == "completed" and job["conclusion"] == jobs[name])
        durations[name] = None
        if job.get("started_at") and job.get("completed_at"):
            start, end = [datetime.fromisoformat(job[key].replace("Z", "+00:00"))
                          for key in ("started_at", "completed_at")]
            delta = end - start
            require(start.tzinfo and end.tzinfo and 0 <= delta.total_seconds() <= 86400)
            durations[name] = int(delta.total_seconds()) + int(delta.microseconds > 0)
        steps = [s for s in job.get("steps", []) if s.get("conclusion") in FAILED]
        if steps:
            require(name == failed and all(positive(s["number"], 1000)
                    and s["status"] == "completed" for s in steps)
                    and len({s["number"] for s in steps}) == len(steps))
            first = min(steps, key=lambda s: s["number"])
            require(not jobs.get("failedStep") or first["name"] == jobs["failedStep"])
            step_no, secondary = first["number"], len(steps) - 1
        else:
            require(name != failed or not jobs.get("failedStep"))
    timing = dict(seconds={j: durations[j] for j in layout}, failed_step=step_no,
                  secondary_failures=secondary)
    if all(durations[j] is not None or jobs[j] == "skipped" for j in layout):
        timing["runner_seconds"] = sum(v or 0 for v in durations.values())
    return timing


def _reason(error, stage):
    raw = error["reason"]
    require(isinstance(raw, str) and len(raw) <= 4096)
    value = routes.safe_reason(raw)
    known = EXTRA.get(stage, set())
    if raw in known:
        value = raw
    elif stage == "audit" and raw.startswith("SCHEMA "):
        value = "SCHEMA"
    elif stage in ("seal", "claim"):
        match = routes.HTTP.fullmatch(raw)
        if match and match[2] in known:
            value = match[2]
    return value or routes.known(error.get("type"), routes.TIME | routes.TRANSPORT | routes.ENV)


def _frame(error):
    frames = error.get("frames", [])
    require(isinstance(frames, list) and len(frames) <= 6)
    # common.require raises the exception. The immediately preceding controller
    # frame identifies the actual failed guard.
    for frame in reversed(frames):
        if isinstance(frame, list) and len(frame) == 3:
            file, line, name = frame
            if file in FILES and positive(line) and (file, name) != ("common.py", "require"):
                return {"file": file, "line": line}


def _lean(line):
    # Lake emits both "error: FILE:row:col:" and "FILE:row:col: error:".
    for entry in line.replace("\\n", "\n").splitlines():
        for match in LOCATION.finditer(entry):
            before, after = entry[max(0, match.start()-512):match.start()], entry[match.end():]
            if (re.match(r"\s*error\b", after) or
                    re.search(r"\berror:\s*(?:[^\s:]{1,400}/)?$", before)):
                tag = next((tag for tag, phrase in TAGS if phrase in after[:200].lower()), "LEAN_ERROR")
                return f"{match[1]}.lean:{match[2]}:{match[3]}: error", tag


def _parse(text, job, step, artifact):
    """Scan in stream order. Stop at the first controller error, before cleanup."""
    if isinstance(text, bytes):
        require(len(text) <= MAX_LOG)
        text = text.decode("utf-8", errors="replace")
    require(isinstance(text, str) and len(text.encode()) <= MAX_LOG)
    stage = STEPS.get(step)
    if stage:
        stages = routes.STAGES if job == "BUILD" else routes.LEGACY_STAGES
        require(stages.get(stage) == (job, step))
    fields, ev = {}, {}
    error = None
    for number, raw in enumerate(text.splitlines(), 1):
        if raw.startswith(tuple(j + "\t" for j in JOBS)):
            name, label, raw = raw.split("\t", 2)
            # gh run view --log-failed can include cleanup and unrelated steps.
            if name != job or (step and label != step):
                continue
        line = PREFIX.sub("", ANSI.sub("", raw), count=1).strip()
        if line.startswith("FMW_ERROR "):
            require(len(line) <= 32768)
            error = routes.decode(line[10:])
            require(isinstance(error, dict))
            fields["error_log_line"] = number
            break
        if stage == "kernel":
            reject = REJECT.fullmatch(line)
            if reject:
                require("lake_exit" not in ev)
                fields.update(command=reject[1], rejection_log_line=number)
                ev["lake_exit"] = int(reject[2])
            if "lake_exit" in ev and "lean_error" not in ev:
                source = _lean(line)
                if source:
                    ev["lean_error"], fields["category"] = source
                    fields["source_log_line"] = number
        elif step in SETUP and "error_log_line" not in fields:
            network = re.search(r"\b(ETIMEDOUT|ECONNRESET|ENOTFOUND|EAI_AGAIN)\b", line)
            if network or "curl: (28)" in line:
                fields.update(reason=network[1] if network else "TIMEOUT", error_log_line=number)
    if artifact is not None:
        require(isinstance(artifact, dict) and (error is None or artifact == error))
        error = artifact
    if error is not None:
        require(error["stage"] == stage and stage is not None)
        ev["reason"] = _reason(error, stage)
        if routes.known(error.get("type"), ERROR_TYPES):
            fields["error_type"] = error["type"]
        frame = _frame(error)
        if frame:
            fields["controller_source"] = frame
        if "lake_exit" in ev:
            require(ev["reason"] == "LAKE_STATUS_" + str(ev["lake_exit"]))
    if stage:
        fields["stage"] = stage
    elif step in SETUP:
        fields["setup"] = SETUP[step]
    return ev, fields


def _handoff(brief, packet):
    row = {k: brief.get(k) for k in FIELDS}
    basic = routes.route_run(row)
    require(all(basic[k] is not None for k in FIELDS if k != "run")
            and row["state"] in ("FAILED", "EXPIRED"))
    jobs, job = _jobs(brief)
    row["jobs"] = jobs
    out = {"kind": "diagnostic", **{k: basic[k] for k in FIELDS},
           "jobs": {k: jobs[k] for k in JOBS if k in jobs}}
    if job:
        out["job"] = job
    if isinstance(packet, (str, bytes)):
        # Legacy diagnostics(run) already selects one job. No candidate offsets
        # are inferred from an unlabelled string.
        packet = {"text": packet}
        bound = False
    else:
        bound = packet is not None
    if bound:
        require(isinstance(packet, dict) and job and basic["run"]
                and routes.public_id(packet["run"]) == basic["run"]
                and positive(packet["run_attempt"], 1) and packet["job"] == job
                and positive(packet["attempt"], 2)
                and all(packet[k] == row[k] for k in ("claim", "phase", "variant", "attempt")))
        if "head" in packet or "admission_newlines" in packet or "proof_newlines" in packet:
            require(isinstance(brief.get("head"), str) and re.fullmatch("[0-9a-f]{40}", brief["head"])
                    and packet["head"] == brief["head"])
        if "workflow" in packet or "listing" in packet:
            out.update(_timing(brief, packet, jobs, job))
    if packet and job and basic["run"]:
        ev, fields = _parse(packet.get("text", ""), job, jobs.get("failedStep"), packet.get("error"))
        out.update(fields)
        if "stage" in fields:
            if bound:
                for key in ("admission_newlines", "proof_newlines"):
                    if key in packet:
                        require(type(packet[key]) is int and 0 <= packet[key] < 30000)
                        ev[key] = packet[key]
            row["evidence"] = dict(run=basic["run"], stage=fields["stage"], **ev)
            if ev.get("reason"):
                out["reason"] = ev["reason"]
    route = routes.route_run(row)
    for key in ("cause", "consult", "source", "lake_exit"):
        if key in route:
            out[key] = route[key]
    out["role"] = route["owner"]
    if "setup" in out and "reason" in out and route["cause"] == "ENV_ERROR":
        out["cause"] = "TIMEOUT" if out["reason"] == "TIMEOUT" else "TRANSPORT"
    if out["cause"] == "EXPECTED_CONTROL" and not job:
        out.update(cause="CONTROL_REVIEW", role="JUDGE")
    if out["cause"] == "EXPECTED_CONTROL":
        out["repair"] = "NO_REPAIR"
    elif row["attempt"] == 2:
        out["repair"] = "LIMIT_REACHED"
    elif (route["retry"] == "CHECK_LINEAGE_AND_BUDGET" and row["phase"] != "REPLAY"
          and bound and job and jobs[job] != "cancelled"):
        out["repair"] = "CHECK_LINEAGE_AND_BUDGET"
    else:
        out["repair"] = "HOLD"
    return out


def failure_handoff(brief, packet=None):
    """Return closed labels and coordinates only. Invalid input stays with JUDGE."""
    try:
        return _handoff(brief, packet)
    except (KeyError, TypeError, ValueError, AttributeError, RecursionError, OverflowError):
        return dict(kind="diagnostic", role="JUDGE", cause="UNBOUND_EVIDENCE", repair="HOLD")


def repair_review(report, snapshot, *, baseline, ceiling, now, previous=None):
    """A fresh planner pass for this exact failed run. Never emit dispatch inputs."""
    try:
        require(report.get("repair") == "CHECK_LINEAGE_AND_BUDGET"
                and (report.get("cause") in ("TIMEOUT", "ENV_ERROR", "TRANSPORT")
                     or (report.get("cause") == "BUILD_ERROR"
                         and report.get("role") in ("solver", "admission"))))
        require(snapshot["baseline"] == baseline and re.fullmatch("[0-9a-f]{40}", baseline)
                and snapshot["asof"] <= now
                and isinstance(snapshot["tracking"], list))
        rows = [r for r in snapshot["runs"] if routes.public_id(r["run"]) == report["run"]]
        require(len(rows) == 1 and rows[0]["baseline"] == baseline
                and all(rows[0][k] == report[k] for k in FIELDS if k != "run")
                and rows[0]["attempt"] == 1 and rows[0]["variant"] == "NORMAL"
                and rows[0]["phase"] in ("ADMIT", "REFUTE", "PROVE")
                and rows[0]["state"] in ("FAILED", "EXPIRED"))
        row = rows[0]
        require(type(row["finished"]) is int and 0 < row["finished"] <= snapshot["asof"]
                and any(all(r[k] == row[k] for k in ("claim", "phase", "variant", "attempt",
                                                      "baseline", "state", "created", "finished"))
                        for r in snapshot["tracking"]))
        # Carry solve reserves. A scalar from the prior phase is never a solve quote.
        old = (previous.get("settings", {}).get("ceilings") or {}) if previous else {}
        quotes = {k: v for k, v in old.items() if isinstance(v, dict)}
        quote = ceiling if isinstance(ceiling, dict) else {row["phase"]: ceiling}
        quotes[row["claim"]] = {**quotes.get(row["claim"], {}), **quote}
        opts = dict(ceilings=quotes, now=now, baseline=baseline)
        result = (planner.advance(previous, snapshot, **opts) if previous is not None
                  else planner.plan(snapshot, **opts))
        if any(r["claim"] == row["claim"] and r["phase"] == row["phase"]
               and r["attempt"] == 2 for r in result["selection"]):
            return "REVIEW_ATTEMPT_2"
    except (KeyError, TypeError, ValueError, AttributeError, RecursionError, OverflowError):
        pass
    return "HOLD"


if __name__ == "__main__":
    try:
        data = sys.stdin.buffer.read(2 * MAX_LOG + 1)
        require(len(data) <= 2 * MAX_LOG)
        body = routes.decode(data)
        report = failure_handoff(body["brief"], body.get("diagnostic"))
    except (KeyError, TypeError, ValueError, AttributeError, RecursionError, OverflowError):
        report = failure_handoff(None)
    print(json.dumps(report, allow_nan=False, ensure_ascii=False))
    if report["cause"] == "UNBOUND_EVIDENCE":
        sys.exit(2)
