"""One bounded evidence recovery pass. No dispatch, Git writes or network client.

Use a dedicated SQLite connection and the existing controller's
control(action, body) -> (status_code, decoded_object) transport. Public snapshots
and optional sanitized Worker briefs are supplied by the caller. See ARCHIVE.md.
"""
import json
import re
import sqlite3
import time

if __package__:
    from .action_routes import JOBS, LEGACY_JOBS, RESULTS, decode, public_id, route_run
else:
    from action_routes import JOBS, LEGACY_JOBS, RESULTS, decode, public_id, route_run


PHASES = {v: k for k, v in RESULTS.items()}
PENDING = {"QUEUED": 0, "RUNNING": 1, "PENDING": 2}
TERMINAL = {"CERTIFIED", "FAILED", "EXPIRED", "REVOKED", "CONFLICT"}
IDENTITY = ("claim", "phase", "variant", "attempt", "created")
BRIEF = ("claim", "phase", "variant", "state", "code", "attempt")
PIN_KEYS = ("run", "candidate", "result", "commit", "tree",
            "manifest_sha256", "files_sha256", "acknowledged")
RETRYABLE = {408, 425, 429, 500, 502, 503, 504}
RETRY_ERRORS = {"ARCHIVE_REF_NOT_FOUND", "ARCHIVE_ORIGINALS_UNAVAILABLE", "GITHUB_HTTP_404"}
STOP_ERRORS = {"ARCHIVE_DIVERGED", "ARCHIVE_PIN_REF_MISSING", "ARCHIVE_REF_MOVED",
               "ARCHIVE_REF_MOVED_AFTER_PIN", "ARCHIVE_MANIFEST_HASH", "ARCHIVE_RESULT_CHANGED",
               "ARCHIVE_JOBS", "ARCHIVE_NOT_CERTIFIED", "ARCHIVE_BINDING", "ARCHIVE_ZIP_HASH"}
RESULT = re.compile(r"R[0-9a-f]{32}")


class Hold(Exception):
    """Closed diagnostic labels only. Never propagate response bodies into output."""


class Transient(Hold):
    pass


def need(condition, label="UNBOUND_EVIDENCE"):
    if not condition:
        raise Hold(label)


def number(x):
    return type(x) is int and 0 < x < 10**11


def hexid(x, size=40):
    return isinstance(x, str) and len(x) == size and re.fullmatch("[0-9a-f]+", x)


def unique(rows, *, allow_null=False):
    """Reject the complete ambiguous input before any control request."""
    if not isinstance(rows, list):
        raise ValueError("array required")
    index, unbound = {}, []
    for entry in rows:
        if not isinstance(entry, dict):
            raise ValueError("record required")
        rid = public_id(entry.get("run"))
        if allow_null and "run" in entry and entry["run"] is None:
            unbound.append(entry)
        elif not rid or rid in index:
            raise ValueError("missing or duplicate run")
        else:
            index[rid] = entry
    return index, unbound


def public_index(snapshot):
    """Index active proofs independently of the truncated recent runs window."""
    if not isinstance(snapshot, dict) or not number(snapshot.get("asof")):
        raise ValueError("snapshot time required")
    runs, unbound = unique(snapshot.get("runs"), allow_null=True)
    proofs, _ = unique(snapshot.get("proofs"))
    seen = set()
    for rid, proof in proofs.items():
        result = proof.get("id")
        if result is not None:
            if not isinstance(result, str) or not RESULT.fullmatch(result) or result in seen:
                raise ValueError("invalid or duplicate result")
            seen.add(result)
        if rid not in runs:
            polarity = proof.get("polarity")
            runs[rid] = dict(run=rid, claim=proof.get("claim"), state="CERTIFIED",
                             variant="NORMAL", code=polarity, phase=PHASES.get(polarity)
                             if isinstance(polarity, str) else None)
    return runs, proofs, unbound


def _attempt_jobs(run, *, baseline, conclusion, listing):
    rid = public_id(run)
    need(rid and hexid(baseline) and conclusion in ("success", "failure"))
    need(isinstance(listing, dict) and type(listing.get("total_count")) is int)
    layout = JOBS if listing["total_count"] == 1 else LEGACY_JOBS
    jobs = listing.get("jobs")
    need(isinstance(jobs, list) and len(jobs) == len(layout) == listing["total_count"])
    by, failures = {}, []
    for job in jobs:
        need(isinstance(job, dict) and job.get("name") in layout
             and job["name"] not in by and public_id(job.get("run_id")) == rid
             and job.get("head_sha") == baseline and job.get("status") == "completed"
             and type(job.get("run_attempt", 1)) is int and job.get("run_attempt", 1) == 1)
        name, outcome = job["name"], job.get("conclusion")
        need(outcome in ("success", "failure", "skipped"))
        by[name] = outcome
        steps = job.get("steps", [])
        need(isinstance(steps, list) and all(isinstance(s, dict) for s in steps))
        bad = [s for s in steps if s.get("conclusion") == "failure"]
        if outcome == "failure":
            need(len(bad) == 1 and bad[0].get("status") == "completed")
            step = bad[0].get("name")
            need(isinstance(step, str) and step in
                 ("Check immutable tree", "Check candidate grammar", "Request one-time promotion"))
            failures.append((name, step))
        else:
            need(not bad)
    if conclusion == "success":
        need(all(by[j] == "success" for j in layout))
        return "ALL_GREEN"
    need(len(failures) == 1)
    failed, by["failedStep"] = failures[0]
    need(all(by[name] == ("success" if i < layout.index(failed) else "skipped")
             for i, name in enumerate(layout) if name != failed))
    return by


def attempt_brief(row, workflow, listing):
    """Build a run-bound brief from an already-authenticated workflow and attempt-1 jobs."""
    need(isinstance(row, dict) and isinstance(workflow, dict))
    rid = public_id(row.get("run"))
    need(rid and rid == public_id(workflow.get("id"))
         and workflow.get("status") == "completed" and workflow.get("head_branch") == "main"
         and workflow.get("event") == "workflow_dispatch"
         and workflow.get("path") == ".github/workflows/verify.yml"
         and type(workflow.get("run_attempt")) is int and workflow["run_attempt"] == 1)
    jobs = _attempt_jobs(rid, baseline=workflow.get("head_sha"),
                         conclusion=workflow.get("conclusion"), listing=listing)
    brief = {"run": rid, "jobs": jobs, **{key: row.get(key) for key in BRIEF}}
    route = route_run(brief)
    need(route["attempt"] and route["cause"] in ("CERTIFIED_RECORD", "EXPECTED_CONTROL")
         and (route["cause"] == "CERTIFIED_RECORD") == (jobs == "ALL_GREEN"))
    return brief


def checked_brief(row, brief):
    need(isinstance(brief, dict) and public_id(brief.get("run")) == public_id(row["run"])
         and all(brief.get(k) == row.get(k) for k in BRIEF)
         and type(brief.get("attempt")) is int and "jobs" in brief and brief["jobs"] is not None)
    jobs = brief["jobs"]
    if isinstance(jobs, str) and jobs != "ALL_GREEN":
        need(len(jobs) <= 4096, "JOB_MISMATCH")
        try:
            jobs = decode(jobs)
        except (ValueError, RecursionError):
            raise Hold("JOB_MISMATCH") from None
    need(jobs == "ALL_GREEN" or (isinstance(jobs, dict) and set(jobs) in
         ({*JOBS, "failedStep"}, {*LEGACY_JOBS, "failedStep"})),
         "JOB_MISMATCH")
    return {**row, "jobs": jobs}


class EvidenceRetry:
    """SQLite journal for restart-safe archive correlation. One caller per connection."""

    def __init__(self, db, control, *, limit=6):
        if not isinstance(db, sqlite3.Connection) or db.in_transaction:
            raise ValueError("dedicated SQLite connection required")
        if type(limit) is not int or not 1 <= limit <= 12:
            raise ValueError("retry limit")
        self.db, self.control, self.limit = db, control, limit
        db.row_factory = sqlite3.Row
        with db:
            db.execute("""CREATE TABLE IF NOT EXISTS evidence_retry (
                run TEXT PRIMARY KEY NOT NULL, claim TEXT NOT NULL, phase TEXT NOT NULL,
                variant TEXT NOT NULL, attempt INTEGER, created INTEGER, seen INTEGER NOT NULL,
                state TEXT NOT NULL, code TEXT, result TEXT UNIQUE, candidate TEXT, observed TEXT,
                manifest TEXT, pin TEXT, tries INTEGER NOT NULL DEFAULT 0,
                due INTEGER NOT NULL DEFAULT 0, checkpoint TEXT)""")
            db.execute("""CREATE TABLE IF NOT EXISTS expected_archive (
                run TEXT PRIMARY KEY NOT NULL, result TEXT UNIQUE NOT NULL, candidate TEXT NOT NULL,
                observed TEXT UNIQUE NOT NULL, manifest TEXT NOT NULL)""")
            db.execute("""CREATE TABLE IF NOT EXISTS evidence_snapshot (
                id INTEGER PRIMARY KEY CHECK(id=1), asof INTEGER NOT NULL)""")

    def expect(self, receipt):
        """Durably record the submitted commit even before a fresh public snapshot arrives."""
        rid = public_id(receipt.get("run")) if isinstance(receipt, dict) else None
        need(rid and receipt["run"] == rid and isinstance(receipt.get("result"), str)
             and RESULT.fullmatch(receipt["result"]) and hexid(receipt.get("commit"))
             and hexid(receipt.get("candidate")) and receipt["candidate"] != receipt["commit"]
             and hexid(receipt.get("manifest_sha256"), 64), "EXPECTED_BINDING")
        values = (rid, receipt["result"], receipt["candidate"], receipt["commit"],
                  receipt["manifest_sha256"])
        with self.db:
            self.db.execute("INSERT OR IGNORE INTO expected_archive VALUES(?,?,?,?,?)", values)
            saved = self.db.execute("SELECT * FROM expected_archive WHERE run=?", (rid,)).fetchone()
            need(saved and tuple(saved) == values, "ARCHIVE_DIVERGED")
            need(not self.db.execute("""SELECT 1 FROM evidence_retry
                WHERE run<>? AND (result=? OR observed=?)""",
                (rid, saved["result"], saved["observed"])).fetchone(), "ARCHIVE_DIVERGED")
            prior = self._record(rid)
            need(not prior or all(prior[k] in (None, saved[k]) for k in saved.keys()),
                 "ARCHIVE_DIVERGED")

    def resume(self, run):
        """Reset only transport backoff after an operator resolves a persistent issue."""
        rid = public_id(run)
        need(rid and self._record(rid), "UNKNOWN_RUN")
        with self.db:
            self.db.execute("""UPDATE evidence_retry SET tries=0,due=0,
                checkpoint=CASE WHEN checkpoint='HOLD' THEN NULL ELSE checkpoint END
                WHERE run=?""", (rid,))

    def _record(self, rid):
        return self.db.execute("SELECT * FROM evidence_retry WHERE run=?", (rid,)).fetchone()

    def _observe(self, row, asof, result):
        rid = row["run"]
        with self.db:
            self.db.execute("""INSERT OR IGNORE INTO evidence_retry
                (run,claim,phase,variant,attempt,created,seen,state,code)
                VALUES(?,?,?,?,?,?,?,?,?)""",
                (rid, *(row.get(k) for k in IDENTITY), asof, row["state"], row["code"]))
            old = self._record(rid)
            need(old["seen"] <= asof, "STALE_SNAPSHOT")
            need(all(old[key] is None or row.get(key) is None or old[key] == row[key]
                     for key in IDENTITY), "RUN_REBOUND")
            if old["state"] in TERMINAL:
                need((row["state"], row["code"]) == (old["state"], old["code"]), "STATE_REPLAY")
            else:
                need(PENDING.get(row["state"], 3) >= PENDING[old["state"]], "STATE_REPLAY")
            if result is not None:
                need(old["result"] in (None, result), "RESULT_REBOUND")
                need(not self.db.execute("SELECT 1 FROM evidence_retry WHERE result=? AND run<>?",
                                         (result, rid)).fetchone(), "RESULT_REBOUND")
                need(not self.db.execute("""SELECT 1 FROM expected_archive
                    WHERE (result=? AND run<>?) OR (run=? AND result<>?)""",
                    (result, rid, rid, result)).fetchone(), "RESULT_REBOUND")
            self.db.execute("""UPDATE evidence_retry SET state=?,code=?,seen=?,
                attempt=coalesce(attempt,?),created=coalesce(created,?),result=coalesce(result,?)
                WHERE run=?""", (row["state"], row["code"], asof, row.get("attempt"),
                                 row.get("created"), result, rid))
        return self._record(rid)

    def _bind(self, rid, **pairs):
        # Commit the first observed identity *before* attempting the external POST.
        # Concurrent callers can repeat the same values, never replace them.
        names, values = list(pairs), list(pairs.values())
        if not set(names) <= {"candidate", "observed", "manifest", "pin"}:
            raise ValueError("journal fields")
        update = ",".join(k + "=?" for k in names)
        guard = " AND ".join("(" + k + " IS NULL OR " + k + "=?)" for k in names)
        with self.db:
            changed = self.db.execute("UPDATE evidence_retry SET " + update +
                                      " WHERE run=? AND " + guard, (*values, rid, *values))
            need(changed.rowcount == 1, "ARCHIVE_DIVERGED")
            if "observed" in pairs:
                need(not self.db.execute("""SELECT 1 FROM evidence_retry
                    WHERE observed=? AND run<>? UNION ALL SELECT 1 FROM expected_archive
                    WHERE observed=? AND run<>? LIMIT 1""",
                    (pairs["observed"], rid, pairs["observed"], rid)).fetchone(),
                    "ARCHIVE_DIVERGED")

    def _call(self, action, payload):
        try:
            reply = self.control(action, payload)
        except OSError:
            raise Transient("TRANSPORT") from None
        need(isinstance(reply, (tuple, list)) and len(reply) == 2, "REGISTRY_REJECTED")
        status, data = reply
        reason = data.get("error") if isinstance(data, dict) else None
        if isinstance(reason, str) and reason in STOP_ERRORS:
            raise Hold(reason)
        if isinstance(reason, str) and reason in RETRY_ERRORS:
            raise Transient(reason)
        if type(status) is int and status in RETRYABLE:
            raise Transient("TRANSPORT")
        need(type(status) is int and status == 200 and isinstance(data, dict)
             and "error" not in data, "REGISTRY_REJECTED")
        return data

    def _status(self, row):
        rid = row["run"]
        response = self._call("archive-status", {"run": rid})
        need(response.get("run") == rid and response.get("claim") == row["claim"]
             and response.get("phase") == row["phase"] and response.get("outcome") == row["code"]
             and response.get("branch") == "submit/evidence-" + rid
             and response.get("result") == row["result"] and hexid(response.get("candidate")),
             "STATUS_BINDING")
        need(response.get("active") is True, "INACTIVE")
        self._bind(rid, candidate=response["candidate"])
        return response

    def _pin(self, row, pin):
        need(isinstance(pin, dict) and all(k in pin for k in PIN_KEYS)
             and pin["run"] == row["run"] and pin["result"] == row["result"]
             and pin["candidate"] == row["candidate"] and pin["commit"] == row["observed"]
             and hexid(pin["tree"]) and hexid(pin["manifest_sha256"], 64)
             and hexid(pin["files_sha256"], 64) and number(pin["acknowledged"]), "PIN_BINDING")
        self._bind(row["run"], manifest=pin["manifest_sha256"],
                   pin=json.dumps([pin[k] for k in PIN_KEYS], separators=(",", ":")))

    def _archive(self, row, exhausted):
        rid = row["run"]
        expected = self.db.execute("SELECT * FROM expected_archive WHERE run=?", (rid,)).fetchone()
        if expected is not None:
            need(expected["result"] == row["result"], "EXPECTED_BINDING")
            self._bind(rid, candidate=expected["candidate"], observed=expected["observed"],
                       manifest=expected["manifest"])
        data = self._status(row)
        state, commit = data.get("status"), data.get("observed")
        if state == "REF_NOT_FOUND":
            need(data.get("pin") is None and commit is None and not self._record(rid)["pin"],
                 "PIN_MISSING")
            raise Transient("AWAIT_ARCHIVE")
        if state in ("DIVERGED", "PIN_REF_MISSING"):
            raise Hold(state)
        need(state in ("NEEDS_ACK", "PIN_MATCH") and hexid(commit)
             and commit != data["candidate"], "STATUS_BINDING")
        self._bind(rid, observed=commit)
        row = self._record(rid)
        if state == "NEEDS_ACK":
            need(data.get("pin") is None and row["pin"] is None, "PIN_MISSING")
            need(not exhausted, "RETRY_LIMIT")
            need(row["checkpoint"] != "HOLD", "ACK_HELD")
            request = dict(run=rid, candidate=row["candidate"], result=row["result"], commit=commit)
            if row["manifest"]:
                request["manifest_sha256"] = row["manifest"]
            try:
                ack = self._call("archive-ack", request)
                need(ack.get("status") == "VERIFIED" and ack.get("branch") == data["branch"],
                     "ACK_BINDING")
                self._pin(row, ack.get("pin"))
            except Transient:
                raise
            except Hold:
                with self.db:
                    self.db.execute("UPDATE evidence_retry SET checkpoint='HOLD' WHERE run=?", (rid,))
                raise
            # A lost response reaches this same status path on the next invocation.
            data = self._status(row)
            need(data.get("status") == "PIN_MATCH" and data.get("observed") == commit,
                 "ARCHIVE_DIVERGED")
        self._pin(row, data.get("pin"))
        return dict(status="ARCHIVED", commit=commit, result=row["result"])

    def _unit(self, rid, raw, proof, brief, asof, now):
        route = route_run(raw, {rid} if proof is not None else set())
        need(route["cause"] not in ("BAD_METADATA", "CONTRADICTORY", "UNBOUND_EVIDENCE"),
             "CONTRADICTORY")
        row = {k: route[k] for k in ("run", *BRIEF)}
        need(row["claim"] and row["phase"] and row["variant"] and row["state"]
             and row["run"] == rid, "BAD_METADATA")
        if "attempt" in raw:
            need(row["attempt"] is not None, "BAD_METADATA")
        if "created" in raw:
            need(number(raw["created"]) and raw["created"] <= asof, "BAD_METADATA")
            row["created"] = raw["created"]
        if "finished" in raw and raw["finished"] is not None:
            need(number(raw["finished"]) and row.get("created", 0) <= raw["finished"] <= asof,
                 "BAD_METADATA")
        if proof is not None:
            need(row["state"] == "CERTIFIED" and row["variant"] == "NORMAL"
                 and row["code"] == RESULTS[row["phase"]], "CONTRADICTORY")
            need(proof.get("claim") == row["claim"] and proof.get("polarity") == row["code"]
                 and proof.get("id") is not None and proof.get("active", 1) == 1
                 and proof.get("mismatch", 0) == 0 and proof.get("roles", 7) == 7,
                 "PROOF_BINDING")
        current = self._observe(row, asof, proof["id"] if proof else None)
        if row["state"] in PENDING:
            return {"status": "IN_FLIGHT"}
        if row["state"] != "CERTIFIED":
            if route["cause"] != "EXPECTED_CONTROL":
                return {"status": "REVIEW", "cause": route["cause"]}
            need(raw.get("code") == row["code"], "CONTROL_MISMATCH")
            if brief is None and current["checkpoint"] != "EXPECTED_FAILURE":
                return {"status": "AWAIT_FAILED_JOBS"}
            if brief is not None:
                try:
                    full = checked_brief(row, brief)
                    need(route_run(full)["cause"] == "EXPECTED_CONTROL", "CONTROL_MISMATCH")
                except Hold:
                    with self.db:
                        self.db.execute("""UPDATE evidence_retry SET checkpoint='CONTROL_REVIEW'
                            WHERE run=?""", (rid,))
                    raise
                with self.db:
                    self.db.execute("""UPDATE evidence_retry SET checkpoint='EXPECTED_FAILURE'
                        WHERE run=?""", (rid,))
            return dict(status="EXPECTED_FAILURE", job=route["job"], code=row["code"])
        if proof is None:
            return {"status": "NO_ACTIVE_PROOF"}
        if brief is not None:
            full = checked_brief(row, brief)
            need(full["jobs"] == "ALL_GREEN", "JOB_MISMATCH")
            if "head" in brief:
                need(hexid(brief["head"]), "JOB_MISMATCH")
                self._bind(rid, candidate=brief["head"])
        if now < current["due"]:
            return dict(status="DEFERRED", due=current["due"])
        try:
            out = self._archive(current, current["tries"] >= self.limit)
        except Transient as exc:
            tries = min(self.limit, current["tries"] + 1)
            due = now + min(300, 15 * 2**(tries - 1))
            with self.db:
                self.db.execute("""UPDATE evidence_retry SET tries=?,due=?,
                    checkpoint=CASE WHEN checkpoint='HOLD' THEN checkpoint ELSE ? END
                    WHERE run=? AND tries=?""", (tries, due, str(exc), rid, current["tries"]))
            if tries >= self.limit:
                return dict(status="RETRY_LIMIT", cause=str(exc))
            return dict(status=str(exc), due=due)
        with self.db:
            self.db.execute("""UPDATE evidence_retry SET tries=0,due=0,checkpoint='ARCHIVED'
                WHERE run=?""", (rid,))
        return out

    def sweep(self, snapshot, *, briefs=None, expected=None, now=None):
        """Do at most one POST acknowledgement per eligible run. Never sleep or dispatch."""
        now = int(time.time()) if now is None else now
        if not number(now):
            raise ValueError("clock")
        runs, proofs, unbound = public_index(snapshot)
        brief_map, _ = unique([] if briefs is None else briefs)
        expectations, _ = unique([] if expected is None else expected)
        asof = snapshot["asof"]
        with self.db:
            watermark = self.db.execute("""INSERT INTO evidence_snapshot VALUES(1,?)
                ON CONFLICT(id) DO UPDATE SET asof=excluded.asof
                WHERE excluded.asof>=evidence_snapshot.asof""", (asof,))
            if watermark.rowcount != 1:
                raise ValueError("stale snapshot")
        for receipt in expectations.values():
            self.expect(receipt)
        report = []
        for rid, raw in runs.items():
            try:
                out = self._unit(rid, raw, proofs.get(rid), brief_map.get(rid),
                                 asof, now)
            except Hold as exc:
                out = {"status": str(exc)}
            report.append({"run": rid, **out})
        for old in self.db.execute("SELECT run,state FROM evidence_retry ORDER BY run"):
            if old["run"] not in runs and old["state"] in (*PENDING, "CERTIFIED"):
                status = "WINDOW_GAP" if old["state"] in PENDING else "NO_ACTIVE_PROOF"
                report.append({"run": old["run"], "status": status})
        for item in self.db.execute("""SELECT run FROM expected_archive
                WHERE run NOT IN (SELECT run FROM evidence_retry) ORDER BY run"""):
            if item["run"] not in runs:
                report.append({"run": item["run"], "status": "AWAIT_PUBLIC_RUN"})
        return {"asof": asof, "unbound": len(unbound), "runs": report}
