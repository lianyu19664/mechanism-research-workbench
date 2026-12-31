"""Read-only triage for public state or one already-filtered Worker brief.

The caller supplies JSON. No networking, artifact access, worker calls or dispatch.
Only closed categories, public identifiers and validated source coordinates leave
the reducer. See README.md for the optional structured diagnostic fields.
"""

from collections import Counter
import json
import re
import sys


JOBS = ("BUILD",)
STAGES = {k: ("BUILD", label) for k, label in {
    "claim": "Acquire bound task", "inspect": "Check immutable tree",
    "kernel": "Build Lean", "seal": "Request promotion"}.items()}
STEP_CODES = {"PIN_MISMATCH": STAGES["inspect"]}
SETUP = {"Retrieve compressed toolchain", "Check pinned release", "Cache Lean dependencies"}
# Old receipts and failed-run logs keep their original job layout.
LEGACY_JOBS = ("PREPARE", "DIFF", "KERNEL", "SEAL")
RESULTS = {"ADMIT": "ADMITTED", "REFUTE": "REFUTED", "PROVE": "PROVED",
           "REPLAY": "REPLAYED"}
CONTROLS = {"SORRY": "UNAPPROVED_PROOF", "TAMPER": "PIN_MISMATCH",
            "STALE": "SPENT_PROMOTION"}
LEGACY_STEP_CODES = {
    "PIN_MISMATCH": ("PREPARE", "Check immutable tree"),
    "REFERENCE_REJECTED": ("DIFF", "Replay independent references"),
    "UNAPPROVED_PROOF": ("KERNEL", "Check candidate grammar"),
    "SPENT_PROMOTION": ("SEAL", "Request one-time promotion"),
}
LEGACY_STAGES = {
    "claim": ("PREPARE", "Acquire bound task"),
    "inspect": LEGACY_STEP_CODES["PIN_MISMATCH"],
    "diff": LEGACY_STEP_CODES["REFERENCE_REJECTED"],
    "grammar": LEGACY_STEP_CODES["UNAPPROVED_PROOF"],
    "kernel": ("KERNEL", "Lake comparator paranoid and lake check"),
    "audit": ("SEAL", "Check all independent obligations"),
    "seal": LEGACY_STEP_CODES["SPENT_PROMOTION"],
}
LEGACY_SETUP = {
    "Install locked reference dependencies": "DIFF",
    "Retrieve compressed toolchain": "KERNEL",
    "Check pinned release and sandbox": "KERNEL",
    "Locked schema dependencies": "SEAL",
}
LOCKS = set("CONFLICT REVOKED IDENTITY_SCOPE IDENTITY_REJECTED RUN_BINDING "
            "STALE_BASELINE LEASE_BINDING PROOF_BINDING STALE_TASK STALE_TICKET "
            "UNTRUSTED_RUN NEGATIVE_CONTROL_ESCAPED".split())
COVER = set("GENERATION_BUDGET COVERAGE FIELD_MISSING SURVIVING_MUTATION "
            "RUN_SIZE SURVIVOR MISSING_WITNESS".split())
REFERENCE = set("RAW_TRACE EVENT_LENGTH CALLER_OR_ORDER ABI_LAYOUT Q128_OR_AUTHORITY "
                "RAW_READINGS EXTRA_CALL UNKNOWN_REVERT REFERENCE_PROJECTION "
                "REFERENCE_ENGINE PROJECTION_MISMATCH PROJECTION_BIJECTION "
                "EXECUTABLE_REFERENCE CONSTANT_BIJECTION".split())
VECTORS = set("CANDIDATE_DIFFERENCE ST_DOMAIN LQ_DOMAIN RT_DOMAIN PF_DOMAIN "
              "BAD_TEST_SET TEST_CAP TEST_INPUT TEST_ASSERTION".split())
GRAMMAR = {"FORBIDDEN_PROOF", "PROOF_CHARSET", "TARGET_HEADER_Admission.lean",
           "TARGET_HEADER_Proof.lean"}
CHECKS = set("SANDBOX_OR_VERDICT KERNEL_QUORUM CHECKER_SET TYPE_EQUIVALENCE "
             "TARGET_SET AXIOM_AUDIT INVALID_REPLAY UNLOCKED_IMPORT PROOF_DRIFT "
             "DEPENDENCY_PROFILE DEPENDENCY_LOCK DEPENDENCY_PIN DEPENDENCY_GRAPH "
             "DEPENDENCY_ARCHIVE DEPENDENCY_PATH DEPENDENCY_TREE LEAN_TOOLCHAIN "
             "REPORT_DRIFT VERDICT CANDIDATE_LINK".split())
TIME = {"TIMEOUT", "RED_CANCELLED", "RED_TIMED_OUT", "TimeoutExpired", "TimeoutError"}
TRANSPORT = {"URLError", "ConnectionError", "ConnectionResetError", "ECONNRESET",
             "EAI_AGAIN", "ENOTFOUND", "ETIMEDOUT", "NETWORK_ERROR"}
ENV = {"MANIFEST", "REMOTE_USER_REQUIRED", "FileNotFoundError", "JSONDecodeError",
       "MISSING_ARTIFACT", "DAMAGED_REPORT", "ENV_ERROR"}
OTHER = {"MISSING_OR_INVALID_SEAL", "MODEL_MISMATCH", "REFERENCE_REJECTED",
         "RED_FAILURE", "RED_ACTION_REQUIRED", "RED_STARTUP_FAILURE", "RED_STALE",
         "RED_SUCCESS", "RED_SKIPPED", "RED_NEUTRAL", "RED_UNKNOWN"}
ALLOWED = (LOCKS | COVER | REFERENCE | VECTORS | GRAMMAR | CHECKS | TIME | TRANSPORT |
           ENV | OTHER | set(RESULTS.values()) | set(LEGACY_STEP_CODES) |
           {"RED_" + j for j in JOBS + LEGACY_JOBS})
STATES = {"FAILED", "EXPIRED", "CERTIFIED", "PENDING", "QUEUED", "RUNNING",
          "CONFLICT", "REVOKED"}
VARIANTS = set(CONTROLS) | {"NORMAL", "DIFF"}
RUN = re.compile(r"[1-9][0-9]{0,19}")
SOURCE = re.compile(r"(Solution|Frozen|Challenge|JudgeImports)\.lean:([1-9][0-9]{0,5}):([0-9]{1,6}): error(?:[: ].*)?")
HTTP = re.compile(r"(?:(?:DISPATCH_)?(?:GITHUB_)?HTTP_|HTTP )([45][0-9]{2})(?: ([A-Z0-9_]{1,65}))?")
LAKE = re.compile(r"LAKE_STATUS_(-?[0-9]{1,3})")


def object_only(pairs):
    value = {}
    for key, item in pairs:
        if key in value:
            raise ValueError("duplicate field")
        value[key] = item
    return value


def decode(text):
    def reject(_):
        raise ValueError("invalid number")
    return json.loads(text, object_pairs_hook=object_only, parse_constant=reject)


def public_id(raw):
    if type(raw) not in (int, str):
        return None
    value = str(raw)
    return value if RUN.fullmatch(value) else None


def known(value, choices):
    return value if isinstance(value, str) and value in choices else None


def safe_reason(raw):
    if not isinstance(raw, str) or len(raw) > 4096:
        return None
    token = raw.split(" ", 1)[0]
    if token in {"MODEL_MISMATCH", "REFERENCE_ENGINE", "SURVIVING_MUTATION", "MANIFEST"}:
        return token
    match = HTTP.fullmatch(raw)
    if match:
        status, detail = match.groups()
        return detail if detail in LOCKS or detail == "SPENT_PROMOTION" else "HTTP_" + status
    return raw if LAKE.fullmatch(raw) or raw in ALLOWED else None


def source_location(error, phase, ev):
    """First four Solution lines are trusted. Count newline separators exactly."""
    if not isinstance(error, str) or len(error) > 4096:
        return None
    match = SOURCE.fullmatch(error)
    if not match:
        return None
    stem, line, column = match.groups()
    line = int(line)
    loc = dict(file=stem + ".lean", line=line, column=int(column))
    if stem != "Solution" or line <= 4:
        loc["part"] = "trusted"
        return loc
    offset = line - 4
    for part in (["Admission"] if phase == "ADMIT" else ["Admission", "Proof"]):
        count = ev.get(part.lower() + "_newlines")
        if type(count) is not int or not 0 <= count < 30000:
            return loc
        if offset <= count + 1:
            loc.update(part=part + ".lean", local_line=offset)
            return loc
        offset -= count + 1
    loc["part"] = "generated"
    return loc


def route_run(row, active=None, duplicate=False):
    """Return an advisory owner and cause. This function never authorizes a retry."""
    row = row if isinstance(row, dict) else {}
    claim = row.get("claim")
    if not isinstance(claim, str) or not re.fullmatch(r"[A-Z][A-Z0-9_-]{1,12}", claim):
        claim = None
    phase = known(row.get("phase"), RESULTS)
    variant = known(row.get("variant"), VARIANTS)
    state = known(row.get("state"), STATES)
    code = safe_reason(row.get("code"))
    run = public_id(row.get("run"))
    attempt = row.get("attempt")
    if type(attempt) is not int or attempt not in (1, 2):
        attempt = None
    out = dict(run=run, claim=claim, phase=phase, variant=variant, state=state,
               code=code, attempt=attempt)
    if active is not None and run:
        out["active_result"] = run in active

    def result(cause, owner="JUDGE", *also):
        out.update(cause=cause, owner=owner, consult=list(also))
        reviewable = cause in {"ENV_ERROR", "TRANSPORT", "TIMEOUT"} or (
            cause == "BUILD_ERROR" and owner in {"admission", "solver"})
        if reviewable and variant == "NORMAL":
            out["retry"] = {1: "CHECK_LINEAGE_AND_BUDGET", 2: "LIMIT_REACHED"}.get(attempt, "HOLD")
        else:
            out["retry"] = "NONE"
        return out

    if state in {"REVOKED", "CONFLICT"} or code in LOCKS:
        return result("LOCKED")
    if (not all((claim, phase, state, variant)) or duplicate
            or (row.get("run") is not None and not run)):
        return result("BAD_METADATA")
    ev = row.get("evidence", {})
    if not isinstance(ev, dict) or (ev and (not run or public_id(ev.get("run")) != run)):
        return result("UNBOUND_EVIDENCE")
    reason = safe_reason(ev.get("reason")) or known(ev.get("type"), TIME | TRANSPORT | ENV)
    stage = known(ev.get("stage"), LEGACY_STAGES)
    if reason:
        out["detail"] = reason
    if reason in LOCKS:
        return result("LOCKED")
    if ev and not stage:
        return result("BAD_METADATA")
    jobs = row.get("jobs")
    if isinstance(jobs, str) and jobs != "ALL_GREEN":
        try:
            jobs = decode(jobs) if len(jobs) <= 4096 else False
        except (ValueError, RecursionError):
            return result("BAD_METADATA")
    if jobs is not None and jobs != "ALL_GREEN" and not isinstance(jobs, dict):
        return result("BAD_METADATA")
    by = jobs if isinstance(jobs, dict) else {}
    build = "BUILD" in by or code == "RED_BUILD"
    layout = JOBS if build else LEGACY_JOBS
    if by and not by.keys() <= {*layout, "failedStep"}:
        return result("BAD_METADATA")
    failed = [job for job in layout if by.get(job) in ("failure", "timed_out", "cancelled")]
    step = by.get("failedStep")
    if step is not None and not isinstance(step, str):
        return result("BAD_METADATA")
    if state in {"RUNNING", "QUEUED", "PENDING"}:
        if (row.get("code") is not None or failed or ev or row.get("finished") is not None
                or out.get("active_result")):
            return result("CONTRADICTORY")
        return result("IN_FLIGHT", None)
    if "finished" in row and (type(row["finished"]) is not int or row["finished"] <= 0):
        return result("CONTRADICTORY")
    if state == "CERTIFIED":
        if (variant != "NORMAL" or code != RESULTS[phase] or not run or ev or
                (by and any(by.get(j) != "success" for j in layout))):
            return result("CONTRADICTORY")
        return result("CERTIFIED_RECORD", None)
    if jobs == "ALL_GREEN" or out.get("active_result") or code in RESULTS.values():
        return result("CONTRADICTORY")
    mapped = (STEP_CODES if build else LEGACY_STEP_CODES).get(code)
    job = mapped[0] if mapped else next((j for j in layout if code == "RED_" + j), None)
    if code in {"MODEL_MISMATCH", "REFERENCE_REJECTED"}:
        job = "DIFF"
    if ((failed and job and failed[0] != job) or (mapped and step and mapped[1] != step)
            or (by and job and job in by and by[job] != "failure")):
        return result("CONTRADICTORY")
    job = job or (failed[0] if failed else None)
    if stage:
        if build and stage not in STAGES:
            return result("BAD_METADATA")
        expected_job, expected_step = (STAGES if build else LEGACY_STAGES)[stage]
        if ((job and job != expected_job) or (step and step != expected_step)
                or (mapped and mapped[1] != expected_step)):
            return result("CONTRADICTORY")
        job = expected_job
    if job:
        out["job"] = job
    if len(failed) > 1:
        out["other_failed_jobs"] = failed[1:]
    if variant != "NORMAL":
        expected = CONTROLS.get(variant)
        allowed = {"SORRY": {"FORBIDDEN_PROOF"}, "TAMPER": {"PIN_MISMATCH"},
                   "STALE": {"SPENT_PROMOTION"}}
        if (mapped and expected and state == "FAILED" and run and attempt and claim == "ST" and phase == "REFUTE"
                and code == expected and (not ev or reason in allowed[variant])
                and "lake_exit" not in ev and "lean_error" not in ev
                and (jobs is None or (failed == [job] and step == mapped[1] and all(
                    by.get(j) == ("success" if layout.index(j) < layout.index(job) else "skipped")
                    for j in layout if j != job)))):
            return result("EXPECTED_CONTROL", None)
        return result("CONTROL_REVIEW", "JUDGE", "controller")

    # The public Worker reason can name an entire step. Refine only from bound fields.
    signal = reason or code
    lake = LAKE.fullmatch(signal or "")
    status = int(lake[1]) if lake else None
    if "lake_exit" in ev:
        num = ev["lake_exit"]
        if (stage != "kernel" or type(num) is not int or not -255 <= num <= 255
                or (lake and num != status)):
            return result("CONTRADICTORY")
        status = num
    loc = source_location(ev.get("lean_error"), phase, ev)
    if loc:
        out["source"] = loc
    if status is not None:
        out["lake_exit"] = status
    if (loc and stage != "kernel") or (status is not None and job not in ("BUILD", "KERNEL")):
        return result("CONTRADICTORY")
    if state == "EXPIRED" or signal in TIME or code in TIME or status == 124:
        return result("TIMEOUT", "controller", "JUDGE")
    if status is not None and status not in {1, 2}:
        return result("UNRESOLVED_EXIT")
    if (signal in TRANSPORT or (signal or "").startswith("HTTP_5")
            or signal in {"HTTP_408", "HTTP_429"}):
        return result("TRANSPORT", "controller")
    if (signal or "").startswith("HTTP_4"):
        return result("REGISTRY_REJECTED", "controller", "JUDGE")
    if loc and (status == 2 or signal in CHECKS):
        return result("CONTRADICTORY")
    if signal in ENV or status == 2:
        return result("ENV_ERROR", "controller", "JUDGE")
    if step in (SETUP if build else LEGACY_SETUP) or (step and step.startswith(
            ("Run actions/download-artifact@", "Run actions/upload-artifact@", "Run actions/checkout@"))):
        if not build and step in LEGACY_SETUP and job != LEGACY_SETUP[step]:
            return result("CONTRADICTORY")
        return result("ENV_ERROR", "controller")
    builder = "admission" if phase == "ADMIT" else "solver"
    if signal == "MODEL_MISMATCH":
        return result("MODEL_MISMATCH", "R_MAP", "R_TRACE")
    if signal in COVER:
        return result("COVERAGE_OPEN", "R_TRACE", "R_MAP")
    if signal in VECTORS:
        return result("VECTOR_REVIEW", "R_TRACE", builder)
    if signal in REFERENCE or code == "REFERENCE_REJECTED":
        return result("REFERENCE_FAILURE", "R_TRACE")
    if signal in CHECKS:
        return result("REJECTED")
    if signal in GRAMMAR or code == "UNAPPROVED_PROOF":
        return result("GRAMMAR_REJECTED", "admission" if signal == "TARGET_HEADER_Admission.lean"
                      else builder, "JUDGE")
    if status == 1 and loc:
        owner = {"Admission.lean": "admission", "Proof.lean": "solver",
                 "generated": "R_TRACE", "trusted": "JUDGE"}.get(loc.get("part"), "JUDGE")
        return result("BUILD_ERROR", owner, *([] if owner == "JUDGE" else ["JUDGE"]))
    if job == "BUILD":
        return result("BUILD_REVIEW", "controller")
    if job == "KERNEL":
        return result("KERNEL_REVIEW")
    if job == "DIFF":
        return result("DIFF_REVIEW", "R_TRACE", "controller")
    if job == "PREPARE":
        return result("PREPARE_REVIEW", "controller", "JUDGE")
    if job == "SEAL" or code == "MISSING_OR_INVALID_SEAL":
        return result("SEAL_REVIEW", "JUDGE", "controller")
    return result("UNRESOLVED")


def reduce_state(value):
    if not isinstance(value, dict):
        raise ValueError("object required")
    if "runs" not in value:
        return route_run(value)
    rows = value["runs"]
    proofs = value.get("proofs", [])
    if not isinstance(rows, list) or not isinstance(proofs, list):
        raise ValueError("arrays required")
    active = None
    if "proofs" in value:
        if any(not isinstance(p, dict) or not public_id(p.get("run")) for p in proofs):
            raise ValueError("invalid proof run")
        active = {public_id(p["run"]) for p in proofs}
    ids = [public_id(r.get("run")) if isinstance(r, dict) else None for r in rows]
    occurrences = Counter(ids)
    routes = [route_run(row, active, bool(rid and occurrences[rid] > 1))
              for row, rid in zip(rows, ids)]
    asof = value.get("asof")
    return {"asof": asof if type(asof) is int and 0 <= asof < 10**11 else None,
            "runs": len(routes), "counts": dict(Counter(r["cause"] for r in routes)),
            "routes": routes}


if __name__ == "__main__":
    try:
        payload = sys.stdin.buffer.read(2097153)
        if len(payload) > 2097152:
            raise ValueError("oversized input")
        result = reduce_state(decode(payload))
    except (ValueError, TypeError, RecursionError, OverflowError):
        print('{"error":"INVALID_INPUT"}', file=sys.stderr)
        sys.exit(2)
    print(json.dumps(result, indent=2, ensure_ascii=False, allow_nan=False))
