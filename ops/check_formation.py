"""Run using python3 -B ops/check_formation.py. No network or live catalog writes."""
import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

if __package__:
    from . import formation as f, probes
else:
    import formation as f
    import probes

MODEL = """import Init
namespace Queue
def reserve (x : Nat) := if x ≥ 2 then x - 1 else x
def admissible : Prop := ∃ x, reserve x > 0
def threshold : Prop := ∀ x, 2 ≤ reserve x ↔ 3 ≤ x
end Queue
"""


class FormationTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.control = Path(tmp.name) / "control"
        self.cards = Path(tmp.name) / "ops/research/cards"
        (self.control / "models").mkdir(parents=True)
        self.cards.mkdir(parents=True)
        self.ob = {"admit": {"Task.admit": "Queue.admissible"},
                   "final": {"Task.prove": "Queue.threshold"}}
        self.ed = {"id": "DEMO", "target": "threshold", "goal": "PROVE",
                   "domain": {"name": "Queue", "external": [], "scope_conditions": [], "anchors": ["RULE"],
                              "legal_actions": ["defer", "start"],
                              "endpoint": ["units", "settlement"], "units": "units", "quantifiers": ["all x"]},
                   "question": "When can two tasks start?"}
        self.card = f.load(f.CONTROL.parent / "ops/research/templates/formation.json")
        card = self.card
        card.update(id="DEMO", score=[2,2,2,1,1], scope="Single queue only", changes="Fixed reserve",
                    impact="Admit two tasks", author="maker")
        card["intent"].update(original="Can we handle bursts?", operational="Reserve one slot at 2",
                              formal=self.ed["question"])
        card["dimensions"] = {k: "Details of " + k for k in f.DIMENSIONS}
        card["mechanism"].update(source="CONSTRAINT", lean="Queue.reserve", anchor="RULE",
                                 action_source="queue rule", mapping="y is remaining capacity",
                                 generic_after_replacement=False, external_oracle=False, assumes_result=False)
        card["definitions"].update(lookup="Mathlib.Data.Nat.Init", reuse="CORE", reader="reader1",
                                   custom_reason="domain queue", edge_case="x=2 and x=1",
                                   premises_review="reserve precedes demand", conclusion_assumed=False)
        card["probes"].update(target="Queue.threshold", premise="Queue.admissible", inspect=["Queue.reserve"])
        card["contract"].update(legal_actions=["defer", "start"], units="units",
                                endpoint=["units", "settlement"], quantifiers=["all x"])
        card["blind"].update(actions=["defer", "start"], units="units", endpoint=["units", "settlement"],
                             target="Queue.threshold", reader="reader2", quantifiers=["all x"],
                             polarity="DIRECT", translation="Capacity of 3 needed for 2", differences="units abstract")
        self.write("sources.json", [{"id":"RULE"}])
        self.write("value.json", [{"claim":"DEMO","grade":"KEEP"}])
        self.write("obligations.json", {"DEMO": self.ob})
        (self.control / "models/DEMO.lean").write_text(MODEL)
        disabled = patch("shutil.which", return_value=None)
        disabled.start()
        self.addCleanup(disabled.stop)

    def write(self, name, data):
        (self.control / name).write_text(json.dumps(data))

    def screen(self, card=None):
        return f.screen(self.control, {"DEMO":card or self.card}, {"DEMO":self.ed})[0]

    def freeze(self):
        (self.cards / "DEMO.formation.json").write_text(json.dumps(self.card))
        f.validate_catalog(self.control, [self.ed], set())

    def test_pre_freeze_and_changes(self):
        row = self.screen()
        self.assertEqual(row["probe"], "static-only")
        self.assertIn("见证", f.minute_card(row, self.card))
        with self.assertRaisesRegex(ValueError, "NO_LEAN"):
            self.freeze()
        with patch("shutil.which", return_value="available"), patch.object(
                probes, "_lean", return_value={"status": "pass"}) as build:
            with self.assertRaisesRegex(ValueError, "FORMATION_REVIEW"):
                self.freeze()
            self.card["accepted_digest"] = row["digest"]
            self.freeze()
            self.ed["domain"]["external"].append("Additional constraint")
            with self.assertRaisesRegex(ValueError, "FORMATION_REVIEW"):
                self.freeze()
            self.assertEqual(build.call_count, 3)

    def test_mathlib_probe_path(self):
        module = "Mathlib.Data.Real.Basic"
        self.ed.update(lean_profile="mathlib", lean_imports=[module])
        self.card["definitions"]["reuse"] = "MATHLIB"
        (self.control / "models/DEMO.lean").write_text(MODEL.replace("import Init", "import " + module))
        with patch("shutil.which", return_value="available"), patch.object(
                probes, "_lean", return_value={"status": "pass"}) as build:
            self.card["accepted_digest"] = self.screen()["digest"]
            self.freeze()
            self.assertEqual(build.call_count, 2)
            _, draft, env = build.call_args.args
            self.assertEqual(env["imports"], [module])
            self.assertIn("import JudgeImports", draft)
            self.assertIn("#print Queue.reserve", draft)
            self.assertIn("#check (Queue.threshold : Prop)", draft)
            self.assertIn("pp.all true", draft)
            self.assertIn("¬ Queue.threshold", draft)
            build.return_value = {"status": "refuted"}
            with self.assertRaisesRegex(ValueError, "FORMATION_BLOCKED"):
                self.freeze()

    def test_hard_veto_even_with_full_score(self):
        self.card["score"] = [2]*5
        for k in ["external_oracle", "generic_after_replacement", "assumes_result"]:
            card = copy.deepcopy(self.card)
            card["mechanism"][k] = True
            self.assertIn(self.screen(card)["status"], ["MERGE", "DROP"])
        p1 = (Path(__file__).parent / "fixtures/probes/SignalControl.lean").read_text()
        self.assertEqual(f.triage(self.card, self.ed, p1), "MERGE")
        self.ed["domain"]["external"].append("外部信号错误率上界 p/q")
        self.assertEqual(self.screen()["status"], "MERGE")
        for k, outcome in [("EMPIRICAL","EMPIRICAL"), ("TOY","DROP")]:
            self.assertEqual(self.screen(dict(self.card, kind=k))["status"], outcome)

    def test_semantic_drift(self):
        for section, k, v in [
            ("contract", "polarity", "NEGATED"), ("contract", "legal_actions", ["start"]),
            ("blind", "actions", ["defer"]), ("blind", "endpoint", ["cash"]),
            ("blind", "unresolved", ["timing"]), ("definitions", "reader", "maker"),
            ("definitions", "conclusion_assumed", True), ("intent", "formal", "changed question"),
            ("mechanism", "lean", "Queue.unbound"), ("probes", "target", "Queue.admissible")
        ]:
            card = copy.deepcopy(self.card)
            card[section][k] = v
            with self.subTest(section=section, key=k), self.assertRaises(ValueError):
                self.screen(card)
        with self.assertRaisesRegex(ValueError, "FORMATION_TEXT_scope"):
            self.screen(dict(self.card, scope=""))
        (self.control / "models/DEMO.lean").write_text(MODEL.replace("2 ≤ reserve x", "2 ≤ x"))
        with self.assertRaisesRegex(ValueError, "DISCONNECTED_RULE"):
            self.screen()

    def test_finite_evidence(self):
        finite = self.card["probes"]["finite"]
        finite["claim"] = "x >= 0"
        self.assertEqual(self.screen()["status"], "MERGE")
        finite["claim"] = "x >= 3"
        self.assertEqual(self.screen()["probe"], "refuted")
        finite["claim"], finite["observe"] = "x >= 0", "0"
        self.assertEqual(self.screen()["probe"], "degenerate")
        finite["claim"] = finite["assumptions"]["reserve"]
        with self.assertRaisesRegex(ValueError, "CIRCULAR"):
            self.screen()

    def test_relative_ranking(self):
        rows = [dict(id=k, root="family", round=1, status="RANK", score=[2]*5) for k in "CBAD"]
        rows[3]["round"] = 2
        f.rank(rows)
        self.assertEqual([r["status"] for r in rows], ["MERGE","REVIEW","REVIEW","REVIEW"])
        with self.assertRaisesRegex(ValueError, "QUOTA"):
            f.minute_card(rows[0], self.card)

    def test_full_batch_and_quota_evasion(self):
        keys = ["DEMO-A", "DEMO-B", "DEMO-C"]
        cards = {k: dict(self.card, id=k) for k in keys}
        editions = {k: dict(self.ed, id=k) for k in keys}
        self.write("value.json", [{"claim":k,"grade":"KEEP"} for k in keys])
        self.write("obligations.json", dict.fromkeys(keys, self.ob))

        def freeze():
            for key, card in cards.items():
                (self.cards / (key + ".formation.json")).write_text(json.dumps(card))
            f.validate_catalog(self.control, list(editions.values()), set())

        with patch("shutil.which", return_value="available"), patch.object(
                probes, "_lean", return_value={"status": "pass"}):
            rows = f.screen(self.control, cards, editions)
            self.assertEqual([r["status"] for r in rows], ["REVIEW", "REVIEW", "MERGE"])
            for r in rows:
                cards[r["id"]]["accepted_digest"] = r["digest"]
            with self.assertRaisesRegex(ValueError, "FORMATION_BLOCKED"):
                freeze()
            cards[keys[2]]["round"] = 2
            with self.assertRaisesRegex(ValueError, "FORMATION_ROUND_CHANGED"):
                freeze()
            cards.pop(keys[2])
            editions.pop(keys[2])
            (self.cards / (keys[2] + ".formation.json")).unlink()
            freeze()
            previous = f.screen(self.control, cards, editions)[0]["round_digest"]
            cards[keys[2]] = dict(self.card, id=keys[2], round=2, previous_round=previous)
            editions[keys[2]] = dict(self.ed, id=keys[2])
            cards[keys[2]]["accepted_digest"] = f.screen(self.control, cards, editions)[2]["digest"]
            freeze()

    def test_edge(self):
        parent = dict(self.ed, id="PREVIOUS", target="baseline")
        self.ed.update(parent="PREVIOUS", relation="NECESSARY")
        self.card["edge"] = dict(parent="PREVIOUS", kind="NECESSARY", bridge="Task.necessary")
        check = lambda: f.check_edge(self.card, self.ed, {"PREVIOUS":parent}, self.ob, None)
        with self.assertRaisesRegex(ValueError, "BRIDGE"):
            check()
        self.ob["admit"]["Task.necessary"] = "Queue.baseline → Queue.threshold"
        check()
        self.card["edge"]["kind"] = "SUFFICIENT"
        with self.assertRaisesRegex(ValueError, "RELATION"):
            check()
        self.ed["relation"] = "SUFFICIENT"
        with self.assertRaisesRegex(ValueError, "BRIDGE"):
            check()
        parent["parent"] = "DEMO"
        with self.assertRaisesRegex(ValueError, "CYCLE"):
            check()


if __name__ == "__main__":
    unittest.main()
