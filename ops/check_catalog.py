"""Offline freeze regressions. Only temporary copies are ever changed."""
from copy import deepcopy
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

if __package__:
    from . import catalog as cat
else:
    import catalog as cat

import composition


class Bindings(unittest.TestCase):
    def setUp(self):
        self.eds = [cat.load(p) for p in sorted((cat.P / "editions").glob("*.json"))]
        self.ob = cat.load(cat.P / "obligations.json")
        self.anchors = {v["id"]: v for v in cat.load(cat.P / "sources.json")}
        self.policy = cat.load(cat.P / "policy.json")

    def test_actual_bindings_and_anchors(self):
        self.assertTrue(self.eds)
        self.assertEqual({a for ed in self.eds for a in ed["domain"]["anchors"]}, set(self.anchors))
        for ed in self.eds:
            with self.subTest(claim=ed["id"]):
                ids = cat.declarations(cat.model_path(ed).read_text())
                rows = cat.assumptions(ed, ids)
                self.assertEqual([a["statement"] for a in rows],
                                 ed["domain"]["scope_conditions"] + ed["domain"]["external"])
                for row in rows:
                    self.assertNotIn("predicate", row)
                    self.assertTrue(set(row["lean"]) <= ids)
                    self.assertTrue(row["scope_note"].strip())
                    self.assertEqual(row["known_by"], "INIT" if row["class_id"] == "SCOPE" else "EXOGENOUS")

    def test_comments_and_strings_never_supply_an_identifier(self):
        code = ('namespace Sample\n/- def fake : Prop := True -/\n'
                'def title := "def fake2 := 1"\n-- def ghost := 2\n'
                'section Local\ndef threshold := 4\nend Local\nend Sample\n')
        self.assertEqual(cat.declarations(code), {"Sample.title", "Sample.threshold"})

    def test_unbound_and_placeholder_assumptions(self):
        source = self.eds[0]
        ids = cat.declarations(cat.model_path(source).read_text())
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
        for ed in self.eds:
            key = ed["id"]
            goal = "Task.prove" if ed["goal"] == "PROVE" else "Task.refute"
            ob = deepcopy(self.ob[key])
            original = ob["final"][goal]
            ob["final"][goal] = original.removeprefix("¬ ") if original.startswith("¬ ") else "¬ " + original
            with self.subTest(claim=key), self.assertRaisesRegex(ValueError, "OBLIGATION_POLARITY"):
                cat.materialize(ed, ob, self.anchors, self.policy, None)
            ob = deepcopy(self.ob[key])
            ob["admit"]["Task.hiddenAnswer"] = original
            with self.assertRaisesRegex(ValueError, "OBLIGATION_POLARITY"):
                cat.materialize(ed, ob, self.anchors, self.policy, None)
            ob = deepcopy(self.ob[key])
            ob["admit"][goal] = original
            with self.assertRaisesRegex(ValueError, "OBLIGATION_POLARITY"):
                cat.materialize(ed, ob, self.anchors, self.policy, None)
            with self.assertRaisesRegex(ValueError, "UNBOUND"):
                cat.materialize({**ed, "negation": "Missing.failure"}, self.ob[key], self.anchors,
                                self.policy, None)


class Freeze(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.p = Path(tmp.name) / "control"
        for folder in ("editions", "models", "plans", "spec", "bindings", "routes"):
            shutil.copytree(cat.P / folder, self.p / folder)
        for filename in ("sources", "obligations", "migration_reviews", "policy", "value", "index"):
            shutil.copyfile(cat.P / f"{filename}.json", self.p / f"{filename}.json")
        cards = cat.P.parent / "ops/research/cards"
        for f in cards.glob("*.formation.json"):
            dest = self.p.parent / "ops/research/cards" / f.name
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(f, dest)
        for obj, name in ((cat, "P"), (composition, "C")):
            ctx = patch.object(obj, name, self.p)
            ctx.start()
            self.addCleanup(ctx.stop)

    def test_deterministic_live_catalog(self):
        output = cat.catalog()
        self.assertTrue(output)
        for path, data in output.items():
            self.assertEqual(path.read_bytes(), data, str(path.relative_to(self.p)))

    def test_unreferenced_and_duplicate_anchors(self):
        path = self.p / "sources.json"
        data = cat.load(path)
        for row, why in ((data[0], "DUPLICATE_ANCHOR"), ({**data[0], "id": "ORPHAN"}, "ANCHOR_SET")):
            path.write_bytes(cat.encoded([*data, row]))
            with self.subTest(error=why), self.assertRaisesRegex(ValueError, why):
                cat.catalog()

    def test_orphan_inputs_and_outputs(self):
        for folder, name, why in (("plans", "ORPHAN.json", "ORPHAN_PLAN"),
                                  ("models", "ORPHAN.lean", "MODEL_SET"),
                                  ("spec", "ORPHAN.json", "ORPHAN_spec"),
                                  ("bindings", "ORPHAN.json", "ORPHAN_bindings"),
                                  ("routes", "ORPHAN.json", "ORPHAN_routes")):
            path = self.p / folder / name
            path.write_text("{}")
            with self.subTest(folder=folder), self.assertRaisesRegex(ValueError, why):
                cat.catalog()
            path.unlink()
        path = self.p / "obligations.json"
        path.write_bytes(cat.encoded({**cat.load(path), "ORPHAN": {}}))
        with self.assertRaisesRegex(ValueError, "OBLIGATION_SET"):
            cat.catalog()

    def test_review_snapshot_and_value_pins(self):
        for filename, why in (("migration_reviews", "REVIEW_SNAPSHOT_CHANGED"),
                              ("value", "REVIEW_THIS_EDITION")):
            path = self.p / f"{filename}.json"
            original = path.read_bytes()
            data = cat.load(path)
            if filename == "migration_reviews":
                data.clear()
            else:
                data[0]["spec_digest"] = "0" * 64
            path.write_bytes(cat.encoded(data))
            with self.assertRaisesRegex(ValueError, why):
                cat.catalog()
            path.write_bytes(original)

    def test_drift_requires_new_formation_before_any_writes(self):
        review = cat.load(self.p / "migration_reviews.json")
        ed = next(ed for path in sorted((self.p / "editions").glob("*.json"))
                  if (ed := cat.load(path))["id"] in review and (self.p / "plans" / path.name).exists())
        key = ed["id"]
        inputs = [cat.model_path(ed), self.p / "editions" / f"{key}.json",
                  self.p / "plans" / f"{key}.json", self.p / "sources.json", self.p / "obligations.json"]
        original = (self.p / "index.json").read_bytes()
        for path in inputs:
            saved = path.read_bytes()
            if path.suffix == ".lean":
                path.write_bytes(saved + b"\n-- changed model\n")
            else:
                data = cat.load(path)
                if path.name == "sources.json":
                    ref = next(r for r in data if r["id"] == ed["domain"]["anchors"][0])
                    ref["locator"] += " drift"
                elif path.name == "obligations.json":
                    data[key]["admit"]["Task.admit"] = "True"
                elif path.parent.name == "editions":
                    data["question"] += " drift"
                else:
                    data["branches"][0]["label"] += " drift"
                path.write_bytes(cat.encoded(data))
            with self.subTest(path=path), patch.object(sys, "argv", ["catalog.py"]), \
                    self.assertRaisesRegex(ValueError, "FORMATION_CARD_SET"):
                cat.main()
            self.assertEqual((self.p / "index.json").read_bytes(), original)
            path.write_bytes(saved)

    def test_check_mode_only_detects_staleness(self):
        path = self.p / "index.json"
        path.write_bytes(b"{}")
        with patch.object(sys, "argv", ["catalog.py", "--check"]), \
                self.assertRaisesRegex(ValueError, "STALE_CATALOG"):
            cat.main()
        self.assertEqual(path.read_bytes(), b"{}")


if __name__ == "__main__":
    unittest.main()
