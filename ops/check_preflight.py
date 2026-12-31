"""Pure metadata, synthetic byte counts and a private in-memory rank callback."""
from copy import deepcopy
import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest

if __package__:
    from . import preflight as pf
    from .check_root_budget import registry, conditional, subject, Transport, BASE, KEY
else:
    import preflight as pf
    from check_root_budget import registry, conditional, subject, Transport, BASE, KEY


def encode(path,obj):
    path.write_text(json.dumps(obj,sort_keys=True))
    return path


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def details(c,*,phase="ADMIT",attempt=1):
    return dict(claim=c,phase=phase,attempt=attempt,baseline=BASE,
                branch="submit/"+c.lower(),head="a"*40)


class Preflight(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir=".")
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.release = self.tmp/"cases"
        self.release.mkdir()
        self.journal = self.tmp/"journal"
        self.index = self.tmp/"index.json"
        (self.tmp/"spec").mkdir()
        self.statefile = self.tmp/"state.json"

    def create(self, count=1, *, shared=False, core=4000, attach=3000, allowance=1000,
               expires="2027-01-15T00:00:00Z", parent=False):
        self.s,self.prices = registry(count,shared)
        self.allowance = allowance
        self.folders={}
        if parent:
            conditional(self.s,0,1)
        self.registry = []
        for a,q,n in zip(self.s["catalog"],self.s["queue"],self.s["nodes"]):
            c = a["id"]
            folder = self.release/c
            folder.mkdir()
            self.folders[c]=folder
            (folder/"Model.lean").write_bytes(b"metadata-only")
            encode(folder/"vectors.json",dict(claim=c))
            (folder/"Admission.lean").write_bytes(b"x"*(core-sum(p.stat().st_size for p in folder.iterdir())))
            if attach:
                (folder/"audits.json").write_bytes(b"y"*(attach-2))
                (folder/"proposal.json").write_bytes(b"[]")
            spec = dict(claim=c+"@1",root=n["root"],model_digest=digest(folder/"Model.lean"),
                        budget=dict(root=n["root"],cap_tokens=120000,cap_cpu_s=21600,
                                    wall_s=32400,deadline=expires))
            path=encode(self.tmp/"spec"/(c+".json"),spec)
            a["spec_digest"]=n["spec_digest"]=digest(path)
            self.registry.append(dict(a,tokens=120000,cpu=21600,priority=q["rank"]))
        self.save()

    def save(self):
        encode(self.index,dict(claims=self.registry))
        encode(self.statefile,self.s)

    def pub(self,folders=None,**options):
        return pf.publication(self.s,self.index,self.folders if folders is None else folders,
                              allowance=self.allowance,**options)

    def check(self,**options):
        return pf.report(self.s,self.pub(),**options)

    def prepare(self,actor=None,d=None,pub=None,**kwargs):
        return pf.prepare_cases(actor or Transport(self.s),self.journal,self.s,pub or self.pub(),
                                d if d is not None else [details(c) for c in self.folders],
                                baseline=BASE,clock=lambda:self.s["asof"],**kwargs)

    def cli(self,args,reply=""):
        first=[str(self.statefile),"--index",str(self.index),"--allowance",str(self.allowance)]
        src,dest=io.StringIO(reply),io.StringIO()
        pf.main(first+args,reader=src,writer=dest,clock=lambda:self.s["asof"])
        if "--controller-stdio" in args:
            return [json.loads(line) for line in dest.getvalue().splitlines()]
        return json.loads(dest.getvalue())

    def test_empty_publication_only_when_catalog_is_empty(self):
        self.create(count=0)
        report = self.cli([])
        self.assertEqual(report["cases"], [])
        self.assertEqual(report["in_flight"], 0)
        self.assertFalse(report["rank_called"])
        self.create(count=1)
        with self.assertRaisesRegex(ValueError, "empty list of cases"):
            self.cli([])

    def test_two_admission_files_are_measured_but_estimates_cannot_authorize(self):
        self.create(attach=0)
        vectors=self.folders["C00"]/"vectors.json"
        size=vectors.stat().st_size
        vectors.unlink()
        r=self.cli(["--case","C00="+str(self.folders["C00"])])
        self.assertFalse(r["rank_called"])
        self.assertEqual(r["cases"][0]["token_ceiling"],5000-size)
        self.assertTrue(r["cases"][0]["paths"]["11"]["fits"])
        r=self.cli(["--size","C00=17000"])
        self.assertEqual(r["cases"][0]["kind"],"DECLARED")
        self.assertEqual(r["cases"][0]["token_ceiling"],18000)
        r=self.cli(["--release",str(self.release),"--estimate-attachments","3000"])
        self.assertEqual(r["cases"][0]["token_ceiling"],8000-size)
        self.assertIn("MEASURE_SUBMISSION",r["cases"][0]["gates"])
        for p in (self.pub(estimate=3000),self.pub({"C00":7000})):
            with self.assertRaisesRegex(ValueError,"measure submission"):self.prepare(pub=p)
        self.assertFalse(self.journal.exists())
        self.assertEqual(self.prepare()["queue_bodies"][0]["token_ceiling"],5000-size)

    def test_body_matches_five_admission_files_minimum_and_per_case_allowance(self):
        self.create(2,core=1000,attach=500,allowance=100)
        p=self.pub(allowances={"C01":2000})
        self.assertEqual(p["cases"]["C00"]["token_ceiling"],2000)
        self.assertEqual(p["cases"]["C01"]["token_ceiling"],3500)
        a=Transport(self.s)
        b=self.prepare(a,pub=p)
        self.assertEqual(a.calls,1)
        self.assertEqual([x["token_ceiling"] for x in b["queue_bodies"]],[2000,3500])
        self.assertTrue(all(x["direction_key"]==KEY for x in b["queue_bodies"]))

    def test_phase_comes_from_queue_and_is_bound_through_dispatch(self):
        self.create()
        p = self.pub()
        folder = self.folders["C00"]
        proof = folder/"Proof.lean"
        proof.write_text("example")
        with self.assertRaisesRegex(ValueError, "CANDIDATE_PATHS"):
            self.pub()
        with self.assertRaisesRegex(ValueError, "CANDIDATE_PATHS"):
            self.prepare(pub=p)
        proof.unlink()
        with self.assertRaisesRegex(ValueError, "submission phase"):
            self.prepare(pub=p, d=[details("C00", phase="PROVE")])
        subject(self.s, 0, "ADMIT")
        with self.assertRaisesRegex(ValueError, "submission phase"):
            self.prepare(pub=p)
        with self.assertRaisesRegex(ValueError, "CANDIDATE_PATHS"):
            self.pub()
        proof.write_bytes(b"x" * 3000)
        sol = self.pub()
        self.assertEqual(sol["cases"]["C00"]["phase"], "PROVE")
        self.assertEqual(sol["quotes"]["C00"], {"PROVE": [11000, 11000]})
        b = self.prepare(pub=sol, d=[details("C00", phase="PROVE")])
        self.assertEqual(b["queue_bodies"][0]["token_ceiling"], 11000)

    def test_threshold_451_and_one_byte_over(self):
        self.create(core=18197,attach=8000,allowance=2000)
        self.s["budgets"][0].update(tokens_spent=34958,cpu_spent=306,hard_end=43000)
        r=pf.report(self.s,self.pub(attempts={"C00":"12"}))
        row=r["cases"][0]
        self.assertEqual(row["paths"]["12"]["tokens_after"],451)
        self.assertEqual(row["paths"]["12"]["max_attachments"],8150+(self.folders["C00"]/"vectors.json").stat().st_size)
        self.assertEqual(row["paths"]["12"]["max_slot"],28347)
        self.assertFalse(row["paths"]["22"]["fits"])
        (self.folders["C00"]/"audits.json").write_bytes(b"y"*8148)
        self.assertTrue(self.check()["cases"][0]["paths"]["12"]["fits"])
        (self.folders["C00"]/"audits.json").write_bytes(b"y"*8149)
        actor=Transport(self.s)
        b=self.prepare(actor,pub=self.pub(attempts={"C00":"12"}))
        self.assertFalse(b["queue_bodies"])
        self.assertEqual(actor.calls,0)

    def test_preflight_never_crosses_40000(self):
        self.create(core=23732,attach=14268,allowance=2000)
        self.assertEqual(self.check()["cases"][0]["token_ceiling"],40000)
        r=self.cli(["--size","C00=38001"])
        self.assertIn("TOKEN_ENVELOPE",r["cases"][0]["gates"])
        self.assertFalse(r["cases"][0]["paths"]["11"]["fits"])

    def test_deadline_takes_precedence_and_absent_clock_stays_absent(self):
        self.create(expires="1970-01-01T05:43:19Z")  # 20599 = 11,000 + 9,599
        p=self.pub(attempts={"C00":"11"})
        x=pf.report(self.s,p)["cases"][0]
        self.assertFalse(x["paths"]["11"]["fits"])
        self.assertIsNone(x["hard_end"])
        self.assertEqual(x["end_if_started_now"],20599)
        self.assertEqual(self.prepare(pub=p)["deferred"]["C00"],"PATH_DEADLINE")

    def test_fresh_weighted_order_covers_all_measured_submissions(self):
        self.create(48)
        a=Transport(self.s,weights={"ROOT-09":13000,"ROOT-00":7000})
        b=self.prepare(a)
        self.assertEqual(a.calls,1)
        self.assertEqual([d["claim"] for d in b["queue_bodies"]],[r["claim"] for r in a.r["ranked"]])
        self.assertEqual(len(b["queue_bodies"]),48)
        self.assertIsNone(b["unfilled"])
        self.assertNotIn(KEY,self.journal.read_text())
        self.assertFalse(self.prepare(a)["queue_bodies"])
        self.assertEqual(a.calls,1)

    def test_controller_pipe_yields_one_rank_request_then_batch_without_dispatch(self):
        self.create(51)
        a=Transport(self.s)
        desc=encode(self.tmp/"descriptors.json",[details(c) for c in self.folders])
        args=["--release",str(self.release),"--controller-stdio","--journal",str(self.journal),
              "--descriptors",str(desc),"--baseline",BASE]
        messages=self.cli(args,json.dumps({"status":200,"body":a.r})+"\n")
        self.assertEqual([m["op"] for m in messages],["rank","prepared"])
        self.assertEqual(len(messages[1]["data"]["queue_bodies"]),51)
        self.assertNotIn(KEY,self.journal.read_text())
        self.assertEqual([m["op"] for m in self.cli(args)],["prepared"])

    def test_repair_pipe_has_no_rank_key_or_rank_read(self):
        self.create()
        subject(self.s,0,"ADMIT",status="FAILED")
        self.save()
        desc=encode(self.tmp/"d.json",[details("C00",attempt=2)])
        result=self.cli(["--release",str(self.release),"--repair","--controller-stdio","--journal",
                         str(self.journal),"--descriptors",str(desc),"--baseline",BASE])
        self.assertEqual([m["op"] for m in result],["prepared"])
        self.assertNotIn("direction_key",result[0]["data"]["queue_bodies"][0])

    def test_cannot_reprice_or_substitute_files_after_measuring(self):
        self.create()
        p=self.pub()
        descriptor=details("C00")
        descriptor.update(token_ceiling=2000)
        a=Transport(self.s)
        with self.assertRaisesRegex(ValueError,"descriptor price"):self.prepare(a,d=[descriptor],pub=p)
        (self.folders["C00"]/"audits.json").write_bytes(b"m"*2998)
        with self.assertRaisesRegex(ValueError,"files changed"):self.prepare(a,pub=p)
        self.assertFalse(self.journal.exists())
        self.assertEqual(a.calls,0)

    def test_catalog_spec_and_model_binding(self):
        self.create()
        self.s["catalog"][0]["spec_digest"]="changed"
        with self.assertRaisesRegex(ValueError,"catalog drift"):self.pub()
        self.s["catalog"][0]["spec_digest"]=self.registry[0]["spec_digest"]
        (self.folders["C00"]/"Model.lean").write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError,"publication binding"):self.pub()
        (self.tmp/"spec/C00.json").write_text("{}")
        with self.assertRaisesRegex(ValueError,"spec digest"):self.pub()

    def test_uninstalled_parent_active_success_and_retry_branches_are_exclusive(self):
        self.create(2,shared=True,parent=True)
        subject(self.s,0,"ADMIT")
        subject(self.s,0,"PROVE",status="PENDING")
        self.s["catalog"].pop()
        for key in ("nodes","queue","links"):
            self.s[key].pop()
        p=self.pub({"C01":self.folders["C01"]})
        r=pf.report(self.s,p)
        item=r["cases"][0]
        self.assertIsNone(r["free_slots"])
        self.assertTrue(r["first_interval_open"])
        self.assertEqual(item["tokens_for_path"],120000-5000-8000)
        self.assertEqual(item["parent_retry_same_price_scenario"]["tokens"],120000-5000-8000-8000)
        self.assertIn("PARENT_REQUIRED",item["gates"])
        self.assertIn("NOT_INSTALLED",item["gates"])
        with self.assertRaisesRegex(ValueError,"installed"):self.prepare(d=[details("C01")],pub=p)

    def test_unpriced_sibling_holds_block_confirmed_fit(self):
        self.create(2,shared=True)
        subject(self.s,0,"ADMIT")
        p=self.pub({"C01":self.folders["C01"]})
        x=pf.report(self.s,p)["cases"][0]
        self.assertEqual(x["unknown_siblings"],["C00"])
        self.assertIsNone(x["paths"]["11"]["fits"])
        quote={"C00":{"PROVE":[8000,9000]}}
        y=pf.report(self.s,p,siblings=quote)["cases"][0]
        self.assertEqual(y["tokens_for_path"],120000-5000-17000)
        self.assertTrue(y["paths"]["11"]["fits"])
        self.assertFalse(y["paths"]["22"]["fits"])
        with self.assertRaisesRegex(ValueError,"cannot replace"):pf.report(self.s,p,siblings=p["quotes"])

    def test_held_repair_holds_its_claim_only_under_no_local_window(self):
        self.create(10)
        subject(self.s,0,"ADMIT",status="FAILED")
        subject(self.s,0,"ADMIT",attempt=2,status="RUNNING")
        b=self.prepare()
        self.assertEqual(len(b["queue_bodies"]),9)
        self.assertEqual(b["roots"]["ROOT-00"]["tokens"],120000-5000-6000-16000)
        self.assertEqual(b["deferred"]["C00"],"BUSY")

    def test_two_candidates_same_root_no_fictional_parallel_cash(self):
        self.create(2,shared=True)
        x=self.check()
        self.assertTrue(all(r["paths"]["22"]["fits"] for r in x["cases"]))
        b=self.prepare()
        self.assertEqual(len(b["queue_bodies"]),1)
        self.assertEqual(b["deferred"]["C01"],"PATH_CPU")

    def test_temporary_solve_floor_is_never_billed_as_extra_tokens(self):
        self.create(core=1000,attach=500,allowance=0)
        x=self.check()["cases"][0]["paths"]["11"]
        self.assertEqual(x["required_tokens"],6000)
        self.assertEqual(x["debit_after_all_attempts"],4000)
        self.assertEqual(x["tokens_after"],116000)

    def test_full_but_incomplete_archive_blocks_pricing(self):
        self.create()
        self.s["archive"]=dict(full=True,complete=False)
        with self.assertRaisesRegex(ValueError,"incomplete public archive"):self.pub()

    def test_bridge_refuses_a_regular_file_as_output(self):
        with (self.tmp/"log").open("w") as log:
            with self.assertRaisesRegex(ValueError,"log rank material"):pf._Pipe(None,io.StringIO(),log)

    def test_negative_allowance_bad_attempts_and_duplicate_cases_fail(self):
        self.create()
        with self.assertRaises(ValueError):self.pub(allowances={"C00":-1})
        with self.assertRaises(ValueError):self.pub(attempts={"C00":"31"})
        with self.assertRaises(ValueError):self.cli(["--size","C00=2000","--size","C00=3000"])
        with self.assertRaises(ValueError):self.cli(["--release",str(self.release),"--size","C00=3000"])
        with self.assertRaises(ValueError):self.cli(["--size","unknown=3000"])


if __name__=="__main__":
    unittest.main()
