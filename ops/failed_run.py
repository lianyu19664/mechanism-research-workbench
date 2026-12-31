"""Diagnose one explicitly pinned failed run. Local-only unless --public is passed."""
import argparse
import http.client
import json
import math
import re
import sys
import time

if __package__:
    from . import action_diagnostics as diagnostics
    from . import action_routes as routes
else:
    import action_diagnostics as diagnostics
    import action_routes as routes


REPOSITORY = "lianyu19664/mechanism-research-workbench"
REPOSITORY_ID = "1517044711"
WORKER = "mech-research-workbench.38bexosol7mxms5a.workers.dev"
GITHUB = "api.github.com"
LIMIT = 16 * 1024 * 1024
FAILURES = {"failure", "cancelled", "timed_out"}
ID_FIELDS = ("claim", "phase", "variant", "attempt")
MATCH_FIELDS = (*ID_FIELDS, "state", "code")
LOG_FIELDS = {"run", "job", "job_id", "run_attempt", *ID_FIELDS, "text", "error",
              "head", "admission_newlines", "proof_newlines"}
METADATA = {"workflow", "listing", "state"}


class Reject(Exception):
    """Only labels defined by this module may be returned."""


def check(test, label="INVALID_INPUT"):
    if not test:
        raise Reject(label)


def blocked(code):
    return dict(status=code, repair="HOLD", handoff=None)


def number(n, limit=10**11):
    return type(n) is int and 0 < n < limit


def sha(value):
    return isinstance(value, str) and re.fullmatch("[0-9a-f]{40}", value)


def decode(data):
    def reject(_):
        raise Reject("INVALID_JSON")
    def decimal(s):
        n = float(s)
        check(math.isfinite(n), "INVALID_JSON")
        return n
    try:
        obj = json.loads(data, object_pairs_hook=routes.object_only,
                         parse_constant=reject, parse_float=decimal)
    except (ValueError, OverflowError, RecursionError):
        raise Reject("INVALID_JSON") from None
    check(isinstance(obj, dict), "INVALID_JSON")
    return obj


def get_json(host, path, limit):
    # Direct HTTPS GET only. No ambient auth, proxy configuration or URL handling.
    con = http.client.HTTPSConnection(host, timeout=12)
    try:
        con.request("GET", path, headers={"User-Agent": "workbench-run-intake/1",
                                         "Accept": "application/json", "Cache-Control": "no-cache"})
        response = con.getresponse()
        if response.status == 429 or (response.status == 403 and response.getheader(
                "x-ratelimit-remaining") == "0"):
            raise Reject("PUBLIC_RATE_LIMIT")
        check(response.status == 200, "PUBLIC_METADATA_UNAVAILABLE")
        data = response.read(limit+1)
        check(len(data) <= limit, "PUBLIC_BODY_LIMIT")
        return decode(data)
    finally:
        con.close()


def _inputs(run, claim, baseline, body, public):
    rid = routes.public_id(run)
    check(rid and isinstance(claim, str) and re.fullmatch("[A-Z][A-Z0-9_-]{1,12}", claim)
          and sha(baseline), "INVALID_SELECTOR")
    check(type(public) is bool and isinstance(body, dict) and
          set(body) <= {"ticket", "brief", "diagnostic", "ceiling", "previous", *METADATA})
    ticket = body.get("ticket")
    check(isinstance(ticket, str) and re.fullmatch("T[0-9a-f]{32}", ticket), "TICKET_REQUIRED")
    if public:
        check(not METADATA.intersection(body), "MIXED_METADATA")
        endpoint = "/repos/" + REPOSITORY + "/actions/runs/" + rid
        workflow = get_json(GITHUB, endpoint, 1024*1024)
        _workflow(workflow, rid, baseline, ticket)
        listing = get_json(GITHUB, endpoint + "/attempts/1/jobs?per_page=50", 2*1024*1024)
        state = get_json(WORKER, "/api/state?archive=1", LIMIT)
    else:
        check(METADATA <= body.keys(), "LOCAL_METADATA_REQUIRED")
        workflow, listing, state = body["workflow"], body["listing"], body["state"]
        _workflow(workflow, rid, baseline, ticket)
    return rid, ticket, state, workflow, listing


def _workflow(wf, rid, baseline, ticket):
    check(routes.public_id(wf["id"]) == rid and wf["status"] == "completed"
          and wf["conclusion"] in FAILURES and wf["head_branch"] == "main"
          and wf["event"] == "workflow_dispatch" and wf["path"] == ".github/workflows/verify.yml"
          and number(wf["run_attempt"], 2) and wf["head_sha"] == baseline, "WORKFLOW_MISMATCH")
    check(wf.get("display_title") == "verify/" + ticket, "TICKET_MISMATCH")
    for repo in (wf["repository"], wf["head_repository"]):
        check(routes.public_id(repo.get("id")) == REPOSITORY_ID and repo.get("private") is False
              and repo.get("full_name") == REPOSITORY, "REPOSITORY_MISMATCH")
    owner = routes.public_id(wf["repository"]["owner"]["id"])
    check(owner and all(routes.public_id(wf[k]["id"]) == owner
                        for k in ("actor", "triggering_actor")), "ACTOR_MISMATCH")


def _row(state, rid, claim, baseline, ticket):
    check(sha(state["baseline"]) and number(state["asof"])
          and all(isinstance(state[k], list) for k in
                  ("runs", "nodes", "proofs", "queue", "tracking", "budgets", "catalog")),
          "STATE_MISMATCH")
    matches = [r for r in state["runs"] if routes.public_id(r["run"]) == rid]
    check(len(matches) == 1, "RUN_NOT_UNIQUE")
    row = matches[0]
    check(row["claim"] == claim and row["baseline"] == baseline and row.get("ticket", ticket) == ticket
          and row["phase"] in routes.RESULTS and row["variant"] in routes.VARIANTS
          and number(row["attempt"], 3) and number(row["created"]) and number(row["finished"])
          and row["created"] <= row["finished"] <= state["asof"], "STATE_MISMATCH")
    check(row["state"] in ("FAILED", "EXPIRED") and row.get("result_id") is None
          and row.get("active") is None and not any(routes.public_id(p["run"]) == rid
              for group in ("proofs", "withdrawn") for p in state.get(group, [])), "NOT_FAILED")
    check(sum(n["id"] == claim for n in state["nodes"]) == 1, "CLAIM_MISMATCH")
    return row


def _jobs(row, listing, conclusion):
    # Reconstruct the Worker job summary from the attempt endpoint. The parser
    # separately cross-checks every SHA, run, outcome and timestamp.
    build = listing.get("total_count") == 1
    layout = routes.JOBS if build else routes.LEGACY_JOBS
    check(type(listing.get("total_count")) is int and listing["total_count"] == len(layout)
          and isinstance(listing["jobs"], list) and len(listing["jobs"]) == len(layout), "JOB_MISMATCH")
    jobs, ids, failures = {}, set(), []
    for job in listing["jobs"]:
        key, jid = job["name"], routes.public_id(job["id"])
        check(jid and jid not in ids and key in layout and key not in jobs
              and number(job["run_attempt"], 2) and job["head_branch"] == "main"
              and job["head_sha"] == row["baseline"] and job["status"] == "completed"
              and routes.public_id(job["run_id"]) == routes.public_id(row["run"]), "JOB_MISMATCH")
        ids.add(jid)
        jobs[key] = job["conclusion"]
        check(isinstance(job["steps"], list) and len(job["steps"]) <= 128, "STEP_MISMATCH")
        failed_steps, numbers = [], set()
        for step in job["steps"]:
            no = step["number"]
            check(number(no, 1001) and no not in numbers and step["status"] == "completed"
                  and isinstance(step["name"], str) and 0 < len(step["name"]) <= 256,
                  "STEP_MISMATCH")
            numbers.add(no)
            if step["conclusion"] in FAILURES:
                failed_steps.append((no, step["name"]))
        check(not failed_steps or jobs[key] in FAILURES, "STEP_MISMATCH")
        if jobs[key] in FAILURES:
            check(failed_steps or jobs[key] != "failure", "STEP_MISMATCH")
            check(row["variant"] == "NORMAL" or len(failed_steps) == 1, "STEP_MISMATCH")
            failures.append((key, jid, min(failed_steps)[1] if failed_steps else None))
    check(len(failures) == 1, "JOB_MISMATCH")
    key, jid, step = failures[0]
    check(jobs[key] == conclusion or (conclusion == "failure" and jobs[key] == "timed_out"),
          "JOB_MISMATCH")
    jobs["failedStep"] = step
    expected = {"RED_" + (key if jobs[key] == "failure" else conclusion.upper())}
    for code, pair in (routes.STEP_CODES if build else routes.LEGACY_STEP_CODES).items():
        if pair == (key, step) and conclusion == "failure":
            if code != "SPENT_PROMOTION":
                expected.clear()
            expected.add(code)
    if (key, step) == routes.LEGACY_STAGES["diff"]:
        expected.add("MODEL_MISMATCH")
    if row["state"] == "EXPIRED":
        expected = {"TIMEOUT"}
    check(row["code"] in expected, "CODE_MISMATCH")
    return jobs, key, jid


def _bind(row, ticket, jobs, key, jid, body):
    rid = routes.public_id(row["run"])
    brief = {k: row[k] for k in (*MATCH_FIELDS, "baseline")}
    brief.update(ticket=ticket, run=rid, jobs=jobs)
    if "brief" in body:
        prior = body["brief"]
        check(prior["ticket"] == ticket and routes.public_id(prior["run"]) == rid
              and number(prior["attempt"], 3) and all(prior[k] == row[k] for k in MATCH_FIELDS)
              and prior.get("baseline", row["baseline"]) == row["baseline"] and sha(prior["head"])
              and prior["head"] != row["baseline"], "BRIEF_MISMATCH")
        history = prior["jobs"]
        if isinstance(history, str):
            check(len(history) <= 4096, "BRIEF_MISMATCH")
            history = decode(history)
        check(history == jobs or (row["state"] == "EXPIRED" and history == {}), "BRIEF_MISMATCH")
        brief["head"] = prior["head"]
    diag = body.get("diagnostic")
    if "diagnostic" not in body:
        diag = {k: row[k] for k in ID_FIELDS}
        diag.update(run=rid, job=key, run_attempt=1)
    else:
        check(isinstance(diag, dict) and set(diag) <= LOG_FIELDS and routes.public_id(diag["job_id"]) == jid
              and (isinstance(diag.get("text"), str) or isinstance(diag.get("error"), dict)),
              "LOG_MISMATCH")
    return brief, diag


def _available(state, row):
    claim = row["claim"]
    if (state["baseline"] != row["baseline"] or row["attempt"] != 1 or row["variant"] != "NORMAL"
            or row["phase"] == "REPLAY"):
        return False
    queue = [q for q in state.get("queue", []) if q["claim"] == claim]
    nodes = [n for n in state["nodes"] if n["id"] == claim]
    tracked = [r for r in state.get("tracking", []) if r["claim"] == claim and
               (r["state"] in {"RUNNING", "QUEUED", "PENDING"} or
                (r["baseline"] == row["baseline"] and r["phase"] == row["phase"]
                 and r["variant"] == "NORMAL"))]
    budgets = [b for b in state["budgets"] if b["root"] == nodes[0]["root"]]
    catalog = [c for c in state["catalog"] if c["id"] == claim and c["root"] == nodes[0]["root"]]
    if (len(budgets) != 1 or budgets[0].get("blocked") or budgets[0]["no_gain"] >= 2
            or len(catalog) != 1 or catalog[0]["live"] is not True):
        return False
    if row["phase"] == "ADMIT" and nodes[0]["stage"] == "ADMITTED" and nodes[0].get("admission_current") != 0:
        return False
    if row["phase"] != "ADMIT" and (catalog[0]["goal"] != row["phase"]
            or nodes[0]["stage"] != "ADMITTED" or nodes[0].get("admission_current") != 1
            or not any(p["claim"] == claim and p["id"] == nodes[0].get("admitted")
                       and p["polarity"] == "ADMITTED" and p["baseline"] == row["baseline"]
                       and p.get("active", 1) == 1 for p in state["proofs"])):
        return False
    return (len(queue) == 1 and queue[0]["phase"] == row["phase"] and queue[0]["state"] == "REPAIR"
            and not queue[0].get("lease") and nodes[0]["stage"] in ("READY", "ADMITTED")
            and len(tracked) == 1 and number(tracked[0]["attempt"], 3)
            and all(tracked[0][k] == row[k] for k in (*ID_FIELDS, "state", "created", "finished", "baseline")))


def _handoff(report):
    source = report.get("source", {})
    if (report["cause"] == "BUILD_ERROR" and report.get("reason") == "LAKE_STATUS_1"
            and report.get("lake_exit") == 1 and report.get("stage") == "kernel"
            and source.get("part") in ("Proof.lean", "Admission.lean") and "local_line" in source):
        return dict(claim=report["claim"], phase=report["phase"], role=report["role"],
                    file=source["part"], line=source["local_line"], column=source["column"],
                    category=report["category"])


def intake(run, claim, baseline, body, *, public=False, now=None):
    """Closed controller status and a separate, least-information repair message."""
    try:
        rid, ticket, state, workflow, listing = _inputs(run, claim, baseline, body, public)
        row = _row(state, rid, claim, baseline, ticket)
        jobs, job, jid = _jobs(row, listing, workflow["conclusion"])
        brief, diag = _bind(row, ticket, jobs, job, jid, body)
        report = diagnostics.failure_handoff(brief, dict(diag, workflow=workflow, listing=listing))
        check(report["cause"] not in {"CONTRADICTORY", "UNBOUND_EVIDENCE", "BAD_METADATA"},
              "DIAGNOSTIC_MISMATCH")
        current = baseline == state["baseline"]
        available = _available(state, row)
        repair = report.pop("repair")
        if repair == "CHECK_LINEAGE_AND_BUDGET":
            if not available or (report["cause"] == "BUILD_ERROR" and not _handoff(report)):
                repair = "HOLD"
            elif "ceiling" in body:
                repair = diagnostics.repair_review(dict(report, repair=repair), state,
                    baseline=baseline, ceiling=body["ceiling"], now=int(time.time()) if now is None else now,
                    previous=body.get("previous"))
        return dict(status="CURRENT" if current else "HISTORICAL", report=report,
                    repair=repair, handoff=_handoff(report) if available and repair != "HOLD" else None)
    except Reject as err:
        return blocked(str(err))
    except (OSError, http.client.HTTPException):
        return blocked("PUBLIC_METADATA_UNAVAILABLE")
    except (ValueError, TypeError, KeyError, RecursionError, OverflowError, AttributeError, IndexError):
        return blocked("INVALID_INPUT")


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("run", help="one public Actions run ID")
    parser.add_argument("--claim", required=True)
    parser.add_argument("--baseline", required=True, help="independent 40-character baseline pin")
    parser.add_argument("--public", action="store_true", help="GET verified public metadata at fixed endpoints")
    parser.add_argument("--handoff-only", action="store_true", help="output isolated handoff or null")
    args = parser.parse_args()
    try:
        raw = sys.stdin.buffer.read(LIMIT+1)
        check(len(raw) <= LIMIT, "BODY_LIMIT")
        output = intake(args.run, args.claim, args.baseline, decode(raw), public=args.public)
    except Reject as err:
        output = blocked(str(err))
    print(json.dumps(output["handoff"] if args.handoff_only else output, allow_nan=False))
    return 0 if "report" in output else 2


if __name__ == "__main__":
    sys.exit(main())
