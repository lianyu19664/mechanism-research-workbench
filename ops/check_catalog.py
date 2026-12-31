"""Offline freeze regressions. Only temporary copies are ever changed."""
from copy import deepcopy
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

if __package__:
    from . import catalog as cat
else:
    import catalog as cat

import composition


MODEL = """import Init
namespace Allocator
def step (x : Nat) := if x ≥ 2 then x - 1 else x
def admissible : Prop := ∃ x, step x > 0
def threshold : Prop := ∀ x, 2 ≤ step x ↔ 3 ≤ x
def failure : Prop := ¬ threshold
end Allocator
"""


class Sandbox(unittest.TestCase):
    """Build a private empty registry and a small, independent candidate."""
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.p = Path(tmp.name) / "control"
        self.p.mkdir()
        self.policy = cat.load(cat.P / "policy.json")
        for name, value in (("policy", self.policy), ("sources", []),
                            ("obligations", {}), ("value", [])):
            (self.p / f"{name}.json").write_bytes(cat.encoded(value))
        for obj, name in ((cat, "P"), (composition, "C")):
            ctx = patch.object(obj, name, self.p)
            ctx.start()
            self.addCleanup(ctx.stop)
        domain = dict(
            name="Allocator", anchors=["RULE"], units="slots", versions="v1",
            scope="single queue", controls=["reserve"], roles=["scheduler"],
            quantifiers=["all slots"], observations=["available slots"],
            legal_actions=["start", "wait"], risk="overbooking",
            endpoint=["Scheduler", "Slots", "Start", "Now", "Reserved", "Slots"],
            scope_conditions=["The second slot is reserved."],
            external=["No other jobs arrive."])
        self.ed = dict(
            id="SAMPLE", target="threshold", goal="PROVE", title="Reserved slots",
            question="Can two jobs start?", priority=1, keywords=["allocation"],
            headline="Slot threshold", next="Check scheduling", summary="One reserved slot",
            domain=domain, assumption_links={
                "S1": dict(lean=["Allocator.step"], note="One slot backs the next job."),
                "E1": dict(lean=[], note="The snapshot excludes concurrent requests.")})
        self.ob = dict(admit={"Task.admit": "Allocator.admissible"},
                       final={"Task.prove": "Allocator.threshold"})
        self.anchors = {"RULE": dict(id="RULE", url="https://example.org/rule",
                                     locator="schedule", raw_sha256="a" * 64)}

    def write_model(self):
        path = cat.model_path(self.ed)
        path.parent.mkdir()
        path.write_text(MODEL)

    def write_candidate(self, digest):
        self.write_model()
        (self.p / "editions").mkdir()
        (self.p / "editions/SAMPLE.json").write_bytes(cat.encoded(self.ed))
        (self.p / "sources.json").write_bytes(cat.encoded(list(self.anchors.values())))
        (self.p / "obligations.json").write_bytes(cat.encoded({"SAMPLE": self.ob}))
        row, data = cat.materialize(self.ed, self.ob, self.anchors, self.policy, None, digest)
        value = dict(claim="SAMPLE", grade="KEEP", spec_digest=row["spec_digest"],
                     question=self.ed["question"], group="unit", reason="queue test")
        (self.p / "value.json").write_bytes(cat.encoded([value]))
        return row, data


class Bindings(Sandbox):
    def test_bindings_and_anchors(self):
        ed = self.ed
        self.assertEqual(set(ed["domain"]["anchors"]), set(self.anchors))
        ids = set(cat.probes.validate_source(MODEL))
        rows = cat.assumptions(ed, ids)
        self.assertEqual([a["statement"] for a in rows],
                         ed["domain"]["scope_conditions"] + ed["domain"]["external"])
        for row in rows:
            self.assertNotIn("predicate", row)
            self.assertTrue(set(row["lean"]) <= ids)
            self.assertTrue(row["scope_note"].strip())
            self.assertEqual(row["known_by"], "INIT" if row["class_id"] == "SCOPE" else "EXOGENOUS")

    def test_comments_and_strings_never_supply_an_identifier(self):
        code = ('import Init\nnamespace Sample\n/- def fake : Prop := True -/\n'
                'def marker := 1\n-- def ghost := 2\ndef threshold := 4\nend Sample\n')
        self.assertEqual(set(cat.probes.validate_source(code)), {"Sample.marker", "Sample.threshold"})
        with self.assertRaisesRegex(ValueError, "PROBE_SURFACE"):
            cat.probes.validate_source(code.replace('marker := 1', 'marker := "def fake2 := 1"'))

    def test_unbound_and_placeholder_assumptions(self):
        source = self.ed
        ids = set(cat.probes.validate_source(MODEL))
        for field in ("SCOPE1", "E_0001", "TODO fill here"):
            ed = deepcopy(source)
            ed['domain']['scope_conditions'][0] = field
            with self.assertRaises(ValueError):
                cat.assumptions(ed, ids)
        for link in (None, {"lean": ["Demo.SCOPE1"], "note": "unbound placeholder"},
                     {"lean": [], "note": "TODO write note"},
                     {"lean": [], "note": source["domain"]["scope_conditions"][0]}):
            ed = deepcopy(source)
            if link is None:
                del ed["assumption_links"]["S1"]
            else:
                ed["assumption_links"]["S1"] = link
            with self.subTest(link=link), self.assertRaises(ValueError):
                cat.assumptions(ed, ids)
        ed = deepcopy(source)
        ed["assumption_links"]["E999"] = ed["assumption_links"]["S1"]
        with self.assertRaisesRegex(ValueError, "ORPHAN_ASSUMPTION"):
            cat.assumptions(ed, ids)

    def test_goal_sign_wrong_phase_and_missing_declaration(self):
        self.write_model()
        for direction, goal, target in [("PROVE", "Task.prove", "Allocator.threshold"),
                                        ("REFUTE", "Task.refute", "¬ Allocator.threshold")]:
            ed = dict(self.ed, goal=direction)
            self.ob["final"] = {goal: target}
            ob = deepcopy(self.ob)
            original = ob["final"][goal]
            ob["final"][goal] = original.removeprefix("¬ ") if original.startswith("¬ ") else "¬ " + original
            with self.subTest(direction=direction), self.assertRaisesRegex(ValueError, "OBLIGATION_POLARITY"):
                cat.materialize(ed, ob, self.anchors, self.policy, None)
            ob = deepcopy(self.ob)
            ob["admit"]["Task.hiddenAnswer"] = original
            with self.assertRaisesRegex(ValueError, "OBLIGATION_POLARITY"):
                cat.materialize(ed, ob, self.anchors, self.policy, None)
            ob = deepcopy(self.ob)
            ob["admit"][goal] = original
            with self.assertRaisesRegex(ValueError, "OBLIGATION_POLARITY"):
                cat.materialize(ed, ob, self.anchors, self.policy, None)
            with self.assertRaisesRegex(ValueError, "UNBOUND"):
                cat.materialize({**ed, "negation": "Missing.failure"}, self.ob, self.anchors,
                                self.policy, None)


class Freeze(Sandbox):
    def test_empty_catalog_is_deterministic_without_directories(self):
        outputs = cat.catalog()
        index = self.p / "index.json"
        self.assertIn(index, outputs)
        for path, data in outputs.items():
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        self.assertEqual(cat.load(index)["claims"], [])
        self.assertEqual(cat.load(index)["assessments"], [])
        for name in ("FRONT", "RELEVANCE"):
            path = self.p.parent / f"ops/research/{name}.md"
            self.assertIn("多 Agent 自主研究目录已就绪", outputs[path].decode())
        self.assertEqual(cat.catalog(), outputs)
        with patch.object(sys, "argv", ["catalog.py", "--check"]):
            cat.main()

    def test_unreferenced_and_duplicate_anchors(self):
        path = self.p / "sources.json"
        anchor = self.anchors["RULE"]
        for rows, why in (([anchor, anchor], "DUPLICATE_ANCHOR"), ([anchor], "ANCHOR_SET")):
            path.write_bytes(cat.encoded(rows))
            with self.subTest(error=why), self.assertRaisesRegex(ValueError, why):
                cat.catalog()

    def test_orphan_inputs_and_outputs(self):
        for folder, name, why in (("plans", "ORPHAN.json", "ORPHAN_PLAN"),
                                  ("models", "ORPHAN.lean", "MODEL_SET"),
                                  ("spec", "ORPHAN.json", "ORPHAN_spec"),
                                  ("bindings", "ORPHAN.json", "ORPHAN_bindings"),
                                  ("routes", "ORPHAN.json", "ORPHAN_routes")):
            path = self.p / folder / name
            path.parent.mkdir(exist_ok=True)
            path.write_text("{}")
            with self.subTest(folder=folder), self.assertRaisesRegex(ValueError, why):
                cat.catalog()
            path.unlink()
        path = self.p / "obligations.json"
        path.write_bytes(cat.encoded({**cat.load(path), "ORPHAN": {}}))
        with self.assertRaisesRegex(ValueError, "OBLIGATION_SET"):
            cat.catalog()

    def test_orphan_valuation_rejected(self):
        cat.freeze(self.p)
        path = self.p / "value.json"
        path.write_bytes(cat.encoded([dict(claim="SAMPLE", grade="KEEP", spec_digest="0" * 64)]))
        with self.assertRaisesRegex(ValueError, "STALE_CATALOG value.json"):
            cat.freeze(self.p, check_only=True)
        self.assertEqual(cat.catalog()[path], cat.encoded([]))
        self.assertEqual(cat.freeze(self.p)["assessments"], [])
        self.assertEqual(cat.load(path), [])

    def test_empty_catalog_rejects_orphan_research_records(self):
        for name, why in (("cards/SAMPLE.md", "ORPHAN_CARD"),
                          ("cards/SAMPLE.formation.json", "FORMATION_CARD_SET")):
            path = self.p.parent / "ops/research" / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("{}")
            with self.subTest(path=name), self.assertRaisesRegex(ValueError, why):
                cat.catalog()
            path.unlink()

        with patch.object(cat.formation, "validate_catalog", return_value={"ORPHAN": {}}), \
                self.assertRaisesRegex(ValueError, "FORMATION_RECORD_SET"):
            cat.catalog()

    def test_edition_cannot_supply_machine_decisions(self):
        self.write_candidate("a"*64)
        path = self.p / "editions/SAMPLE.json"
        for field in ("grade", "assessments", "spec_digest", "formation", "formation_digest"):
            path.write_bytes(cat.encoded({**self.ed, field: "KEEP"}))
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, "RESERVED_CATALOG_FIELD"):
                cat.catalog()

    def test_freeze_binds_record_before_spec_and_keep(self):
        # Only the input to materialization is substituted here. The integration
        # test in check_formation supplies a real round and probe transcript.
        record = dict(schema="formation/2", claim="SAMPLE", round=1, baseline="a"*40,
                      input_digest="b"*64, world_digest="c"*64, evidence_digest="d"*64,
                      holdout_commitment="e"*64, round_digest="f"*64, contribution="DERIVATION")
        self.write_candidate("0"*64)
        card = self.p.parent / "ops/research/cards/SAMPLE.formation.json"
        card.parent.mkdir(parents=True)
        card.write_text("{}")
        values = self.p / "value.json"
        with patch.object(cat.formation, "validate_catalog", return_value={"SAMPLE": record}):
            index = cat.freeze(self.p)
            self.assertEqual(cat.freeze(self.p, check_only=True), index)
            row, = index["claims"]
            spec = self.p / "spec/SAMPLE.json"
            self.assertEqual(row["formation"]["record"], record)
            self.assertEqual(row["formation_digest"], cat.h(record))
            self.assertEqual(cat.load(spec)["formation_digest"], cat.h(record))
            self.assertIsNone(cat.load(spec)["payoff_bridge_digest"])
            with self.assertRaisesRegex(ValueError, "SCHEMA claim"):
                cat.check("claim", dict(cat.load(spec), payoff_bridge_digest="0"*64))
            self.assertEqual(row["spec_digest"], cat.h(spec.read_bytes()))
            self.assertEqual(row["formation"]["row_digest"],
                             cat.h({k:v for k,v in row.items() if k != "formation"}))
            value = dict(claim="SAMPLE", group="ROOT-SAMPLE", spec_digest=row["spec_digest"],
                         question=self.ed["question"], grade="KEEP",
                         reason="受保护的机器形成证据已通过核验（DERIVATION）。")
            self.assertEqual(index["assessments"], [value])
            self.assertEqual(cat.load(values), [value])
            values.write_bytes(cat.encoded([dict(value, reason="injected")]))
            with self.assertRaisesRegex(ValueError, "STALE_CATALOG value.json"):
                cat.freeze(self.p, check_only=True)
            self.assertEqual(cat.freeze(self.p), index)
            record["evidence_digest"] = "a"*64
            with self.assertRaisesRegex(ValueError, "STALE_CATALOG SAMPLE.json"):
                cat.freeze(self.p, check_only=True)
            revised = cat.freeze(self.p)["claims"][0]
            self.assertNotEqual(revised["formation_digest"], row["formation_digest"])
            self.assertNotEqual(revised["spec_digest"], row["spec_digest"])

    def test_symlinked_output_never_overwrites_another_file(self):
        cat.freeze(self.p)
        path = self.p / "index.json"
        path.unlink()
        other = self.p.parent / "untouched.json"
        other.write_text("fixture")
        path.symlink_to(other)
        for check_only in (False, True):
            with self.subTest(check_only=check_only), self.assertRaisesRegex(ValueError, "CATALOG_SYMLINK"):
                cat.freeze(self.p, check_only=check_only)
            self.assertEqual(other.read_text(), "fixture")

    def test_complete_candidate_with_keep_but_no_card_cannot_freeze(self):
        self.write_candidate("b" * 64)
        index = self.p / "index.json"
        index.write_bytes(b"{}")
        for args in ([], ["--check"], ["--print-digests"]):
            with self.subTest(args=args), patch.object(sys, "argv", ["catalog.py", *args]), \
                    self.assertRaisesRegex(ValueError, "FORMATION_CARD_SET"):
                cat.main()
            self.assertEqual(index.read_bytes(), b"{}")
            self.assertFalse((self.p / "spec/SAMPLE.json").exists())

    def test_check_mode_only_detects_staleness(self):
        cat.freeze(self.p)
        path = self.p / "index.json"
        path.write_bytes(b"{}")
        with patch.object(sys, "argv", ["catalog.py", "--check"]), \
                self.assertRaisesRegex(ValueError, "STALE_CATALOG"):
            cat.main()
        self.assertEqual(path.read_bytes(), b"{}")


if __name__ == "__main__":
    unittest.main()
