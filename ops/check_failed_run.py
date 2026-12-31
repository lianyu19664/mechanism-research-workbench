"""Offline failed-run intake tests. All response bodies and diagnostic logs are synthetic."""
import copy
import json
from pathlib import Path
import unittest
from unittest.mock import patch

if __package__:
    from . import failed_run as api
else:
    import failed_run as api

BASE, HEAD = "1"*40, "2"*40
RUN, CLAIM = "80041", "ST"
BODY = json.loads((Path(__file__).parent/"fixtures/failed-run.json").read_bytes())
HANDOFF = dict(claim=CLAIM, phase="REFUTE", role="solver", file="Proof.lean",
               line=2, column=6, category="TYPE_MISMATCH")


def sample():
    return copy.deepcopy(BODY)


def at(row, path):
    for k in path.split("."):
        row = row[int(k) if k.isdigit() else k]
    return row


class Transport:
    def __init__(self, *responses):
        self.responses = iter(responses)
        self.calls = []
        self.closed = 0

    def connect(self, host, timeout):
        self.host = host
        self.status, obj = next(self.responses)
        self.content = json.dumps(obj).encode()
        return self

    def request(self, method, path, headers):
        self.calls.append((method, self.host, path, headers))

    def getresponse(self):
        return self

    def getheader(self, name):
        return "0" if self.status == 403 else None

    def read(self, length):
        return self.content[:length]

    def close(self):
        self.closed += 1


class Intake(unittest.TestCase):
    def run_case(self, body, run=RUN, claim=CLAIM, baseline=BASE, public=False):
        out = api.intake(run, claim, baseline, body, now=1000, public=public)
        for token in (BASE, HEAD, BODY["ticket"], "OMIT_ME", "https://", "submit/", "private"):
            self.assertNotIn(token, json.dumps(out))
        return out

    def assert_blocked(self, out):
        self.assertEqual(out["repair"], "HOLD")
        self.assertIsNone(out["handoff"])
        self.assertNotIn("report", out)

    def test_current_and_metadata_only(self):
        body = sample()
        out = self.run_case(body)
        self.assertEqual((out["status"], out["repair"]), ("CURRENT", "CHECK_LINEAGE_AND_BUDGET"))
        self.assertEqual(out["handoff"], HANDOFF)
        self.assertEqual(out["report"]["secondary_failures"], 1)
        self.assertEqual(out["report"]["runner_seconds"], 9)
        body.pop("diagnostic")
        body.pop("brief")
        out = self.run_case(body)
        self.assertEqual(out["report"]["cause"], "KERNEL_REVIEW")
        self.assertIsNone(out["handoff"])
        self.assertEqual(out["repair"], "HOLD")

    def test_exact_run_and_ticket_required(self):
        body = sample()
        for kw in (dict(run=1.0), dict(run=True), dict(run="080041"), dict(run="80042"),
                   dict(run="80041/attempts/2"),dict(claim="PF"), dict(baseline="3"*40)):
            self.assert_blocked(self.run_case(body, **kw))
        body.pop("ticket")
        self.assert_blocked(self.run_case(body))
        body = sample()
        body["state"]["runs"].append(body["state"]["runs"][0].copy())
        self.assert_blocked(self.run_case(body))
        body = sample()
        body["state"]["proofs"].append({"run":RUN})
        self.assert_blocked(self.run_case(body))

    def test_reject_binding_changes(self):
        edits = {
            "workflow":dict(id=1, head_sha=HEAD, path="owner.yml", display_title="verify/T"+"5"*32,
                            head_branch="side", event="push", status="queued", run_attempt=True, conclusion="success"),
            "workflow.repository":dict(full_name="OMIT_ME", id=22, private=True),
            "workflow.head_repository":dict(id=3232), "workflow.actor":dict(id=11),
            "workflow.triggering_actor":dict(id=11), "state.runs.0":dict(claim="PF", baseline=HEAD,
                result_id="OMIT_ME", code="RED_DIFF", attempt=True, ticket="T"+"5"*32),
            "brief":dict(head=BASE,ticket="T"+"0"*32, attempt=2, phase="ADMIT", jobs="{}"),
            "diagnostic":dict(head="4"*40, run="4", claim="PF", phase="ADMIT", job_id=95001,
                              job="SEAL", run_attempt=2, attempt=True, workflow={}),
            "listing.jobs.1":dict(id=95003,run_id=9,run_attempt=2,head_branch="side",
                                  head_sha=HEAD,status="queued",conclusion="success",steps=[]),
            "listing.jobs.1.steps.0":dict(number=8, status="queued"),
            "listing":dict(total_count=5),
        }
        for path, changes in edits.items():
            for key, value in changes.items():
                with self.subTest(path=path, key=key):
                    body = sample()
                    at(body,path)[key] = value
                    self.assert_blocked(self.run_case(body))

    def test_public_fixed_endpoints_no_credentials(self):
        body = sample()
        body["workflow"]["logs_url"] = "https://OMIT_ME/"
        body["listing"]["jobs"][0]["url"] = "https://OMIT_ME/"
        service = Transport(*[(200,body.pop(k)) for k in ("workflow","listing","state")])
        with patch.object(api.http.client,"HTTPSConnection",service.connect):
            self.assertEqual(self.run_case(body,public=True)["handoff"], HANDOFF)
        base = "/repos/"+api.REPOSITORY+"/actions/runs/"+RUN
        self.assertEqual([(m,h,p) for m,h,p,_ in service.calls], [
            ("GET",api.GITHUB,base), ("GET",api.GITHUB,base+"/attempts/1/jobs?per_page=50"),
            ("GET",api.WORKER,"/api/state?archive=1")])
        self.assertEqual(service.closed, 3)
        self.assertTrue(all(set(h) == {"User-Agent","Accept","Cache-Control"} for *_,h in service.calls))

    def test_transport_failures_do_not_follow_redirects_or_retry(self):
        body = {"ticket":BODY["ticket"]}
        for status, label in [(302,"PUBLIC_METADATA_UNAVAILABLE"),(429,"PUBLIC_RATE_LIMIT"),
                              (403,"PUBLIC_RATE_LIMIT"),(503,"PUBLIC_METADATA_UNAVAILABLE")]:
            service = Transport((status,{"Location":"https://OMIT_ME/"}))
            with patch.object(api.http.client,"HTTPSConnection",service.connect):
                out = self.run_case(body,public=True)
            self.assertEqual(out["status"], label)
            self.assertEqual((service.closed, len(service.calls)), (1,1))
            self.assert_blocked(out)
        with patch.object(api.http.client,"HTTPSConnection",side_effect=OSError("OMIT_ME")):
            self.assert_blocked(self.run_case(body,public=True))

    def test_no_implicit_fetch_and_no_mixed_sources(self):
        body = sample()
        body["state"]["url"]="https://OMIT_ME/state"
        with patch.object(api.http.client,"HTTPSConnection",side_effect=AssertionError):
            self.assertEqual(self.run_case(body)["handoff"],HANDOFF)
            self.assert_blocked(self.run_case(body,public=True))
            self.assert_blocked(self.run_case({"ticket":body["ticket"]}))
            self.assert_blocked(self.run_case({"ticket":body["ticket"]},run="https://OMIT_ME",public=True))
            self.assert_blocked(self.run_case({},public=True))
            body["workflow"]="https://OMIT_ME/wf"
            self.assert_blocked(self.run_case(body))

    def test_no_handoff_for_history_or_closed_lineage(self):
        for path, key, value in [
                ("state","baseline","8"*40), ("state","tracking",[]), ("state","proofs",[]),
                ("state.queue.0","state","LEASED"),("state.nodes.0","stage","CONFLICT"),
                ("state.budgets.0","no_gain",2), ("state.budgets.0","blocked",True),
                ("state.catalog.0","live",False), ("state.tracking.0","attempt",2)]:
            body = sample()
            at(body,path)[key] = value
            out = self.run_case(body)
            self.assertEqual(out["status"], "HISTORICAL" if key=="baseline" else "CURRENT")
            self.assertEqual(out["repair"], "HOLD")
            self.assertIsNone(out["handoff"])
        body = sample()
        for key in ("brief", "diagnostic", "state.runs.0", "state.tracking.0"):
            at(body,key)["attempt"] = 2
        out = self.run_case(body)
        self.assertEqual(out["repair"], "LIMIT_REACHED")
        self.assertIsNone(out["handoff"])

    def test_budget_review_and_unknown_exit(self):
        body = sample()
        body["ceiling"] = 5000
        out = self.run_case(body)
        self.assertEqual((out["repair"], out["handoff"]), ("REVIEW_ATTEMPT_2", HANDOFF))
        body["state"]["budgets"][0]["hard_end"] = 4000
        out = self.run_case(body)
        self.assertEqual((out["repair"],out["handoff"]), ("HOLD",None))
        body = sample()
        d = body["diagnostic"]
        d["text"]=d["text"].replace("comparator 1","comparator 137").replace("STATUS_1","STATUS_137")
        out = self.run_case(body)
        self.assertEqual((out["report"]["cause"],out["handoff"]),("UNRESOLVED_EXIT",None))

    def test_historical_mismatch_and_negative_control(self):
        history = Path(__file__).parent/"fixtures/failed-run-history.json"
        body = json.loads(history.read_bytes())
        out = self.run_case(body, run="80039")
        self.assertEqual((out["status"],out["repair"],out["handoff"]),("HISTORICAL","HOLD",None))
        self.assertEqual((out["report"]["cause"],out["report"]["role"]),("MODEL_MISMATCH","R_MAP"))
        self.assertEqual(out["report"]["controller_source"],{"file":"diff.py","line":163})
        body = sample()
        for key in ("brief", "diagnostic", "state.runs.0"):
            at(body,key)["variant"]="SORRY"
        for key in ("brief","state.runs.0"):
            at(body,key)["code"]="UNAPPROVED_PROOF"
        body["brief"]["jobs"]["failedStep"]="Check candidate grammar"
        body["listing"]["jobs"][1]["steps"][1]["name"]="Check candidate grammar"
        body["diagnostic"].pop("text")
        body["diagnostic"]["error"]=dict(stage="grammar", reason="FORBIDDEN_PROOF")
        self.assert_blocked(self.run_case(body))
        body["listing"]["jobs"][1]["steps"].pop(0)
        out = self.run_case(body)
        self.assertEqual((out["report"]["cause"],out["repair"],out["handoff"]),
                         ("EXPECTED_CONTROL","NO_REPAIR",None))

    def test_missing_evidence_and_identity_loss(self):
        body=sample()
        body["diagnostic"]["text"]=body["diagnostic"]["text"].split("FMW_ERROR",1)[0]
        out=self.run_case(body)
        self.assertEqual((out["repair"],out["handoff"]),("HOLD",None))
        body.pop("brief")
        self.assert_blocked(self.run_case(body))
        body=sample()
        body["diagnostic"]["text"]=body["diagnostic"]["text"].replace("Solution.lean:9", "Solution.lean:5")
        out=self.run_case(body)
        self.assertEqual((out["handoff"]["role"],out["handoff"]["file"]),("admission","Admission.lean"))

    def test_json_rejections(self):
        for text in ['{"x":1,"x":2}', '{"x":NaN}', '{"x":1e999}', '[]', 'incomplete']:
            with self.assertRaises(api.Reject):
                api.decode(text)


if __name__=="__main__":
    unittest.main()
