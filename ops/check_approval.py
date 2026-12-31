"""Exercise detached review signatures against an isolated, synthetic catalog."""
import base64
from copy import deepcopy
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

if __package__:
    from . import approval
    from .check_catalog import Sandbox, cat
else:
    import approval
    from check_catalog import Sandbox, cat


class Review(Sandbox):
    def openssl(self, *args):
        return subprocess.run(["openssl", *args], cwd=self.keys, check=True,
                              capture_output=True, timeout=10).stdout

    def signer(self):
        self.openssl("genpkey", "-algorithm", "ed25519", "-out", "test.pem")
        public = self.openssl("pkey", "-in", "test.pem", "-pubout", "-outform", "DER")
        return base64.b64encode(public).decode()

    def setUp(self):
        super().setUp()
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.keys = Path(tmp.name)
        env = patch.dict(os.environ, WB_REVIEW_PUBLIC_KEY=self.signer())
        env.start()
        self.addCleanup(env.stop)
        root = self.p.parent
        for name in ("lean-toolchain", "control/toolchain/lean-packages.json",
                     "control/toolchain/lakefile.toml"):
            (root / name).parent.mkdir(parents=True, exist_ok=True)
            (root / name).write_bytes((approval.CONTROL.parent / name).read_bytes())
        self.row = dict(id="SAMPLE", status="REVIEW", probe="pass", digest="b" * 64)
        self.claim, self.data = self.write_candidate(self.row["digest"])
        self.spec = self.data["spec/SAMPLE.json"]
        self.card = dict(id="SAMPLE", impact=dict(system="Queue scheduler",
                         decision="Dispatch two jobs together", change="Require three free slots"))
        self.draft = root / "ops/research/cards/SAMPLE.formation.json"
        self.draft.parent.mkdir(parents=True)
        self.draft.write_bytes(cat.encoded(self.card))
        self.receipt = approval.path(self.p, "SAMPLE")
        self.receipt.parent.mkdir(parents=True)

    def sign(self):
        payload = approval.request(self.p, self.card, self.row)
        (self.keys / "payload").write_bytes(approval.canon(payload))
        raw = self.openssl("pkeyutl", "-sign", "-rawin", "-inkey", "test.pem", "-in", "payload")
        receipt = dict(payload=payload, signature=base64.b64encode(raw).decode())
        self.receipt.write_bytes(approval.canon(receipt) + b"\n")
        return receipt

    def freeze(self):
        receipt = self.sign()
        for name, value in self.data.items():
            path = self.p / name
            path.parent.mkdir(exist_ok=True)
            path.write_bytes(cat.encoded(value))
        index = dict(repo=self.policy["repository"], jobs=["BUILD"],
                     claims=[dict(self.claim, approval=receipt)], assessments=cat.load(self.p / "value.json"))
        (self.p / "index.json").write_bytes(cat.encoded(index))
        return receipt

    def test_detached_signature_verifies_draft_and_frozen_bytes(self):
        receipt = self.freeze()
        self.assertEqual(receipt["payload"]["impact"], self.card["impact"])
        self.assertEqual(approval.verify(self.p, self.card, self.row), receipt)
        approval.verify_frozen(self.p, "SAMPLE", self.spec)

    def test_missing_forged_or_wrong_signer(self):
        with self.assertRaisesRegex(ValueError, "FORMATION_APPROVAL_MISSING"):
            approval.verify(self.p, self.card, self.row)
        receipt = self.sign()
        forged = dict(receipt, signature=base64.b64encode(bytes(64)).decode())
        self.receipt.write_bytes(approval.canon(forged) + b"\n")
        with self.assertRaisesRegex(ValueError, "FORMATION_SIGNATURE"):
            approval.verify(self.p, self.card, self.row)
        self.receipt.write_bytes(approval.canon(receipt) + b"\n")
        for other, error in ((self.signer(), "FORMATION_SIGNATURE"), ("", "FORMATION_REVIEW_PUBLIC_KEY")):
            with patch.dict(os.environ, WB_REVIEW_PUBLIC_KEY=other), self.assertRaisesRegex(ValueError, error):
                approval.verify(self.p, self.card, self.row)

    def test_signature_does_not_transfer_to_changed_draft_or_review(self):
        self.freeze()
        with self.assertRaisesRegex(ValueError, "FORMATION_APPROVAL_DRIFT"):
            approval.verify(self.p, self.card, dict(self.row, digest="f" * 64))
        self.card["impact"]["decision"] = "Dispatch three jobs"
        self.draft.write_bytes(cat.encoded(self.card))
        with self.assertRaisesRegex(ValueError, "FORMATION_APPROVAL_DRIFT"):
            approval.verify(self.p, self.card, self.row)
        with self.assertRaisesRegex(ValueError, "FORMATION_APPROVAL_DRIFT"):
            approval.verify_frozen(self.p, "SAMPLE", self.spec)

    def test_no_request_for_unreviewed_or_unusable_candidates(self):
        for row in (dict(self.row, status="MERGE"), dict(self.row, probe="static-only")):
            with self.assertRaisesRegex(ValueError, "FORMATION_NOT_REVIEWED"):
                approval.request(self.p, self.card, row)
        for value in ("", "TODO write impact", self.card["impact"]["change"]):
            card = deepcopy(self.card)
            card["impact"]["decision"] = value
            self.draft.write_bytes(cat.encoded(card))
            with self.assertRaisesRegex(ValueError, "FORMATION_IMPACT"):
                approval.request(self.p, card, self.row)

    def test_frozen_spec_and_inputs_are_bound(self):
        self.freeze()
        for name in ("spec/SAMPLE.json", "editions/SAMPLE.json", "models/SAMPLE.lean",
                     "toolchain/lean-packages.json", "toolchain/lakefile.toml", "policy.json"):
            path = self.p / name
            before = path.read_bytes()
            path.write_bytes(before + b"\n")
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, "FORMATION_.*DRIFT"):
                approval.verify_frozen(self.p, "SAMPLE", self.spec)
            path.write_bytes(before)
        for name, changed in (("sources", [dict(self.anchors["RULE"], locator="new rule")]),
                              ("obligations", {"SAMPLE": dict(self.ob, final={"Task.prove": "True"})})):
            path = self.p / (name + ".json")
            before = path.read_bytes()
            path.write_bytes(cat.encoded(changed))
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, "FORMATION_APPROVAL_DRIFT"):
                approval.verify_frozen(self.p, "SAMPLE", self.spec)
            path.write_bytes(before)


if __name__ == "__main__":
    unittest.main()
