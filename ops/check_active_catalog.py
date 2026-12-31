"""Offline regression cases for a newly installed, evidence-free registry."""
from copy import deepcopy
import unittest

if __package__:
    from . import planner
    from .check_archive import GOALS, SETS, check
    from .check_root_budget import Transport, batch, chosen, registry, subject
else:
    import planner
    from check_archive import GOALS, SETS, check
    from check_root_budget import Transport, batch, chosen, registry, subject


def fresh(count=3):
    state, quotes = registry(count)
    state.update(assessment_mode="ACTIVE", assessments=[],
                 archive=dict(schema="archive/1", full=True, complete=True, truncated=[], issues=[]))
    if not count:
        state.update(status="COMPLETE", alignedClaims=0, errors=[], missing=[])
    for i, (claim, node) in enumerate(zip(state["catalog"], state["nodes"])):
        metadata = dict(anchor="fixture", title="title", scope="synthetic", question="question",
                        priority=100-i, spec_digest=f"{i+1:064x}")
        claim.update(metadata, tokens=120000, cpu=21600)
        node.update(metadata)
        state["assessments"].append(dict(claim=claim["id"], spec_digest=claim["spec_digest"],
                                         grade="KEEP", reason="tested", group="unit", question="why"))
    for key in SETS:
        state.setdefault(key, [])
        state["counts"][key] = len(state[key])
    state["counts"].update(paths=99 if count else 0, certified=0, pending=0, results=0, receipts=0,
                           activeReceipts=0, archived=0, **{k.lower():0 for k in GOALS.values()})
    return state, quotes, deepcopy(dict(claims=state["catalog"], assessments=state["assessments"]))


class ActiveCatalog(unittest.TestCase):
    def test_zero_claims_is_complete_without_any_work(self):
        state, quotes, index = fresh(0)
        report = check(state, index, state["baseline"])
        self.assertEqual(report["status"], "COMPLETE", report)
        self.assertEqual(report["alignedClaims"], 0)
        self.assertEqual(report["errors"], [])
        self.assertEqual(report["missing"], [])
        actor = Transport(state)
        self.assertEqual(chosen(batch(state, quotes, actor)), [])
        self.assertEqual(actor.calls, 0)
        plan = planner.plan(state, index)
        self.assertEqual(planner.advance(plan, state, index)["selection"], [])
        self.assertEqual(planner.queue_bodies(plan, []), [])
        self.assertEqual(plan["projected_roots"], {})
        self.assertEqual(plan["in_flight"], 0)

    def test_zero_claims_rejects_residual_work(self):
        state, _, index = fresh(0)
        for field in ("nodes", "queue", "links", "budgets", "runs", "proofs", "tracking"):
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, "residual work"):
                planner.plan({**state, field: [{"claim": "ORPHAN"}]}, index)
        self.assertIn("EMPTY_CATALOG_STATUS", check(dict(state, alignedClaims=1), index)["errors"])
        state["counts"]["paths"] = 1
        self.assertIn("BASELINE", check(state, index)["errors"])
        state["counts"].update(paths=0, budgets=1)
        state["budgets"] = [dict(root="ORPHAN")]
        self.assertIn("STALE_EMPTY_CATALOG", check(state, index)["errors"])

    def test_zero_claims_rejects_stale_pending_selection(self):
        state, _, index = fresh(0)
        old, _, _ = fresh()
        with self.assertRaisesRegex(ValueError, "invalid pending reservation"):
            planner.advance(planner.plan(old), state, index)

    def test_empty_evidence_is_valid_for_fresh_install(self):
        state, quotes, index = fresh()
        report = check(state, index)
        self.assertEqual(report["status"], "COMPLETE", report)
        self.assertEqual(report["alignedClaims"], 3)
        self.assertIn("BASELINE_DRIFT", check(state, index, "d"*40)["errors"])
        self.assertEqual(chosen(planner.plan(state, index)), chosen(batch(state, quotes)))

    def test_surviving_but_stale_metadata_is_rejected(self):
        state, _, index = fresh()
        for field, key, value in (("catalog", "spec_digest", "e"*64), ("nodes", "anchor", "drift"),
                                  ("budgets", "token_limit", 1), ("queue", "phase", "REFUTE"),
                                  ("nodes", "admitted", "retired")):
            bad = deepcopy(state)
            bad[field][0][key] = value
            self.assertEqual(check(bad, index)["status"], "INVALID")

    def test_orphan_budget_or_task_rejected(self):
        state, _, index = fresh()
        state["budgets"].append(dict(root="orphan"))
        state["counts"]["budgets"] += 1
        self.assertIn("ORPHAN_BUDGET", check(state, index)["errors"])
        state["tracking"].append(dict(claim="orphan"))
        self.assertIn("ORPHAN_TASK", check(state, index)["errors"])

    def test_grade_blocks_both_initial_and_repair_paths(self):
        for grade in ("MERGE", "DROP", "REDESIGN"):
            state, quotes, _ = fresh()
            state["assessments"][0]["grade"] = grade
            self.assertEqual(chosen(planner.plan(state)), ["C01", "C02"])
            self.assertEqual(batch(state, quotes)["deferred"]["C00"], "VALUE_BLOCKED")
            subject(state, 0, "ADMIT", status="FAILED")
            self.assertEqual(batch(state, quotes, repair=True)["deferred"]["C00"], "VALUE_BLOCKED")

    def test_mismatched_local_pin_and_invalid_worker_projection(self):
        state, _, index = fresh()
        index["assessments"][0]["grade"] = "MERGE"
        with self.assertRaises(ValueError):
            planner.plan(state, index)
        for changes in (dict(assessment_mode="INVALID"), dict(assessments=[]), dict(assessments=None)):
            with self.assertRaises(ValueError):
                planner.plan({**state, **changes})
        state["assessments"][0]["spec_digest"] = "f"*64
        with self.assertRaises(ValueError):
            planner.plan(state)


if __name__ == "__main__":
    unittest.main()
