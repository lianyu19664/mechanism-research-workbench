"""Synthetic Actions metadata and log fragments only. No backend or job execution."""
import json
import unittest

if __package__:
    from .action_diagnostics import failure_handoff, repair_review, MAX_LOG
    from .action_routes import LEGACY_JOBS as JOBS, LEGACY_STAGES as STAGES
    from .orchestrator import Queue
else:
    from action_diagnostics import failure_handoff, repair_review, MAX_LOG
    from action_routes import LEGACY_JOBS as JOBS, LEGACY_STAGES as STAGES
    from orchestrator import Queue

RUN = "7123"
HEAD = "2" * 40
BASE = "1" * 40
OMIT = "DO_NOT_FORWARD"
WHEN = "2026-01-02T03:04:05.1234567Z "
CODES = dict(claim="RED_PREPARE", inspect="PIN_MISMATCH", diff="REFERENCE_REJECTED",
             grammar="UNAPPROVED_PROOF", kernel="RED_KERNEL", audit="RED_SEAL", seal="RED_SEAL")


def fixture(stage="kernel", reason="LAKE_STATUS_1", *, prefix="", **changes):
    job, step = STAGES[stage]
    jobs = {name: "success" if i < JOBS.index(job) else "failure" if job == name else "skipped"
            for i, name in enumerate(JOBS)}
    jobs["failedStep"] = step
    brief = dict(run=RUN, attempt=1, claim="ST", phase="REFUTE", variant="NORMAL",
                 ticket=OMIT, head=HEAD, summary=OMIT, baseline=BASE,
                 state="FAILED", code=CODES[stage], jobs=json.dumps(jobs))
    brief.update(changes)
    frames = [["wb", 9, OMIT], ["/tmp/" + OMIT, 9999, OMIT],
              [{"claim": "prepare", "inspect": "prepare", "grammar": "kernel",
                "seal": "audit"}.get(stage, stage) + ".py", 73, OMIT], ["common.py", 8, "require"]]
    error = dict(stage=stage, reason=reason, type="ValueError", frames=frames)
    text = prefix + WHEN + "FMW_ERROR " + json.dumps(error) + "\n##[error]" + OMIT
    packet = {k: brief[k] for k in ("run", "claim", "phase", "attempt", "variant", "head")}
    packet.update(job=job, run_attempt=1, text=text, admission_newlines=2, proof_newlines=4)
    return brief, packet


def lake(line=8, *, status=1, file="Solution", **options):
    prefix = ("Solution.lean:2:1: error: earlier unrelated step\n" + WHEN +
              f"LAKE_REJECTED comparator {status}\n" + WHEN +
              'build_solution "Solution.lean:1:8: warning: ignore\\n' +
              f"\\u001b[31m{file}.lean:{line}:0: error: unsolved goals {OMIT}\\n" +
              'Solution.lean:9:8: error: later"\n')
    return fixture(reason="LAKE_STATUS_" + str(status), prefix=prefix, **options)


def listing(brief, packet):
    jobs = json.loads(brief["jobs"])
    rows = []
    for i, name in enumerate(JOBS):
        steps = []
        if name == packet["job"]:
            steps = [dict(status="completed", name=label, conclusion="failure", number=n)
                     for n, label in [(9, OMIT), (4, jobs["failedStep"])]]
        rows.append(dict(name=name, run_id=int(RUN), head_sha=BASE, run_attempt=1,
                         status="completed", conclusion=jobs[name], steps=steps,
                         started_at="2026-01-02T03:04:05Z", completed_at="2026-01-02T03:04:07.1Z"))
    wf = dict(id=RUN, head_sha=BASE, run_attempt=1, status="completed", conclusion="failure",
              event="workflow_dispatch", head_branch="main", path=".github/workflows/verify.yml",
              display_title="verify/" + OMIT)
    packet.update(workflow=wf, listing=dict(jobs=rows[::-1], total_count=4))


def snapshot():
    row = dict(run=RUN, attempt=1, claim="ST", phase="REFUTE", variant="NORMAL",
               state="FAILED", code="RED_KERNEL", baseline=BASE, created=500, finished=900)
    return dict(phase=2, baseline=BASE, asof=1000, runs=[row], tracking=[dict(row)],
                catalog=[dict(id="ST", root="ST", live=True, goal="REFUTE")],
                nodes=[dict(id="ST", root="ST", stage="ADMITTED", admitted="A")],
                queue=[dict(claim="ST", state="REPAIR", phase="REFUTE", rank=1)],
                budgets=[dict(root="ST", token_limit=90000, cpu_limit=25000, tokens_spent=3000,
                              cpu_spent=500, token_hold=0, cpu_hold=0, no_gain=0, hard_end=30000)],
                links=[], proofs=[dict(claim="ST", polarity="ADMITTED", id="A", baseline=BASE)])


class Logs(unittest.TestCase):
    def report(self, brief, packet):
        report = failure_handoff(brief, packet)
        for private in (OMIT, HEAD, BASE, "https://", "ticket", "frames", "branch"):
            self.assertNotIn(private, json.dumps(report))
        return report

    def test_first_error_precedes_cleanup_and_secondary_errors(self):
        brief, packet = lake()
        listing(brief, packet)
        packet["text"] += '\nFMW_ERROR {"stage":"kernel","reason":"AXIOM_AUDIT"}'
        report = self.report(brief, packet)
        self.assertEqual(report["role"], "solver")
        self.assertEqual(report["cause"], "BUILD_ERROR")
        self.assertEqual(report["category"], "UNSOLVED_GOALS")
        self.assertEqual(report["source"], dict(file="Solution.lean", line=8, column=0,
                                                part="Proof.lean", local_line=1))
        self.assertEqual(report["controller_source"], dict(file="kernel.py", line=73))
        self.assertEqual([report[k] for k in ("rejection_log_line", "source_log_line",
                                               "error_log_line", "failed_step")], [2, 3, 4, 4])
        self.assertEqual(report["seconds"]["KERNEL"], 3)
        self.assertEqual(report["runner_seconds"], 12)
        self.assertEqual(report["secondary_failures"], 1)
        self.assertEqual(report["error_type"], "ValueError")
        self.assertEqual(report["repair"], "CHECK_LINEAGE_AND_BUDGET")

    def test_line_mapping_and_distinct_exit_codes(self):
        for args, owner, part in [({}, "solver", "Proof.lean"), (dict(line=5), "admission", "Admission.lean"),
                                  (dict(line=4), "JUDGE", "trusted"), (dict(line=13), "R_TRACE", "generated"),
                                  (dict(phase="ADMIT"), "R_TRACE", "generated"),
                                  (dict(file="Frozen"), "JUDGE", "trusted")]:
            row = self.report(*lake(**args))
            self.assertEqual((row["role"], row["source"]["part"]), (owner, part))
        for status, cause in [(137, "UNRESOLVED_EXIT"), (124, "TIMEOUT"), (2, "ENV_ERROR")]:
            row = self.report(*fixture(reason=f"LAKE_STATUS_{status}"))
            self.assertEqual(row["cause"], cause)
        self.assertEqual(self.report(*lake(status=2))["cause"], "CONTRADICTORY")
        self.assertEqual(self.report(*lake(attempt=2))["repair"], "LIMIT_REACHED")
        self.assertEqual(self.report(*lake(phase="REPLAY"))["repair"], "HOLD")

    def test_cli_prefix_and_alternate_lean_rendering(self):
        j, s = STAGES["kernel"]
        prefix = (f"DIFF\tignored\t{WHEN}FMW_ERROR invalid\n"
                  f"{j}\t{s}\t{WHEN}LAKE_REJECTED check 1\n"
                  f"{j}\t{s}\t{WHEN}\x1b[33merror: /tmp/{OMIT}/Solution.lean:10:3: type mismatch\n")
        row = self.report(*fixture(prefix=prefix))
        self.assertEqual((row["command"], row["category"], row["source"]["local_line"]),
                         ("check", "TYPE_MISMATCH", 3))

    def test_steps_and_artifact(self):
        for stage, detail, cause, reason in [
            ("inspect", "TEST_CAP", "VECTOR_REVIEW", "TEST_CAP"),
            ("inspect", "MISSING_AUDIT", "PREPARE_REVIEW", "MISSING_AUDIT"),
            ("claim", "HTTP 403 IDENTITY_SCOPE", "LOCKED", "IDENTITY_SCOPE"),
            ("claim", "HTTP 503 " + OMIT, "TRANSPORT", "HTTP_503"),
            ("diff", "MODEL_MISMATCH row=" + OMIT, "MODEL_MISMATCH", "MODEL_MISMATCH"),
            ("diff", "REFERENCE_ENGINE https://" + OMIT, "REFERENCE_FAILURE", "REFERENCE_ENGINE"),
            ("diff", "SURVIVING_MUTATION " + OMIT, "COVERAGE_OPEN", "SURVIVING_MUTATION"),
            ("grammar", "TARGET_HEADER_Proof.lean", "GRAMMAR_REJECTED", "TARGET_HEADER_Proof.lean"),
            ("kernel", "AXIOM_AUDIT", "REJECTED", "AXIOM_AUDIT"),
            ("audit", "SCHEMA claim " + OMIT, "SEAL_REVIEW", "SCHEMA"),
            ("seal", "HTTP 409 STALE_TASK", "LOCKED", "STALE_TASK"),
            ("seal", "HTTP 400 CHANGED_DIFF_RULES", "SEAL_REVIEW", "CHANGED_DIFF_RULES")]:
            brief, packet = fixture(stage, detail)
            row = self.report(brief, packet)
            self.assertEqual((row["cause"], row["reason"]), (cause, reason))
            packet.update(error=dict(stage=stage, reason=detail), text="")
            self.assertEqual(self.report(brief, packet)["reason"], reason)

    def test_control_and_infrastructure(self):
        row = self.report(*fixture("grammar", "FORBIDDEN_PROOF", variant="SORRY"))
        self.assertEqual((row["cause"], row["repair"], row["role"]), ("EXPECTED_CONTROL", "NO_REPAIR", None))
        brief, packet = fixture("diff", code="RED_DIFF")
        brief["jobs"] = dict(json.loads(brief["jobs"]), failedStep="Install locked reference dependencies")
        packet["text"] = "npm ERR! code ECONNRESET\n##[error]Process completed with exit code 1."
        row = self.report(brief, packet)
        self.assertEqual((row["cause"], row["repair"], row["role"]),
                         ("TRANSPORT", "CHECK_LINEAGE_AND_BUDGET", "controller"))

    def test_unbound_data_stays_closed(self):
        brief, packet = lake()
        for change in [dict(claim="RT"), dict(phase="ADMIT"), dict(variant="STALE"),
                       dict(attempt=True), dict(run="7777"), dict(run_attempt=2), dict(job="DIFF"),
                       dict(head="3"*40), dict(proof_newlines=True), dict(text="a" * (MAX_LOG + 1)),
                       dict(error={"stage": "kernel", "reason": "AXIOM_AUDIT"}),
                       dict(text='FMW_ERROR {"stage":"kernel","stage":"kernel","reason":"MANIFEST"}'),
                       dict(text=packet["text"].replace("LAKE_STATUS_1", "LAKE_STATUS_2"))]:
            row = self.report(brief, {**packet, **change})
            self.assertEqual((row["cause"], row["repair"]), ("UNBOUND_EVIDENCE", "HOLD"))
        row = self.report(brief, packet["text"])
        self.assertEqual((row["role"], row["repair"]), ("JUDGE", "HOLD"))
        listing(brief, packet)
        packet["listing"]["jobs"][1]["run_id"] = 42
        self.assertEqual(self.report(brief, packet)["cause"], "UNBOUND_EVIDENCE")

    def test_queue_only_publishes_clean_failure_once(self):
        brief, packet = lake()
        emitted, seen = [], []
        def logs(run):
            seen.append(run)
            return packet
        body = {k: brief[k] for k in ("claim", "phase", "head")}
        q = Queue(None, logs, lambda claim, report: emitted.append((claim, report)))
        q.failure(body, OMIT, RUN, brief)
        with self.assertRaises(ValueError):
            q.failure(body, OMIT, RUN, {**brief, "claim": "RT"})
        self.assertEqual(seen, [RUN])
        self.assertEqual(emitted, [("ST", self.report(brief, packet))])
        def missing(_):
            raise OSError(OMIT)
        q.diag = missing
        q.failure(body, OMIT, RUN, brief)
        self.assertEqual(emitted[-1][1]["repair"], "HOLD")
        self.assertNotIn(OMIT, json.dumps(emitted))

    def test_repair_requires_full_planner_eligibility(self):
        report = self.report(*lake())
        def review(state):
            return repair_review(report, state, baseline=BASE, ceiling=5000, now=1000)
        self.assertEqual(review(snapshot()), "REVIEW_ATTEMPT_2")
        for key, changes in [("budgets", dict(no_gain=2)), ("budgets", dict(blocked=1)),
                             ("budgets", dict(cpu_limit=3555)), ("budgets", dict(token_limit=3500)),
                             ("budgets", dict(hard_end=1200)), ("tracking", dict(attempt=2)),
                             ("runs", dict(run="123")), ("runs", dict(baseline="f"*40)),
                             ("queue", dict(state="OPEN")), ("nodes", dict(stage="CONFLICT"))]:
            state = snapshot()
            state[key][0].update(changes)
            self.assertEqual(review(state), "HOLD")
        self.assertEqual(review({**snapshot(), "tracking": []}), "HOLD")
        self.assertEqual(review({**snapshot(), "proofs": []}), "HOLD")


if __name__ == "__main__":
    unittest.main()
