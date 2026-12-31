"""Controller boundaries for idle catalogs and signed task dispatch."""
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
        spec = dict(formation_digest="a"*64, claim="SAMPLE@1")
        common.save(self.root / "spec/SAMPLE.json", spec)
        row = dict(id="SAMPLE", family="SAMPLE", root="ROOT-SAMPLE", goal="PROVE", live=True,
                   formation_digest=spec["formation_digest"], spec_digest=common.h(spec))
        row["approval"] = dict(payload=dict(formation_digest=row["formation_digest"],
                                           row_digest=common.h(row)), signature="invalid")
        value = dict(claim="SAMPLE", spec_digest=row["spec_digest"], grade="KEEP",
                     group="test", question="Question", reason="External regression")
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
        for change in (dict(claims=[row, row]), dict(assessments=[]),
                       dict(assessments=[dict(claim="SAMPLE", grade="KEEP", spec_digest="b"*64)]),
                       dict(assessments=[dict(self.index["assessments"][0], grade="DROP")])):
            common.save(self.path, {**self.index, **change})
            with self.assertRaisesRegex(ValueError, "CATALOG_"):
                common.active_catalog()

    def test_task_rechecks_direction_digest_and_approval(self):
        row = self.populate()
        meta = dict(claim="SAMPLE", phase="ADMIT")
        with self.assertRaisesRegex(ValueError, "UNDECLARED_DIRECTION"):
            prepare.reviewed_claim(dict(meta, phase="REFUTE"))
        with self.assertRaisesRegex(ValueError, "FORMATION_APPROVAL_MISSING"):
            prepare.reviewed_claim(meta)
        # The signature protocol is exercised separately in the freeze tests.
        with patch("ops.approval.verify_frozen") as verify:
            self.assertEqual(prepare.reviewed_claim(meta), row)
            verify.assert_called_once_with(self.root, "SAMPLE", common.load(self.root / "spec/SAMPLE.json"))
        row["formation_digest"] = "b"*64
        common.save(self.path, self.index)
        with self.assertRaisesRegex(ValueError, "CATALOG_APPROVAL"):
            prepare.reviewed_claim(meta)
        row["approval"]["payload"].update(formation_digest=row["formation_digest"],
                                          row_digest=common.h({k:v for k,v in row.items() if k != "approval"}))
        common.save(self.path, self.index)
        with self.assertRaisesRegex(ValueError, "FORMATION_DIGEST"):
            prepare.reviewed_claim(meta)
        del row["formation_digest"]
        common.save(self.path, self.index)
        with self.assertRaisesRegex(ValueError, "SCHEMA index"):
            common.check("index", self.index)
        with self.assertRaisesRegex(ValueError, "CATALOG_CLAIM"):
            prepare.reviewed_claim(meta)


if __name__ == "__main__":
    unittest.main()
