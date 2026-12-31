"""Controller boundaries for idle catalogs and machine-bound task dispatch."""
from copy import deepcopy
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

CONTROL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CONTROL))
sys.path.insert(0, str(CONTROL.parent))
import common
import prepare


class ControllerCatalog(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name) / "control"
        policy = common.load(CONTROL / "policy.json")
        common.save(self.root / "policy.json", policy)
        self.index = dict(repo=policy["repository"], jobs=["BUILD"], claims=[], assessments=[])
        self.path = self.root / "index.json"
        common.save(self.path, self.index)
        (self.root / "schemas").mkdir()
        schema = "schemas/index.schema.json"
        (self.root / schema).write_bytes((CONTROL / schema).read_bytes())
        for module in (common, prepare):
            change = patch.object(module, "C", self.root)
            change.start()
            self.addCleanup(change.stop)

    def populate(self):
        record = dict(schema="formation/2", claim="SAMPLE", round=1, baseline="a"*40,
                      world_digest="b"*64, input_digest="c"*64, evidence_digest="d"*64,
                      round_digest="e"*64, holdout_commitment="f"*64, contribution="COVERAGE")
        spec = dict(formation_digest=common.h(record), claim="SAMPLE@1")
        common.save(self.root / "spec/SAMPLE.json", spec)
        row = dict(id="SAMPLE", family="SAMPLE", root="ROOT-SAMPLE", goal="PROVE", live=True,
                   question="Does it preserve capacity?", formation_digest=spec["formation_digest"],
                   spec_digest=common.h(spec))
        row["formation"] = dict(record=record, row_digest=common.h(row))
        value = dict(claim="SAMPLE", spec_digest=row["spec_digest"], grade="KEEP",
                     group=row["root"], question=row["question"],
                     reason="受保护的机器形成证据已通过核验（COVERAGE）。")
        self.index.update(claims=[row], assessments=[value])
        common.save(self.path, self.index)
        return row

    def test_idle_accepts_no_task_even_with_stale_ticket(self):
        common.check("index", self.index)
        self.assertEqual(common.active_catalog(), {})
        with self.assertRaisesRegex(ValueError, "UNKNOWN_CLAIM"):
            common.metadata("SAMPLE")
        with patch.dict(os.environ, TICKET="T"+"1"*32), patch.object(prepare, "registry") as request:
            with self.assertRaisesRegex(ValueError, "NO_ACTIVE_CLAIMS"):
                prepare.claim()
            request.assert_not_called()

    def test_empty_does_not_mask_schema_drift(self):
        for change in (dict(jobs=[]), dict(claims={}), dict(assessments=None),
                       dict(assessments=[dict(claim="SAMPLE")])):
            invalid = {**self.index, **change}
            with self.subTest(change=change):
                with self.assertRaisesRegex(ValueError, "SCHEMA index"):
                    common.check("index", invalid)
                common.save(self.path, invalid)
                with self.assertRaisesRegex(ValueError, "CATALOG_"):
                    common.active_catalog()

    def test_first_entry_requires_one_matching_keep(self):
        row = self.populate()
        common.check("index", self.index)
        self.assertEqual(common.metadata("SAMPLE"), row)
        value = self.index["assessments"][0]
        for change in (dict(claims=[row, row]), dict(assessments=[]),
                       dict(assessments=[dict(value, spec_digest="b"*64)]),
                       dict(assessments=[dict(value, grade="DROP")]),
                       dict(assessments=[dict(value, group="arbitrary")]),
                       dict(assessments=[dict(value, reason="arbitrary")]),
                       dict(assessments=[dict(value, question="arbitrary")])):
            common.save(self.path, {**self.index, **change})
            with self.assertRaisesRegex(ValueError, "CATALOG_"):
                common.active_catalog()

    def test_schema_and_controller_reject_unusable_records_even_when_rehashed(self):
        original = self.populate()
        for change in (dict(round=0), dict(baseline="a"*64), dict(holdout_commitment=""),
                       dict(input_digest="bad"), dict(contribution="EXPLORE"),
                       dict(grade="KEEP"), dict(schema="other")):
            row = deepcopy(original)
            record = row["formation"]["record"]
            record.update(change)
            row["formation_digest"] = common.h(record)
            row["formation"]["row_digest"] = common.h({k:v for k,v in row.items() if k != "formation"})
            index = dict(self.index, claims=[row])
            common.save(self.path, index)
            with self.subTest(change=change):
                with self.assertRaisesRegex(ValueError, "SCHEMA index"):
                    common.check("index", index)
                with self.assertRaisesRegex(ValueError, "CATALOG_FORMATION_RECORD"):
                    common.active_catalog()

    def test_task_rechecks_direction_and_machine_record(self):
        row = self.populate()
        meta = dict(claim="SAMPLE", phase="ADMIT")
        with self.assertRaisesRegex(ValueError, "UNDECLARED_DIRECTION"):
            prepare.formed_claim(dict(meta, phase="REFUTE"))
        # This unit test checks delegation. The synthetic round exercises the real file binding.
        with patch("ops.formation.verify_frozen") as verify:
            self.assertEqual(prepare.formed_claim(meta), row)
            verify.assert_called_once_with(self.root, "SAMPLE", common.load(self.root / "spec/SAMPLE.json"))
            verify.side_effect = ValueError("FROZEN_INPUT_CHANGED")
            with self.assertRaisesRegex(ValueError, "FROZEN_INPUT_CHANGED"):
                prepare.formed_claim(meta)
        row["formation"]["record"]["world_digest"] = "1"*64
        common.save(self.path, self.index)
        with self.assertRaisesRegex(ValueError, "CATALOG_FORMATION_RECORD"):
            prepare.formed_claim(meta)
        row["formation_digest"] = common.h(row["formation"]["record"])
        common.save(self.path, self.index)
        with self.assertRaisesRegex(ValueError, "CATALOG_FORMATION_ROW"):
            prepare.formed_claim(meta)
        row["formation"]["row_digest"] = common.h({k:v for k,v in row.items() if k != "formation"})
        common.save(self.path, self.index)
        with self.assertRaisesRegex(ValueError, "FORMATION_DIGEST"):
            prepare.formed_claim(meta)
        del row["formation_digest"]
        common.save(self.path, self.index)
        with self.assertRaisesRegex(ValueError, "SCHEMA index"):
            common.check("index", self.index)
        with self.assertRaisesRegex(ValueError, "CATALOG_CLAIM"):
            prepare.formed_claim(meta)


if __name__ == "__main__":
    unittest.main()
