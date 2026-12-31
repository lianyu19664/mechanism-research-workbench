"""Synthetic queue, HTTP metadata and SQLite state. No workflow or live transport."""
import copy
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

if __package__:
    from .action_routes import CONTROLS, LEGACY_JOBS as JOBS, LEGACY_STEP_CODES as STEP_CODES
    from .evidence_retry import EvidenceRetry, Hold, attempt_brief
else:
    from action_routes import CONTROLS, LEGACY_JOBS as JOBS, LEGACY_STEP_CODES as STEP_CODES
    from evidence_retry import EvidenceRetry, Hold, attempt_brief

RID = "80001"
CANDIDATE, COMMIT = "2"*40, "3"*40
RESULT = "R"+"b"*32
MANIFEST = "a"*64
BRANCH = "submit/evidence-" + RID
PIN = dict(run=RID, candidate=CANDIDATE, result=RESULT, commit=COMMIT, tree="7"*40,
           manifest_sha256=MANIFEST, files_sha256="f"*64, acknowledged=103)
RECEIPT = {k: PIN[k] for k in ("run", "result", "commit", "candidate", "manifest_sha256")}


def state(now=100, *, run=RID, code="ADMITTED", phase="ADMIT", variant="NORMAL",
          claim="ST", attempt=1, status="CERTIFIED", proofs=True, include=True):
    finished = now if status in ("FAILED", "CERTIFIED", "EXPIRED", "CONFLICT") else None
    row = dict(run=run, claim=claim, phase=phase, state=status, variant=variant, code=code,
               attempt=attempt, created=90, finished=finished)
    proof = dict(run=run, claim=claim, id=RESULT, polarity=code)
    return dict(asof=now, runs=[row] if include else [], proofs=[proof] if proofs else [])


def negative(variant, **changes):
    return state(**dict(dict(code=CONTROLS[variant], variant=variant, status="FAILED",
                             phase="REFUTE", proofs=False), **changes))


def workflow(variant=None, run=RID):
    return dict(id=int(run), status="completed", conclusion="failure" if variant else "success",
                run_attempt=1, head_branch="main", head_sha="1"*40, event="workflow_dispatch",
                path=".github/workflows/verify.yml")


def jobs(variant=None, run=RID):
    failed, step = STEP_CODES[CONTROLS[variant]] if variant else (None, None)
    data = []
    for i, job in enumerate(JOBS):
        outcome = ("failure" if job == failed else "skipped"
                   if failed and i > JOBS.index(failed) else "success")
        steps = [dict(name=step, conclusion="failure", status="completed")] if job == failed else []
        data.append(dict(name=job, run_id=int(run), head_sha="1"*40, status="completed",
                         run_attempt=1, conclusion=outcome, steps=steps))
    return dict(total_count=4, jobs=data[::-1])


class Control:
    def __init__(self):
        self.calls = []
        self.pin = None
        self.commit = COMMIT
        self.timeouts = 0
        self.after_post = None
        self.change = None
        self.active = True

    def __call__(self, action, body):
        self.calls.append((action, body))
        if self.timeouts:
            self.timeouts -= 1
            return 503, {"internal": "OMIT_THIS"}
        assert body["run"] == RID
        if action == "archive-status":
            assert set(body) == {"run"}
            status = ("PIN_MATCH" if self.pin else "NEEDS_ACK" if self.commit else "REF_NOT_FOUND")
            data = dict(run=RID, claim="ST", phase="ADMIT", outcome="ADMITTED", result=RESULT,
                        candidate=CANDIDATE, observed=self.commit, branch=BRANCH, status=status,
                        pin=copy.deepcopy(self.pin), active=self.active)
        else:
            assert action == "archive-ack"
            assert not self.pin
            assert body == dict(RECEIPT) or body == {k: v for k, v in RECEIPT.items()
                                                    if k != "manifest_sha256"}
            self.pin = dict(PIN)
            if self.after_post:
                self.after_post()
            data = dict(branch=BRANCH, status="VERIFIED", pin=copy.deepcopy(self.pin))
        if self.change:
            self.change(action, data)
        return 200, data


class RecoveryChecks(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir=Path(__file__).parent)
        self.path = str(Path(self.temp.name) / "journal.db")
        self.control = Control()
        self.open()

    def open(self, limit=6):
        self.db = sqlite3.connect(self.path)
        self.agent = EvidenceRetry(self.db, self.control, limit=limit)

    def restart(self, limit=6):
        self.db.close()
        self.open(limit)

    def tearDown(self):
        self.db.close()
        self.temp.cleanup()

    def once(self, snapshot=None, now=100, **options):
        return self.agent.sweep(snapshot or state(), now=now, **options)["runs"][0]

    def test_fresh_commit_and_repeat_without_duplicate_ack(self):
        self.assertEqual(self.once(expected=[RECEIPT]),
                         dict(run=RID, status="ARCHIVED", result=RESULT, commit=COMMIT))
        self.assertEqual([c[0] for c in self.control.calls],
                         ["archive-status", "archive-ack", "archive-status"])
        self.assertEqual(self.control.calls[1][1], RECEIPT)
        self.restart()
        self.assertEqual(self.once()["status"], "ARCHIVED")
        self.assertEqual(len(self.control.calls), 4)

    def test_remaining_active_proof_after_45_run_window(self):
        self.assertEqual(self.once(state(include=False))["status"], "ARCHIVED")
        self.assertEqual(self.once(state(101, include=False, proofs=False))["status"],
                         "NO_ACTIVE_PROOF")
        self.assertEqual(len(self.control.calls), 3)

    def test_explicit_inflight_identity_and_recovery(self):
        snapshot = state(code=None, status="RUNNING", proofs=False)
        self.assertEqual(self.once(snapshot, expected=[RECEIPT])["status"], "IN_FLIGHT")
        self.restart()
        self.assertEqual(self.once(state(101, proofs=False, include=False))["status"], "WINDOW_GAP")
        self.assertEqual(self.once(state(102, status="PENDING", code=None, proofs=False))["status"],
                         "IN_FLIGHT")
        self.assertEqual(self.once(state(103, code=None, status="RUNNING", proofs=False))["status"],
                         "STATE_REPLAY")
        self.assertEqual(len(self.control.calls), 0)
        self.assertEqual(self.once(state(104))["status"], "ARCHIVED")
        self.assertEqual(self.control.calls[1][1], RECEIPT)

    def test_before_run_id_and_before_public_visibility(self):
        snapshot = state(code=None, status="QUEUED", run=None, proofs=False)
        result = self.agent.sweep(snapshot, now=100, expected=[RECEIPT])
        self.assertEqual(result, dict(asof=100, unbound=1, runs=[
            dict(run=RID, status="AWAIT_PUBLIC_RUN")]))
        self.restart()
        self.assertEqual(self.once()["status"], "ARCHIVED")
        self.assertEqual(self.control.calls[1][1], RECEIPT)

    def test_lost_commit_response_after_final_permitted_retry(self):
        def lost():
            raise TimeoutError("OMIT_THIS")
        self.restart(limit=1)
        self.control.after_post = lost
        self.assertEqual(self.once()["status"], "RETRY_LIMIT")
        self.restart(limit=1)
        self.assertEqual(self.once(now=114)["status"], "DEFERRED")
        self.assertEqual(self.once(now=115)["status"], "ARCHIVED")
        self.assertEqual([c[0] for c in self.control.calls].count("archive-ack"), 1)

    def test_backoff_and_manual_resume_do_not_replace_commit(self):
        self.restart(limit=2)
        self.control.timeouts = 2
        self.assertEqual(self.once(expected=[RECEIPT]), dict(run=RID, status="TRANSPORT", due=115))
        self.assertEqual(self.once(now=114)["status"], "DEFERRED")
        self.assertEqual(self.once(now=115)["status"], "RETRY_LIMIT")
        self.assertEqual(self.once(now=145)["status"], "RETRY_LIMIT")
        self.assertFalse(any(c[0] == "archive-ack" for c in self.control.calls))
        self.agent.resume(RID)
        self.control.commit = "0"*40
        self.assertEqual(self.once(now=146)["status"], "ARCHIVE_DIVERGED")
        with self.assertRaises(Hold):
            self.agent.expect({**RECEIPT, "commit": self.control.commit})
        self.control.commit = COMMIT
        self.assertEqual(self.once(now=147)["status"], "ARCHIVED")

    def test_missing_ref_never_creates_branch(self):
        self.control.commit = None
        self.assertEqual(self.once()["status"], "AWAIT_ARCHIVE")
        self.control.commit = COMMIT
        self.assertEqual(self.once(now=115)["status"], "ARCHIVED")
        self.assertEqual([c[0] for c in self.control.calls],
                         ["archive-status", "archive-status", "archive-ack", "archive-status"])

    def test_no_rebinding_when_ack_times_out_before_remote_commit(self):
        calls = []
        def timeout(action, body):
            calls.append(action)
            if action == "archive-ack":
                raise ConnectionResetError("OMIT_THIS")
            return self.control(action, body)
        self.agent.control = timeout
        self.assertEqual(self.once()["status"], "TRANSPORT")
        self.restart()
        self.control.commit = "c"*40
        self.assertEqual(self.once(now=115)["status"], "ARCHIVE_DIVERGED")
        self.assertEqual(calls.count("archive-ack"), 1)
        self.assertFalse(self.control.pin)

    def test_divergence_and_reference_loss(self):
        self.once()
        for state_name in ("DIVERGED", "PIN_REF_MISSING"):
            self.control.change = lambda action, data: data.update(status=state_name)
            self.assertEqual(self.once()["status"], state_name)
        self.control.change = None
        self.control.pin = None
        self.assertEqual(self.once()["status"], "PIN_MISSING")
        self.assertEqual([c[0] for c in self.control.calls].count("archive-ack"), 1)

    def test_inactive_results_never_publish(self):
        self.control.active = False
        self.assertEqual(self.once()["status"], "INACTIVE")
        self.assertEqual(len(self.control.calls), 1)
        self.control.active = True
        self.control.after_post = lambda: setattr(self.control, "active", False)
        self.assertEqual(self.once()["status"], "INACTIVE")
        self.assertEqual(self.once(state(105, proofs=False))["status"], "NO_ACTIVE_PROOF")

    def test_ack_response_wrong_run_does_not_publish(self):
        def substitute(action, data):
            if action == "archive-ack":
                data["pin"]["run"] = "90001"
        self.control.change = substitute
        self.assertEqual(self.once()["status"], "PIN_BINDING")

    def test_status_identity_and_stale_pin(self):
        for k, val in (("claim", "RT"), ("phase", "PROVE"), ("run", "80002"),
                       ("result", "R"+"a"*32), ("outcome", "REFUTED"), ("candidate", "bad")):
            self.control.change = lambda action, data: data.update({k: val})
            self.assertEqual(self.once()["status"], "STATUS_BINDING")
        self.control.change = None
        self.assertEqual(self.once()["status"], "ARCHIVED")
        self.control.pin["files_sha256"] = "5"*64
        self.assertEqual(self.once()["status"], "ARCHIVE_DIVERGED")

    def test_duplicate_snapshot_fails_before_any_transport(self):
        for key in ("runs", "proofs"):
            snapshot = state()
            snapshot[key].append(snapshot[key][0].copy())
            with self.assertRaises(ValueError):
                self.once(snapshot)
        snapshot = state()
        snapshot["proofs"].append({**snapshot["proofs"][0], "run": "80002"})
        with self.assertRaises(ValueError):
            self.once(snapshot)
        self.assertFalse(self.control.calls)

    def test_phase_and_proof_correlation(self):
        for change in [dict(claim="RT"), dict(polarity="REFUTED"), dict(id=None)]:
            snapshot = state()
            snapshot["proofs"][0].update(change)
            self.assertEqual(self.once(snapshot)["status"], "PROOF_BINDING")
        snapshot = state()
        snapshot["runs"][0]["state"] = "FAILED"
        self.assertEqual(self.once(snapshot)["status"], "CONTRADICTORY")
        self.assertFalse(self.control.calls)

    def test_prior_run_cannot_be_replayed_or_rebound(self):
        self.once(state(102))
        self.control.calls.clear()
        with self.assertRaises(ValueError):
            self.once(state(101))
        for row in [state(103, claim="RT"), state(103, attempt=2)]:
            self.assertEqual(self.once(row)["status"], "RUN_REBOUND")
        self.assertEqual(self.once(state(104, code=None, status="PENDING", proofs=False))["status"],
                         "STATE_REPLAY")
        snapshot = state(105)
        snapshot["proofs"][0]["id"] = "R"+"9"*32
        self.assertEqual(self.once(snapshot)["status"], "RESULT_REBOUND")
        self.assertFalse(self.control.calls)

    def test_proof_in_different_run_with_same_claim_cannot_bind(self):
        self.once()
        self.control.calls.clear()
        self.assertEqual(self.once(state(101, run="80002"))["status"], "RESULT_REBOUND")
        self.assertFalse(self.control.calls)

    def test_pending_receipt_cannot_be_used_by_a_different_public_run(self):
        self.agent.expect(RECEIPT)
        self.restart()
        self.assertEqual(self.once(state(101, run="80002"))["status"], "RESULT_REBOUND")
        self.assertFalse(self.control.calls)
        self.assertEqual(self.once(state(102))["status"], "ARCHIVED")

    def test_receipts_cannot_reuse_an_already_observed_run_or_commit(self):
        self.once()
        with self.assertRaises(Hold):
            self.agent.expect({**RECEIPT, "run": "80002", "result": "R"+"5"*32})
        with self.assertRaises(Hold):
            self.agent.expect({**RECEIPT, "run": "80002", "commit": "8"*40})
        self.assertEqual(self.db.execute("SELECT count(*) FROM expected_archive").fetchone()[0], 0)

    def test_conflicting_brief_revokes_cached_expected_failure(self):
        snap = negative("STALE")
        valid = attempt_brief(snap["runs"][0], workflow("STALE"), jobs("STALE"))
        self.assertEqual(self.once(snap, briefs=[valid])["status"], "EXPECTED_FAILURE")
        bad = {**valid, "jobs": {**valid["jobs"], "KERNEL": "failure"}}
        self.assertEqual(self.once(snap, briefs=[bad])["status"], "CONTROL_MISMATCH")
        self.restart()
        self.assertEqual(self.once(snap)["status"], "AWAIT_FAILED_JOBS")
        self.assertEqual(self.once(snap, briefs=[valid])["status"], "EXPECTED_FAILURE")

    def test_expected_failures_require_complete_worker_jobs(self):
        records, briefs = [], []
        for i, variant in enumerate(CONTROLS):
            row = negative(variant, run=str(int(RID)+i))["runs"][0]
            summary = attempt_brief(row, workflow(variant, row["run"]),
                                    jobs(variant, row["run"]))["jobs"]
            records.append(row)
            briefs.append({**row, "jobs": json.dumps(summary), "ignored": "OMIT_THIS"})
        snapshot = dict(asof=100, runs=records, proofs=[])
        pending = self.agent.sweep(snapshot)["runs"]
        self.assertEqual([r["status"] for r in pending], ["AWAIT_FAILED_JOBS"]*3)
        done = self.agent.sweep(snapshot, briefs=briefs[::-1])["runs"]
        self.assertEqual([r["status"] for r in done], ["EXPECTED_FAILURE"]*3)
        self.assertEqual([r["job"] for r in done], ["KERNEL", "PREPARE", "SEAL"])
        self.restart()
        self.assertEqual(self.agent.sweep(snapshot)["runs"], done)
        self.assertNotIn("OMIT_THIS", json.dumps(done))
        self.assertNotIn("OMIT_THIS", "\n".join(self.db.iterdump()))
        self.assertFalse(self.control.calls)

    def test_misdirected_failure_steps_and_jobs_block(self):
        snapshot = negative("SORRY")
        full = snapshot["runs"][0]
        valid = attempt_brief(full, workflow("SORRY"), jobs("SORRY"))["jobs"]
        for change in [dict(failedStep="Check immutable tree"), dict(DIFF="skipped"),
                       dict(SEAL="success"), dict(KERNEL="success"), dict(PREPARE="failure")]:
            self.assertEqual(self.once(snapshot, briefs=[{**full, "jobs": {**valid, **change}}])
                             ["status"], "CONTROL_MISMATCH")
        for change in [dict(claim="RT"), dict(attempt=2), dict(phase="ADMIT"), dict(code=None)]:
            self.assertEqual(self.once(snapshot, briefs=[{**full, **change, "jobs": valid}])
                             ["status"], "UNBOUND_EVIDENCE")
        self.assertFalse(self.control.calls)

    def test_normal_failure_and_unexpected_control_do_not_ack(self):
        for row in [state(status="FAILED", code="RED_KERNEL", proofs=False),
                    negative("TAMPER", code="RED_PREPARE", run="80002")]:
            self.assertEqual(self.once(row)["status"], "REVIEW")
        self.assertFalse(self.control.calls)

    def test_success_job_brief_requires_green_and_bound_candidate(self):
        full = state()["runs"][0]
        self.assertEqual(self.once(briefs=[{**full, "jobs": {}}])["status"], "JOB_MISMATCH")
        self.assertFalse(self.control.calls)
        valid = attempt_brief(full, workflow(), jobs())["jobs"]
        self.assertEqual(self.once(briefs=[{**full, "jobs": valid, "head": CANDIDATE}])
                         ["status"], "ARCHIVED")

    def test_attempt_jobs_bound_to_one_run_and_exact_failure_step(self):
        for key, val in [("run_id", 81234), ("head_sha", "f"*40), ("run_attempt", 2),
                         ("name", "SEAL"), ("status", "in_progress"),
                         ("conclusion", "success"), ("steps", []), ("run_attempt", True)]:
            data = jobs("SORRY")
            data["jobs"][1][key] = val
            with self.assertRaises(Hold):
                attempt_brief(negative("SORRY")["runs"][0], workflow("SORRY"), data)
        for path in ("total_count", "jobs"):
            data = jobs()
            del data[path]
            with self.assertRaises(Hold):
                attempt_brief(state()["runs"][0], workflow(), data)



    def test_attempt_rejects_wrong_workflow_and_record(self):
        row = negative("TAMPER")["runs"][0]
        for changes in (dict(id=80002), dict(path="other"), dict(status="queued"),
                        dict(run_attempt=2), dict(conclusion="success"), dict(event="push"),
                        dict(head_sha="9"*40), dict(head_branch="submit/example")):
            with self.assertRaises(Hold):
                attempt_brief(row, {**workflow("TAMPER"), **changes}, jobs("TAMPER"))
        with self.assertRaises(Hold):
            attempt_brief(row, workflow("TAMPER"), jobs("SORRY"))
        with self.assertRaises(Hold):
            attempt_brief(row, workflow("TAMPER"), jobs("TAMPER", "90001"))

    def test_explicit_nontransient_rejection_is_held_after_restart(self):
        def rejected(action, body):
            if action == "archive-ack":
                return 409, {"error": "ARCHIVE_ZIP_HASH", "message": "OMIT_THIS"}
            return self.control(action, body)
        self.agent.control = rejected
        self.assertEqual(self.once()["status"], "ARCHIVE_ZIP_HASH")
        self.restart()
        self.assertEqual(self.once()["status"], "ACK_HELD")
        self.assertFalse(self.control.pin)
        self.agent.resume(RID)
        self.assertEqual(self.once()["status"], "ARCHIVED")

    def test_receipt_excludes_corrupted_active_proofs(self):
        for changes in [dict(active=0), dict(mismatch=1), dict(roles=6)]:
            snapshot = state()
            snapshot["proofs"][0].update(changes)
            self.assertEqual(self.once(snapshot)["status"], "PROOF_BINDING")
        self.assertFalse(self.control.calls)

    def test_no_resurrection_across_empty_snapshots(self):
        self.once()
        self.once(state(106, include=False, proofs=False))
        with self.assertRaises(ValueError):
            self.once(state(105))

    def test_unknown_job_or_duplicate_key_is_not_a_valid_control(self):
        snap = negative("SORRY")
        row = snap["runs"][0]
        brief = attempt_brief(row, workflow("SORRY"), jobs("SORRY"))
        bad = {**brief["jobs"], "UNEXPECTED": "failure"}
        for val in [bad, '{"KERNEL":"failure","KERNEL":"success"}']:
            self.assertEqual(self.once(snap, briefs=[{**brief, "jobs": val}])["status"],
                             "JOB_MISMATCH")


if __name__ == "__main__":
    unittest.main()
