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


if __name__ == "__main__":
    unittest.main()
