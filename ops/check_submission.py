"""Local checks for phase separation, no Git writes, Lean execution or remote access."""
from pathlib import Path
import json
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"control"))
sys.path.insert(0, str(ROOT))

import kernel
import prepare
from ops import submit


GOALS = {"DEMO": {"admit": {"Task.admit": "True"}, "final": {"Task.prove": "True"}}}
BASE = {"Model.lean": "import Init\n",
        "Admission.lean": "theorem Task.admit : True := by\n  trivial\n"}
FULL = dict(BASE, **{"Proof.lean": "theorem Task.prove : True := by\n  exact Task.admit\n"})


def grammar(phase, files):
    job = {"id": "DEMO", "meta": {"phase": phase}, "parts": files}
    with patch.object(kernel, "load", return_value=GOALS):
        return kernel.grammar(job)[0]


class Phases(unittest.TestCase):
    def test_gateway_worker_and_build_agree_about_paths(self):
        for phase in ("ADMIT", "PROVE", "REFUTE", "REPLAY"):
            for files in (BASE, FULL):
                ok = (phase == "ADMIT") == (files is BASE)
                with self.subTest(phase=phase, files=sorted(files)), tempfile.TemporaryDirectory() as t:
                    for k, v in files.items():
                        (Path(t)/k).write_text(v)
                    tree = {"submission/"+name: value for name, value in files.items()}
                    if ok:
                        self.assertEqual(set(submit.candidate_files(t, phase)), set(files))
                        self.assertEqual(prepare.submitted_paths({}, tree, phase), set(tree))
                        self.assertEqual("Task.prove" in grammar(phase, files), files is FULL)
                    else:
                        with self.assertRaisesRegex(ValueError, "CANDIDATE_PATHS"), \
                                patch.object(submit.subprocess, "run", side_effect=AssertionError):
                            submit.push("submit/demo", t, "a"*40, phase=phase)
                        with self.assertRaisesRegex(ValueError, "CANDIDATE_PATHS"):
                            prepare.submitted_paths({}, tree, phase)
                        with self.assertRaisesRegex(ValueError, "CANDIDATE_PATHS"):
                            grammar(phase, files)

    def test_discovery_leads_carry_no_admission_decisions(self):
        lead = dict(id="TRACE", title="Trace boundary", question="When is capacity exhausted?",
                    source="https://example.org/rules", anchor="section two",
                    attack="Replay simultaneous arrivals", impact="Check dispatch safety")
        self.assertEqual(prepare.discovery_leads(json.dumps([lead])), [lead])
        self.assertEqual(prepare.discovery_leads("[]"), [])
        for bad in (dict(lead, grade="KEEP"), dict(lead, rating=10), dict(lead, question="  "),
                    dict(lead, source="file:///tmp/example"), dict(lead, anchor=None),
                    dict(lead, impact="x"*401), dict(lead, id="bad")):
            with self.subTest(bad=bad), self.assertRaisesRegex(ValueError, "DISCOVERY_TRACE"):
                prepare.discovery_leads(json.dumps([bad]))
        with self.assertRaisesRegex(ValueError, "DISCOVERY_CAP"):
            prepare.discovery_leads(json.dumps([lead]*5))

    def test_task_paths_are_not_inferred_from_blobs(self):
        tree = {"submission/"+k: v for k, v in BASE.items()}
        self.assertEqual(len(prepare.submitted_paths({}, dict(tree, **{"submission/proposal.json": "[]"}), "ADMIT")), 3)
        with self.assertRaisesRegex(ValueError, "CANDIDATE_PATHS"):
            prepare.submitted_paths({}, tree, "BAD")
        for k in ("submission/proof.lean", "unapproved/Proof.lean", "submission/sub/Proof.lean"):
            with self.assertRaisesRegex(ValueError, "CANDIDATE_PATHS"):
                prepare.submitted_paths({}, {**tree, k:""}, "ADMIT")
        with self.assertRaisesRegex(ValueError, "PIN_MISMATCH"):
            prepare.submitted_paths({"original": "a"}, {**tree, "original": "b"}, "ADMIT")

    def test_imports_and_placeholders_rejected_at_gateway_and_build(self):
        for part in ("Proof.lean", "Admission.lean"):
            for token in ("import Mathlib", "import Batteries.Data.Nat.Lemmas", "admit", "sorry",
                          "exact _root_.sorryAx True false", "set_option autoImplicit true",
                          "native_decide", "decide +native", "Lean.ofReduceBool", "Lean.ofReduceNat",
                          "run_meta skip", "#print axioms Task.admit",
                          "axiom x : True", "run_tac skip", "def x := 1", "example : True := by trivial"):
                with self.subTest(part=part, token=token):
                    source = FULL[part] + "  " + token + "\n"
                    with self.assertRaisesRegex(ValueError, "FORBIDDEN_PROOF"):
                        submit.assertclean({part:source.encode()})
                    with self.assertRaisesRegex(ValueError, "FORBIDDEN_PROOF"):
                        grammar("PROVE", {**FULL, part:source})

    def test_admission_cannot_smuggle_final_header(self):
        with self.assertRaisesRegex(ValueError, "TARGET_HEADER_Admission.lean"):
            grammar("ADMIT", {**BASE, "Admission.lean": BASE["Admission.lean"] + FULL["Proof.lean"]})

    def test_controller_audits_only_the_current_phase(self):
        for phase, parts, expected in [("ADMIT", BASE, ["Task.admit"]),
                                       ("PROVE", FULL, ["Task.admit", "Task.prove"])]:
            job = dict(id="DEMO", meta=dict(phase=phase), parts=parts)
            with patch.object(kernel, "load", return_value=GOALS):
                files, targets = kernel.project(job, kernel.lean_deps.environment(None))
            self.assertEqual(targets, expected)
            self.assertEqual([s for s in files["Solution.lean"].splitlines() if s.startswith("#")],
                             ["#print axioms " + name for name in expected])

    def test_full_axiom_reports_required_for_every_target(self):
        targets = ["Task.admit", "Task.prove"]
        first = "info: Solution.lean:8:0: 'Task.admit' does not depend on any axioms\n"
        second = "info: Solution.lean:9:0: 'Task.prove' depends on axioms: [propext,\n Classical.choice, Quot.sound]\n"
        kernel.check_axioms(first + second, targets)
        for log in (first, first * 2, first + second * 2, first + second[:-2]):
            with self.assertRaisesRegex(ValueError, "AXIOM_REPORT"):
                kernel.check_axioms(log, targets)
        for ax in ("sorryAx", "Lean.ofReduceBool", "customAssumption"):
            with self.assertRaisesRegex(ValueError, "FORBIDDEN_AXIOM"):
                kernel.check_axioms(first + second.replace("Quot.sound", ax), targets)


class Composition(unittest.TestCase):
    left = "theorem Task.left : 0 ≤ (1 : Nat) := by\n  decide\n"
    right = "theorem Task.right : (1 : Nat) ≤ 2 := by\n  decide\n"
    conclusion = "theorem Task.prove : 0 ≤ (2 : Nat) := by\n"

    def project(self, proof, phase="PROVE", direct=False):
        negative = phase in ("REFUTE", "REPLAY")
        target = "Task.refute" if negative else "Task.prove"
        ty = "¬ ((2 : Nat) < 0)" if negative else "0 ≤ (2 : Nat)"
        final = {"Task.left": "0 ≤ (1 : Nat)", target: ty, "Task.right": "(1 : Nat) ≤ 2"}
        goals = {"DEMO": dict(GOALS["DEMO"], final=final)}
        term = "Nat.le_trans Task.left Task.right"
        plan = dict(claim="DEMO", target=target, basis="transitivity",
                    branches=[dict(label=n, lemmas=["Task." + n]) for n in ("left", "right")],
                    body="  exact " + (f"Nat.not_lt_of_ge ({term})" if negative else term))
        parts = BASE if proof is None else {**BASE, "Proof.lean": proof}
        job = dict(id="DEMO", meta=dict(phase=phase), parts=parts)
        with patch.object(kernel, "load", return_value=goals), \
                patch("composition.plan", return_value=None if direct else plan):
            files, targets = kernel.project(job, kernel.lean_deps.environment(None))
        solution = files["Solution.lean"]
        self.assertEqual([s for s in solution.splitlines() if s.startswith("#")],
                         ["#print axioms " + name for name in targets])
        return solution, targets

    def test_leaves_supply_the_original_conclusion_after_assembly(self):
        source, targets = self.project(self.left + self.right)
        self.assertEqual(targets, ["Task.compose", "Task.admit", "Task.left", "Task.right",
                                   "Task.assembled", "Task.prove"])
        self.assertIn("exact Task.compose Task.left Task.right\n\n" + self.conclusion +
                      "  exact Task.assembled\n", source)
        old, targets = self.project(self.left + self.conclusion + "  decide\n" + self.right)
        self.assertEqual(targets.count("Task.prove"), 1)
        self.assertEqual(old.count(self.conclusion), 1)
        self.assertIn("theorem Task.assembled", old)

    def test_only_the_composed_conclusion_is_optional(self):
        for bad in (self.left, self.left * 2, self.left + self.conclusion + "  decide\n",
                    self.left + self.right.replace("≤ 2", "≤ 3")):
            with self.assertRaisesRegex(ValueError, "TARGET_HEADER_Proof"):
                self.project(bad)
        with self.assertRaisesRegex(ValueError, "TARGET_HEADER_Proof"):
            self.project(self.left + self.right, direct=True)
        source, targets = self.project(None, "ADMIT")
        self.assertEqual(targets, ["Task.compose", "Task.admit"])
        self.assertNotIn("Task.assembled", source)
        self.assertNotIn("Task.prove", source)

    def test_replay_consumes_assembled_refutation(self):
        source, targets = self.project(self.left + self.right, "REPLAY")
        self.assertEqual(targets[-3:], ["Task.assembled", "Task.refute", "Task.replay"])
        self.assertIn("theorem Task.refute : ¬ ((2 : Nat) < 0) := by\n  exact Task.assembled", source)
        self.assertIn("theorem Task.replay : ¬ ((2 : Nat) < 0) := by\n  exact Task.refute", source)


if __name__ == "__main__":
    unittest.main()
