"""Run using python3 -B ops/check_formation.py. No network or live catalog writes."""
import copy
import json
import shutil
import subprocess
import sys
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
def atThreshold (x y : Nat) : Prop := 2 ≤ y ↔ 3 ≤ x
def threshold : Prop := ∀ x, atThreshold x (reserve x)
end Queue
"""


BUILD = {"status": "pass", "output": """Lean 4.37.0
info: Solution.lean:4:0: PROBE_INSPECT_BEGIN
info: Solution.lean:6:0: def Queue.threshold : Prop := ∀ x, Queue.atThreshold x (Queue.reserve x)
info: Solution.lean:8:0: def Queue.admissible : Prop := ∃ x, Queue.reserve x > 0
info: Solution.lean:10:0: def Queue.reserve (x : Nat) := if x ≥ 2 then x - 1 else x
info: Solution.lean:12:0: def Queue.atThreshold (x y : Nat) : Prop := 2 ≤ y ↔ 3 ≤ x
info: Solution.lean:14:0: PROBE_INSPECT_END
PROBE_PREMISE_UNKNOWN
PROBE_TARGET_UNKNOWN
PROBE_SLICE_OK
"""}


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
        self.ed = {"assumption_links": {}, "id": "DEMO", "target": "threshold", "goal": "PROVE",
                   "domain": {"name": "Queue", "external": [], "scope_conditions": [], "anchors": ["RULE"],
                              "legal_actions": ["defer", "start"],
                              "endpoint": ["units", "settlement"], "units": "units", "quantifiers": ["all x"]},
                   "question": "When can two tasks start?"}
        self.card = f.load(f.CONTROL.parent / "ops/research/templates/formation.json")
        card = self.card
        card.update(id="DEMO", score=[2,2,2,1,1], scope="Single queue only", changes="Fixed reserve",
                    impact={"system":"Queue admission controller", "decision":"Release two scheduled jobs",
                            "change":"Block a double dispatch before the third free slot"}, author="maker",
                    assumption_impacts={})
        card["intent"].update(original="Can we handle bursts?", operational="Reserve one slot at 2",
                              formal=self.ed["question"])
        card["dimensions"] = {k: "Details of " + k for k in f.DIMENSIONS}
        card["mechanism"].update(source="CONSTRAINT", lean="Queue.reserve", anchor="RULE",
                                 action_source="queue rule", mapping="y is remaining capacity",
                                 generic_after_replacement=False, external_oracle=False, assumes_result=False,
                                 slice={"inputs":["x"], "rule":"Queue.reserve", "claim":"Queue.atThreshold"})
        card["definitions"].update(lookup="Mathlib.Data.Nat.Init", reuse="CORE", reader="reader1",
                                   custom_reason="domain queue", edge_case="x=2 and x=1",
                                   premises_review="reserve precedes demand", conclusion_assumed=False)
        card["probes"].update(target="Queue.threshold", premise="Queue.admissible", inspect=["Queue.reserve", "Queue.atThreshold"])
        card["contract"].update(legal_actions=["defer", "start"], units="units",
                                endpoint=["units", "settlement"], quantifiers=["all x"])
        card["blind"].update(actions=["defer", "start"], units="units", endpoint=["units", "settlement"],
                             target="Queue.threshold", reader="reader2", quantifiers=["all x"],
                             polarity="DIRECT", translation="Capacity of 3 needed for 2", differences="units abstract")
        self.write("sources.json", [{"id":"RULE"}])
        self.write("value.json", [{"claim":"DEMO","grade":"KEEP"}])
        self.write("obligations.json", {"DEMO": self.ob})
        (self.control / "models/DEMO.lean").write_text(MODEL)
        self.approvals = self.cards.parent / "approvals"
        self.approvals.mkdir()

    def write(self, name, data):
        (self.control / name).write_text(json.dumps(data))

    def screen(self, card=None):
        return f.screen(self.control, {"DEMO":card or self.card}, {"DEMO":self.ed})[0]

    def freeze(self):
        (self.cards / "DEMO.formation.json").write_text(json.dumps(self.card))
        return f.validate_catalog(self.control, [self.ed])

    def test_empty_catalog_and_exact_card_set(self):
        self.write("value.json", [])
        self.assertEqual(f.validate_catalog(self.control, []), {})
        with self.assertRaisesRegex(ValueError, "FORMATION_CARD_SET"):
            f.validate_catalog(self.control, [self.ed])
        (self.approvals / "orphan.json").write_text("{}")
        with self.assertRaisesRegex(ValueError, "ORPHAN_APPROVAL"):
            f.validate_catalog(self.control, [])

    @patch("shutil.which", return_value=None)
    def test_static_only_never_ranks(self, _):
        row = self.screen()
        self.assertEqual(row["probe"], "static-only")
        self.assertNotIn("digest", row)
        with self.assertRaisesRegex(ValueError, "QUOTA"):
            f.minute_card(row, self.card)
        with self.assertRaisesRegex(ValueError, "NO_LEAN"):
            self.freeze()

    @patch("shutil.which", return_value="available")
    @patch.object(probes, "_lean", return_value=BUILD)
    def test_real_evidence_required_before_ranking(self, build, _):
        self.card["score"] = [2]*5
        row = self.screen()
        self.assertEqual(row["reason"], "FORMATION_PROBE_ARTIFACT")
        self.assertNotIn("rank", row)
        self.card["evidence"] = row["artifact"]
        self.assertEqual(self.screen()["status"], "REVIEW")
        for section, key in (("finite", "sensitivity"), ("finite", "original"), ("finite", "contrast"),
                             ("lean", "print"), ("lean", "target"), ("lean", "inputs")):
            card = copy.deepcopy(self.card)
            del card["evidence"][section][key]
            with self.subTest(section=section, key=key):
                self.assertEqual(self.screen(card)["status"], "REDESIGN")
        self.card["evidence"]["finite"]["sensitivity"]["y"] += 1
        self.assertEqual(self.screen()["status"], "REDESIGN")
        build.return_value = dict(status="pass", output="PROBE_SLICE_OK")
        self.assertEqual(self.screen()["probe"], "error")
        build.return_value = dict(status="refuted", output="PROBE_TARGET_HIT")
        self.assertEqual(self.screen()["probe"], "refuted")

    @patch("shutil.which", return_value="available")
    @patch.object(probes, "_lean", return_value=BUILD)
    def test_human_gate_and_binding(self, build, _):
        self.card["evidence"] = self.screen()["artifact"]
        row = self.screen()
        self.assertIn("Queue admission controller", f.minute_card(row, self.card))
        with self.assertRaisesRegex(ValueError, "FORMATION_REVIEW"):
            self.freeze()
        (self.approvals / "DEMO.json").write_text("{}")
        with self.assertRaises(ValueError):
            self.freeze()
        with patch.object(f.approval, "verify", return_value={"signed":True}) as verify:
            self.assertEqual(self.freeze(), {"DEMO":{"signed":True}})
            self.assertEqual(verify.call_args.args[-1]["digest"], row["digest"])
            self.ed["domain"]["observations"] = ["timing"]
            self.assertNotEqual(self.screen()["digest"], row["digest"])
        self.assertIn("example : Queue.reserve (0) = (0)", build.call_args.args[1])
        self.assertIn("example : ¬ Queue.atThreshold", build.call_args.args[1])

    @patch("shutil.which", return_value="available")
    @patch.object(probes, "_lean", return_value=BUILD)
    def test_impact_coverage(self, *_):
        self.ed["domain"].update(external=["Known queue latency"], scope_conditions=["FIFO queue order"])
        self.ed["assumption_links"] = {"E1":{"lean":["Queue.reserve"]}, "S1":{"lean":[]}}
        with self.assertRaisesRegex(ValueError, "FORMATION_IMPACTS"):
            self.screen()
        item = dict(statement="Known queue latency", affected="timing guard", evidence_point={"x":0, "y":0},
                    if_false="deadline no longer holds", check="verify arrival traces")
        self.card["assumption_impacts"] = {"E1":item}
        with self.assertRaisesRegex(ValueError, "FORMATION_IMPACTS"):
            self.screen()
        self.card["assumption_impacts"]["S1"] = dict(item, statement="FIFO queue order")
        with self.assertRaisesRegex(ValueError, "PLACEHOLDER"):
            self.screen()
        self.card["assumption_impacts"]["S1"]["check"] = "verify FIFO order"
        self.card["evidence"] = self.screen()["artifact"]
        self.assertEqual(self.screen()["status"], "REVIEW")
        item["evidence_point"] = {"x": 99, "y": 99}
        with self.assertRaisesRegex(ValueError, "IMPACT_POINT"):
            self.screen()
        item["statement"] = "Other assumption"
        with self.assertRaisesRegex(ValueError, "STATEMENT"):
            self.screen()

    @patch("shutil.which", return_value="available")
    @patch.object(probes, "_lean", return_value=BUILD)
    def test_mathlib_probe_path(self, build, _):
        module = "Mathlib.Basic.Real.Basic"
        self.ed.update(lean_profile="mathlib", lean_imports=[module])
        self.card["definitions"]["reuse"] = "MATHLIB"
        (self.control / "models/DEMO.lean").write_text(MODEL.replace("import Init", "import " + module))
        self.card["evidence"] = self.screen()["artifact"]
        self.assertEqual(self.screen()["status"], "REVIEW")
        _, draft, env = build.call_args.args
        self.assertEqual(env["imports"], [module])
        self.assertIn("import JudgeImports", draft)
        self.assertIn("#print Queue.reserve", draft)
        self.assertIn("#check (Queue.threshold : Prop)", draft)
        self.assertIn("pp.all true", draft)
        self.assertIn("¬ Queue.threshold", draft)

    @unittest.skipUnless(shutil.which("lean") and shutil.which("lake"), "Lean unavailable")
    def test_lean_slice(self):
        row = self.screen()
        self.assertEqual(row["probe"], "pass", row)
        self.card["evidence"] = row["artifact"]
        self.assertEqual(self.screen()["status"], "REVIEW")
        (self.control / "models/DEMO.lean").write_text(MODEL.replace("x - 1", "x - 2"))
        self.assertEqual(self.screen()["probe"], "error")

    @unittest.skipUnless(shutil.which("lean") and shutil.which("lake"), "Lean unavailable")
    def test_signed_catalog_end_to_end(self):
        if __package__:
            from .check_approval import Review, cat
        else:
            from check_approval import Review, cat
        case = Review()
        self.addCleanup(case.doCleanups)
        case.setUp()
        model = MODEL.replace("end Queue", "def step (x : Nat) := reserve x\n"
                              "def failure : Prop := ¬ threshold\nend Queue")
        (case.p / "models/SAMPLE.lean").write_text(model)
        domain = case.ed["domain"]
        domain.update(self.ed["domain"], endpoint=domain["endpoint"])
        case.ed.update(self.ed, id="SAMPLE", domain=domain)
        (case.p / "editions/SAMPLE.json").write_bytes(cat.encoded(case.ed))
        (case.p / "obligations.json").write_bytes(cat.encoded({"SAMPLE": self.ob}))
        case.card = dict(self.card, id="SAMPLE")
        case.card["contract"]["endpoint"] = case.card["blind"]["endpoint"] = domain["endpoint"]
        case.draft.write_bytes(cat.encoded(case.card))
        source, sandbox = f.CONTROL.parent, case.p.parent
        for folder, files in (("ops", ("approval", "catalog", "formation", "probes")),
                              ("control", ("common", "composition", "lean_deps", "submission"))):
            for name in files:
                shutil.copyfile(source/folder/(name+".py"), sandbox/folder/(name+".py"))
        shutil.copytree(f.CONTROL / "schemas", case.p / "schemas")

        def cli(script, *args, blocked=None):
            result = subprocess.run([sys.executable, "-B", "ops/" + script + ".py", *args],
                                    cwd=sandbox, capture_output=True, timeout=90)
            if blocked:
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(blocked, result.stderr.decode())
            else:
                self.assertEqual(result.returncode, 0, result.stderr.decode())
            return result.stdout

        case.card["evidence"] = json.loads(cli("formation", "--emit-evidence"))["SAMPLE"]
        case.draft.write_bytes(cat.encoded(case.card))
        self.assertIn("待签收版本", cli("formation", "--require-lean").decode())
        cli("catalog", blocked="FORMATION_REVIEW")
        self.assertFalse((case.p / "index.json").exists())
        payload = cli("approval", "SAMPLE")
        (case.keys / "payload").write_bytes(payload)
        case.openssl("pkeyutl", "-sign", "-rawin", "-inkey", "test.pem", "-in", "payload",
                     "-out", "sig")
        cli("approval", "SAMPLE", "--attach", str(case.keys / "sig"))
        value = dict(claim="SAMPLE", grade="KEEP", group="unit", reason="queue test",
                     question=case.ed["question"], spec_digest=json.loads(payload)["spec_digest"])
        (case.p / "value.json").write_bytes(cat.encoded([value]))
        cli("catalog")
        cli("catalog", "--check")
        spec = cat.load(case.p / "spec/SAMPLE.json")
        self.assertEqual(spec["formation_digest"], json.loads(payload)["formation_digest"])
        f.approval.verify_frozen(case.p, "SAMPLE", spec)
        case.card["impact"]["change"] = "Change the intended decision after signing"
        case.draft.write_bytes(cat.encoded(case.card))
        cli("catalog", "--check", blocked="FORMATION_APPROVAL_DRIFT")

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
        (self.control / "models/DEMO.lean").write_text(MODEL.replace("atThreshold x (reserve x)", "atThreshold x x"))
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

    @patch("shutil.which", return_value="available")
    @patch.object(probes, "_lean", return_value=BUILD)
    def test_global_quota_and_round_evasion(self, *_):
        self.card["evidence"] = self.screen()["artifact"]
        keys = ["DEMO-A", "DEMO-B", "DEMO-C"]
        cards = {k: dict(self.card, id=k, intent=dict(self.card["intent"], original="Question "+k))
                 for k in keys}
        editions = {k: dict(self.ed, id=k, root="ROOT-"+k) for k in keys}
        self.write("value.json", [{"claim":k,"grade":"KEEP"} for k in keys])
        self.write("obligations.json", dict.fromkeys(keys, self.ob))
        rows = f.screen(self.control, cards, editions)
        self.assertEqual([r["status"] for r in rows], ["REVIEW", "REVIEW", "MERGE"])
        self.assertEqual([r["rank"] for r in rows], [1,1,1])
        for key in keys:
            (self.approvals / (key + ".json")).write_text("{}")
            (self.cards / (key + ".formation.json")).write_text(json.dumps(cards[key]))
        with patch.object(f.approval, "verify", return_value={"signed":True}):
            with self.assertRaisesRegex(ValueError, "FORMATION_BLOCKED"):
                f.validate_catalog(self.control, list(editions.values()))
            previous = f.screen(self.control, cards, editions)[0]["round_digest"]
            cards[keys[2]]["round"] = 2
            with self.assertRaisesRegex(ValueError, "FORMATION_ROUND_CHANGED"):
                f.screen(self.control, cards, editions)
            cards[keys[2]]["previous_round"] = previous
            self.assertEqual(f.screen(self.control, cards, editions)[2]["status"], "REVIEW")
            (self.approvals / "DEMO-A.json").unlink()
            with self.assertRaisesRegex(ValueError, "NO_PREVIOUS_ROUND"):
                f.screen(self.control, cards, editions)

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
