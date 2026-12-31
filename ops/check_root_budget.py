"""Synthetic scheduling metadata only. No workflow, dispatch or reference execution."""
from copy import deepcopy
import fcntl
import json
from pathlib import Path
import random
import tempfile
import unittest

if __package__:
    from .root_budget import allocate, prepare, bodies, measure, FILES
else:
    from root_budget import allocate, prepare, bodies, measure, FILES

BASE = "a"*40
OLDER = "b"*40
KEY = "c"*64


def registry(n=1, shared=False):
    s = dict(phase=2, baseline=BASE, asof=11000, nodes=[], queue=[], links=[], catalog=[], proofs=[],
             runs=[], tracking=[], budgets=[], counts={"runs":0, "busy":0})
    prices = {}
    for i in range(n):
        c = f"C{i:02d}"
        root = "ROOT-00" if shared else f"ROOT-{i:02d}"
        if not shared or i==0:
            s["budgets"].append(dict(root=root,token_limit=120000,cpu_limit=21600,tokens_spent=0,
                cpu_spent=0,token_hold=0,cpu_hold=0,no_gain=0,blocked=0,hard_end=None))
        s["catalog"].append(dict(id=c, root=root,live=True,goal="PROVE",spec_digest=c+"-pin"))
        s["nodes"].append(dict(id=c,root=root,stage="READY",admitted=None,admission_current=0,
            result_id=None,spec_digest=c+"-pin"))
        s["queue"].append(dict(claim=c,state="QUEUED",phase="ADMIT",rank=100-i))
        prices[c] = {"ADMIT":[5000,6000],"PROVE":[8000,9000]}
    return s,prices


def subject(s, i, phase, *, status="CERTIFIED", attempt=1, cost=None, old=False):
    a,q,n = (s[k][i] for k in ("catalog","queue","nodes"))
    b = next(b for b in s["budgets"] if b["root"]==a["root"])
    c = a["id"]
    s["asof"]+=10
    b["hard_end"] = b["hard_end"] or s["asof"]+32400
    price = cost or (5000 if phase=="ADMIT" else 8000) + (attempt-1)*1000
    live = status in ("QUEUED","RUNNING","PENDING")
    t = dict(claim=c,phase=phase,variant="NORMAL",baseline=OLDER if old else s["baseline"],
             attempt=attempt,state=status,created=s["asof"]-10,finished=None if live else s["asof"])
    if not old:
        s["tracking"].append(dict(t,charge=price,cap=3600,expires=s["asof"]+4790))
    s["runs"].append(t)
    s["counts"]["runs"] += 1
    if live:
        b["token_hold"]+=price
        b["cpu_hold"]+=3600
        s["counts"]["busy"]+=1
        q.update(state="LEASED",phase=phase)
    else:
        b["tokens_spent"]+=price
        b["cpu_spent"]+=100
        if status in ("FAILED","EXPIRED"):
            q.update(state="REPAIR" if attempt==1 else "OPEN",phase=phase)
            if attempt==2:
                n.update(stage="OPEN")
                b["no_gain"]+=1
        else:
            rid = f"R-{c}-{phase}-{t['baseline']}"
            polarity = {"ADMIT":"ADMITTED","PROVE":"PROVED","REFUTE":"REFUTED"}[phase]
            s["proofs"].append(dict(id=rid,claim=c,phase=phase,polarity=polarity,baseline=t["baseline"],
                  active=1,state="CERTIFIED",variant="NORMAL"))
            if phase=="ADMIT":
                n.update(stage=polarity,admission_current=int(not old),admitted=rid)
                q.update(state="QUEUED",phase=a["goal"])
            else:
                n.update(stage=polarity,result_id=rid)
                q.update(state="DONE",phase=phase)


def conditional(s, parent, child, required="PROVED"):
    p,c = (s["catalog"][i]["id"] for i in (parent,child))
    s["catalog"][child].update(parent=p, relation="CONDITIONAL", requires=required)
    s["links"].append(dict(parent=p,child=c,relation="CONDITIONAL",back="ROUTE_ONLY"))
    s["queue"][child]["state"]="DEPENDENCY"


class Transport:
    def __init__(self,s,*,weights=None,wave=4,window=None,skip=()):
        self.s,self.window,self.calls = s,window,0
        weights = weights or {}
        available = {a["id"]:a for a in s["catalog"] if a["live"]}
        rows = []
        for q in s["queue"]:
            c=q["claim"]
            if c not in available or c in skip or q["state"]!="QUEUED" or q["phase"]=="REPLAY":
                continue
            root, rank = available[c]["root"], q["rank"]
            bps = weights.get(root,10000)
            rows.append(dict(claim=c,root=root,rank=rank,phase=q["phase"],weight_bps=bps,score=bps*rank))
        rows.sort(key=lambda r:(-r["score"],r["claim"]))
        self.r = dict(baseline=s["baseline"],wave=wave,key=KEY,ranked=rows)
        self.status = 200

    def control(self,op,payload):
        if (op,payload)!=("rank",{}):
            raise AssertionError("unexpected transport operation")
        self.calls += 1
        return self.status,deepcopy(self.r)


def batch(s,q,transport=None,**kwargs):
    actor = transport or Transport(s)
    return allocate(s,q,baseline=s["baseline"],control=actor.control,**kwargs)


def chosen(b):
    return [r["claim"] for r in b["selection"]]


def descriptor(c="C00",phase="ADMIT",cost=5000,attempt=1):
    return dict(claim=c,phase=phase,attempt=attempt,branch="submit/"+c.lower(),head="d"*40,baseline=BASE,
                token_ceiling=cost,submission_bytes=cost-1000,allowance=1000)


class Priority(unittest.TestCase):
    def test_rank_only_on_fresh_interval_never_a_cached_or_local_order(self):
        s,q=registry(3)
        s["budgets"][2]["hard_end"]=s["asof"]+19200  # urgent but lower score
        actor=Transport(s,weights={"ROOT-01":13000})
        b=batch(s,q,actor,window=1)
        self.assertEqual(chosen(b),["C01"])
        self.assertEqual(actor.calls,1)
        self.assertEqual(b["wave"],4)
        self.assertEqual(bodies(b,[descriptor("C01")],now=b["now"])[0]["direction_key"],KEY)
        self.assertEqual(allocate(s,q,baseline=BASE)["selection"],[])
        self.assertEqual(chosen(batch(s,q,Transport(s,skip=["C00"]))),["C01","C02"])
        self.assertEqual(chosen(batch(s,q,actor,window=1)),["C01"])
        self.assertEqual(actor.calls,2)

    def test_bad_baseline_rank_signature_shape_order_and_factors(self):
        s,q=registry(2)
        for field,val in (("key","x"),("baseline",OLDER),("wave",0),("wave",True)):
            a=Transport(s)
            a.r[field]=val
            with self.assertRaises(ValueError):batch(s,q,a)
        for field,val in (("rank",101),("phase","REFUTE"),("root","ROOT-01"),("score",10),("weight_bps",0)):
            a=Transport(s)
            a.r["ranked"][0][field]=val
            with self.assertRaises(ValueError):batch(s,q,a)
        a=Transport(s)
        a.r["ranked"].reverse()
        with self.assertRaises(ValueError):batch(s,q,a)
        a=Transport(s)
        a.r["ranked"].append(a.r["ranked"][0])
        with self.assertRaises(ValueError):batch(s,q,a)
        a=Transport(s)
        a.status=409
        with self.assertRaises(RuntimeError):batch(s,q,a)

    def test_unaffordable_first_cannot_hide_later_eligible_claim(self):
        s,q=registry(3,True)
        q["C00"]["ADMIT"]=[40000,40000]
        s["budgets"][0].update(token_limit=28000,cpu_limit=14400)
        b=batch(s,q)
        self.assertEqual(chosen(b),["C01"])
        self.assertEqual(b["deferred"],{"C00":"PATH_TOKENS","C02":"PATH_TOKENS"})
        self.assertEqual(b["roots"]["ROOT-00"]["tokens"],0)

    def test_repairs_stay_out_of_fresh_rank(self):
        s,q=registry(3)
        subject(s,1,"ADMIT",status="EXPIRED")
        a=Transport(s)
        p=batch(s,q,a,repair=True)
        self.assertEqual(a.calls,0)
        self.assertEqual(chosen(p),["C01"])
        self.assertEqual(p["paths"]["C01"]["cost"],(23000,10800,3))
        r=bodies(p,[descriptor("C01",cost=6000,attempt=2)],now=p["now"])[0]
        self.assertNotIn("direction_key",r)
        self.assertEqual(chosen(batch(s,q,a)),["C00","C02"])
        self.assertEqual(a.calls,1)
        subject(s,1,"ADMIT",attempt=2,status="FAILED")
        self.assertEqual(chosen(batch(s,q,repair=True)),[])

    def test_held_interval_joins_first_attempts_but_never_keys_repairs(self):
        s,q=registry(3)
        subject(s,1,"ADMIT",status="RUNNING")
        subject(s,2,"ADMIT",status="FAILED")
        a=Transport(s)
        b=batch(s,q,a)
        self.assertEqual(a.calls,1)
        self.assertEqual(chosen(b),["C00"])
        self.assertTrue(b["joining"])
        self.assertEqual(b["obligations"]["C01"],(23000,10800,3))
        self.assertEqual(b["roots"]["ROOT-01"]["tokens"],92000)
        self.assertEqual(chosen(batch(s,q,a,repair=True)),["C02"])
        self.assertEqual(a.calls,1)

    def test_no_implicit_replay_or_reopening(self):
        for final in ("OPEN","CONFLICT","LINKED","REFUTED","PROVED"):
            s,q=registry()
            s["nodes"][0].update(stage=final)
            self.assertFalse(chosen(batch(s,q)))
        s,q=registry()
        s["queue"][0].update(phase="REPLAY")
        self.assertFalse(chosen(batch(s,q)))


class Reconciliation(unittest.TestCase):
    def test_old_solve_repair_is_neither_retried_nor_reserved(self):
        s,q=registry(2,True)
        subject(s,0,"ADMIT",old=True)
        subject(s,0,"PROVE",old=True,status="FAILED")
        b=batch(s,q)
        self.assertEqual(b["deferred"]["C00"],"STALE_REPAIR")
        self.assertEqual(chosen(b),["C01"])
        self.assertFalse(b["obligations"])
        self.assertEqual(b["roots"]["ROOT-00"]["tokens"],120000-13000-28000)
        self.assertFalse(chosen(batch(s,q,repair=True)))
        self.assertEqual(chosen(batch(s,{"C01":q["C01"]})),["C01"])

    def test_old_admission_repair_must_have_a_current_failed_attempt(self):
        s,q=registry()
        subject(s,0,"ADMIT",old=True,status="FAILED")
        self.assertEqual(batch(s,q,repair=True)["deferred"]["C00"],"STALE_REPAIR")
        self.assertFalse(batch(s,q)["obligations"])
        s,q=registry()
        subject(s,0,"ADMIT",old=True)
        s["queue"][0]["phase"]="ADMIT"  # explicit reset at install
        self.assertEqual(chosen(batch(s,q)),["C00"])
        subject(s,0,"ADMIT",status="FAILED")
        self.assertEqual(chosen(batch(s,q,repair=True)),["C00"])
        self.assertFalse(chosen(batch(s,q)))

    def test_old_queued_solve_requires_worker_reset_and_exact_active_proof(self):
        s,q=registry()
        subject(s,0,"ADMIT",old=True)
        self.assertEqual(batch(s,q)["deferred"]["C00"],"STALE_SOLVE")
        s["queue"][0]["phase"]="ADMIT"
        self.assertEqual(chosen(batch(s,q)),["C00"])
        for field,val in (("active",0),("claim","C01"),("polarity","REFUTED"),("baseline",BASE)):
            bad=deepcopy(s)
            bad["proofs"][0][field]=val
            self.assertEqual(batch(bad,q)["deferred"]["C00"],"INVALID_ADMISSION")

    def test_current_repair_counts_remaining_attempt_once(self):
        s,q=registry(2,True)
        subject(s,0,"ADMIT")
        subject(s,0,"PROVE",status="FAILED")
        b=batch(s,q,repair=True)
        self.assertEqual(b["obligations"]["C00"],(9000,3600,1))
        self.assertEqual(b["roots"]["ROOT-00"]["tokens"],120000-13000-9000)
        self.assertEqual(b["roots"]["ROOT-00"]["added"],[0,0,0])
        self.assertEqual(b["selection"][0]["token_ceiling"],9000)
        self.assertEqual(chosen(batch(s,{"C01":q["C01"]})),[])

    def test_current_admission_reserve_exactly_once_and_root_only(self):
        s,q=registry(3)
        s["nodes"][1]["root"]=s["catalog"][1]["root"]="ROOT-00"
        subject(s,1,"ADMIT")
        b=batch(s,q)
        self.assertEqual(b["obligations"]["C01"],(17000,7200,2))
        self.assertEqual(b["roots"]["ROOT-00"]["tokens"],120000-5000-17000)
        self.assertEqual(b["deferred"]["C00"],"PATH_CPU")
        s["budgets"][0]["cpu_limit"]+=100
        self.assertEqual(batch(s,q)["roots"]["ROOT-00"]["tokens"],120000-5000-17000-28000)
        del q["C01"]
        self.assertEqual(chosen(batch(s,q)),["C02"])

    def test_true_nonrenewal_does_not_erase_D1_floor(self):
        s,q=registry(2,True)
        q["C00"]={"ADMIT":[5000],"PROVE":[2000]}
        a=batch(s,q,ready=["C00"])
        self.assertEqual(a["paths"]["C00"]["cost"],(9000,7200,2))
        subject(s,0,"ADMIT")
        subject(s,0,"PROVE",cost=2000,status="FAILED")
        b=batch(s,q,repair=True,previous=a["checkpoint"])
        self.assertEqual(b["deferred"]["C00"],"REPAIR_DISABLED")
        self.assertEqual(b["obligations"]["C00"],(4000,3600,1))
        self.assertFalse(chosen(b))
        q["C00"]["PROVE"]=[2000,3000]
        with self.assertRaises(ValueError):batch(s,q,repair=True,previous=b["checkpoint"])

    def test_holds_unknown_attempts_and_wrong_prices_fail_closed(self):
        s,q=registry()
        b=batch(s,q)
        subject(s,0,"ADMIT",status="RUNNING")
        for name,update in (("budgets",{"token_hold":0}),("budgets",{"cpu_hold":0}),
                            ("tracking",{"charge":6000}),("tracking",{"attempt":2}),
                            ("queue",{"state":"QUEUED"})):
            bad=deepcopy(s)
            bad[name][0].update(update)
            with self.assertRaises(ValueError):batch(bad,q,previous=b["checkpoint"])
        s["tracking"][0]["charge"]=6000
        s["budgets"][0]["token_hold"]=6000
        with self.assertRaisesRegex(ValueError,"pending charge"):batch(s,q,previous=b["checkpoint"])

    def test_pending_unconfirmed_survives_clock_and_rank_then_reconciles(self):
        s,q=registry(2)
        a=batch(s,q,window=1)
        actor=Transport(s,wave=5)
        b=batch(s,q,actor,previous=a["checkpoint"],now=s["asof"]+10000,window=1)
        self.assertEqual(actor.calls,0)
        self.assertFalse(chosen(b))
        self.assertEqual(len(b["unconfirmed"]),1)
        self.assertEqual(b["roots"]["ROOT-00"]["tokens"],92000)
        self.assertEqual(b["roots"]["ROOT-00"]["hard_end"],a["now"]+32400)
        s["asof"]+=10000
        subject(s,0,"ADMIT")
        with self.assertRaisesRegex(ValueError,"stale"):batch(s,q,previous=b["checkpoint"])
        d=batch(s,q,Transport(s,wave=5),previous=b["checkpoint"])
        self.assertEqual(d["checkpoint"]["consumed_wave"],4)
        self.assertEqual(d["roots"]["ROOT-00"]["tokens"],120000-5000-17000)
        self.assertFalse(d["unconfirmed"])

    def test_cross_install_accounting_requires_old_match_or_definite_denial(self):
        s,q=registry()
        previous=batch(s,q)["checkpoint"]
        s["baseline"]=OLDER
        with self.assertRaisesRegex(ValueError,"unreconciled"):batch(s,q,previous=previous)
        self.assertEqual(chosen(batch(s,q,previous=previous,denied=["C00"])),["C00"])
        s["baseline"]=BASE
        subject(s,0,"ADMIT")
        s["tracking"]=[]
        s["baseline"]=OLDER
        s["nodes"][0]["admission_current"]=0
        s["queue"][0]["phase"]="ADMIT"
        b=batch(s,q,Transport(s,wave=5),previous=previous)
        self.assertEqual(chosen(b),["C00"])
        self.assertEqual(b["roots"]["ROOT-00"]["tokens"],120000-5000-28000)
        s["budgets"][0]["tokens_spent"]=0
        with self.assertRaisesRegex(ValueError,"lost charge"):batch(s,q,Transport(s,wave=5),previous=previous)

    def test_confirmed_denial_does_not_spend_wave(self):
        s,q=registry()
        x=batch(s,q)
        y=batch(s,q,previous=x["checkpoint"],denied=["C00"])
        self.assertEqual(chosen(y),["C00"])
        self.assertEqual(y["checkpoint"]["consumed_wave"],0)
        with self.assertRaises(ValueError):batch(s,q,previous=y["checkpoint"],denied=["C01"])


class Resources(unittest.TestCase):
    def test_absolute_boundaries_no_downgrade(self):
        s,q=registry()
        s["budgets"][0].update(token_limit=28000,cpu_limit=14400,hard_end=s["asof"]+19200)
        b=batch(s,q)
        self.assertEqual(chosen(b),["C00"])
        self.assertEqual(b["selection"][0]["latest_start"],s["asof"])
        for k,reason in (("token_limit","PATH_TOKENS"),("cpu_limit","PATH_CPU"),("hard_end","PATH_DEADLINE")):
            bad=deepcopy(s)
            bad["budgets"][0][k]-=1
            self.assertEqual(batch(bad,q)["deferred"]["C00"],reason)
        self.assertEqual(batch(s,q,margin=1)["deferred"]["C00"],"PATH_DEADLINE")
        with self.assertRaises(ValueError):bodies(b,[descriptor()],now=s["asof"]+1)

    def test_root_stop_and_no_clock_reset(self):
        s,q=registry()
        for setting in (dict(blocked=1),dict(no_gain=2)):
            bad=deepcopy(s)
            bad["budgets"][0].update(setting)
            self.assertEqual(batch(bad,q)["deferred"]["C00"],"ROOT_STOP")
        subject(s,0,"ADMIT")
        a=batch(s,q,ready=[])
        for setting in (dict(hard_end=None),dict(hard_end=s["asof"]+40000),dict(tokens_spent=0),dict(cpu_spent=0),
                        dict(token_limit=130000),dict(cpu_limit=23000)):
            bad=deepcopy(s)
            bad["budgets"][0].update(setting)
            with self.assertRaises(ValueError):batch(bad,q,previous=a["checkpoint"])

    def test_24_additions_are_nodes_not_repeated_attempts(self):
        s,q=registry(25,True)
        s["counts"]["runs"]=80
        b=batch(s,q,ready=["C00"])
        self.assertEqual(chosen(b),["C00"])
        self.assertEqual(b["roots"]["ROOT-00"]["nodes_left"],0)
        s,q=registry(26,True)
        self.assertEqual(batch(s,q)["deferred"]["C00"],"NODE_LIMIT")

    def test_safe_small_solve_floor_before_concurrent_reservation(self):
        s,q=registry(2,True)
        subject(s,0,"ADMIT")
        q["C00"]={"PROVE":[2000]}
        q["C01"]={"ADMIT":[2000],"PROVE":[2000]}
        s["budgets"][0]["token_limit"]=14999
        b=batch(s,q)
        self.assertEqual(chosen(b),["C00"])
        self.assertEqual(b["roots"]["ROOT-00"]["tokens"],5999)
        s["budgets"][0]["token_limit"]=15000
        self.assertEqual(chosen(batch(s,q)),["C00","C01"])
        b=batch(s,q,ready=["C00"])
        follow=batch(s,q,previous=b["checkpoint"])
        self.assertEqual(follow["obligations"]["C00"],(2000,0,0))
        self.assertEqual(chosen(follow),["C01"])
        self.assertEqual(follow["roots"]["ROOT-00"]["added"][0],6000)
        self.assertEqual(follow["roots"]["ROOT-00"]["tokens"],0)

    def test_six_slots_fit_parent_and_explicit_child_but_never_unlock_it(self):
        s,q=registry(2,True)
        conditional(s,0,1)
        q["C01"]={"ADMIT":[7000],"PROVE":[13000]}
        chain={"C00":"C01"}
        a=batch(s,q,continuations=chain)
        self.assertEqual(chosen(a),["C00"])
        self.assertEqual(a["roots"]["ROOT-00"]["added"],[48000,21600,6])
        self.assertEqual(a["roots"]["ROOT-00"]["cpu"],0)
        self.assertEqual(a["selection"][0]["latest_start"],s["asof"]+3600)
        subject(s,0,"ADMIT")
        b=batch(s,q,Transport(s,wave=5),previous=a["checkpoint"])
        self.assertEqual(chosen(b),["C00"])
        self.assertEqual(b["obligations"]["C00"],(37000,14400,4))
        self.assertEqual(b["selection"][0]["phase"],"PROVE")
        subject(s,0,"PROVE")
        s["queue"][1]["state"]="QUEUED"
        c=batch(s,q,Transport(s,wave=6),previous=b["checkpoint"])
        self.assertEqual(chosen(c),["C01"])
        self.assertEqual(c["roots"]["ROOT-00"]["added"],[20000,7200,2])
        self.assertEqual(c["roots"]["ROOT-00"]["tokens"],87000)
        self.assertEqual(c["roots"]["ROOT-00"]["cpu"],14200)

    def test_extra_dependent_repairs_or_wrong_required_outcome_cannot_sneak_in(self):
        s,q=registry(2,True)
        conditional(s,0,1)
        chain={"C00":"C01"}
        b=batch(s,q,continuations=chain)
        self.assertFalse(chosen(b))
        self.assertEqual(b["deferred"]["C00"],"PATH_DEADLINE")
        s["catalog"][1]["requires"]="REFUTED"
        with self.assertRaisesRegex(ValueError,"continuation"):batch(s,q,continuations=chain)
        s["catalog"][1]["requires"]="PROVED"
        s["queue"][1]["state"]="QUEUED"
        self.assertEqual(batch(s,q)["deferred"]["C01"],"PARENT_REQUIRED")

    def test_deeper_active_ancestry_cannot_be_forged_or_revoked(self):
        s,q=registry(3,True)
        conditional(s,0,1)
        conditional(s,1,2)
        for i in (0,1):
            subject(s,i,"ADMIT",old=True)
            subject(s,i,"PROVE",old=True)
        s["queue"][2]["state"]="QUEUED"
        self.assertEqual(chosen(batch(s,q)),["C02"])
        for k,value in (("active",0),("polarity","REFUTED"),("claim","C02"),("state","CONFLICT")):
            bad=deepcopy(s)
            bad["proofs"][1][k]=value
            self.assertEqual(batch(bad,q)["deferred"]["C02"],"PARENT_REQUIRED")
        s["links"][0]["back"]="NECESSARY"
        self.assertEqual(batch(s,q)["deferred"]["C02"],"PARENT_REQUIRED")

    def test_formal_lead_is_provenance_only(self):
        s,q=registry(2,True)
        s["catalog"][0]["live"]=False
        s["nodes"][0].update(stage="LINKED",formal_id="C01")
        s["queue"][0]["state"]="DONE"
        s["catalog"][1].update(formalizes="C00",lead_digest="C00-pin")
        s["links"].append(dict(parent="C00",child="C01",relation="FORMALIZES",back="ROUTE_ONLY"))
        self.assertEqual(chosen(batch(s,q)),["C01"])
        for k,val in (("stage","READY"),("spec_digest","wrong"),("formal_id","other"),("result_id","R")):
            bad=deepcopy(s)
            bad["nodes"][0][k]=val
            self.assertEqual(batch(bad,q)["deferred"]["C01"],"INVALID_LEAD")

    def test_shared_random_roots_preserve_exact_order_and_debit(self):
        rng=random.Random(625)
        for _ in range(250):
            s,q=registry(6,True)
            b=s["budgets"][0]
            b.update(token_limit=rng.randint(6000,120000),cpu_limit=rng.randint(7200,21600))
            left, slots = b["token_limit"], b["cpu_limit"]
            accepted=[]
            for c,prices in q.items():
                for p in prices:
                    prices[p]=[rng.randint(2000,18000) for _ in range(rng.randint(1,2))]
                charge=sum(prices["ADMIT"])+max(4000,sum(prices["PROVE"]))
                cpu=sum(map(len,prices.values()))*3600
                if charge<=left and cpu<=slots:
                    left-=charge
                    slots-=cpu
                    accepted.append(c)
            copy=deepcopy((s,q))
            result=batch(s,q)
            self.assertEqual((s,q),copy)
            self.assertEqual(chosen(result),accepted)
            self.assertEqual(result["roots"]["ROOT-00"]["tokens"],left)
            self.assertEqual(result["roots"]["ROOT-00"]["cpu"],slots)


class LocalCheckpoint(unittest.TestCase):
    def test_all_six_files_priced_to_the_byte(self):
        with tempfile.TemporaryDirectory(dir=".") as path:
            p=Path(path)
            for f in FILES:
                (p/f).write_bytes(b"a"*550)
            self.assertEqual(measure(p,2000,phase="PROVE"),dict(submission_bytes=3300,allowance=2000,token_ceiling=5300))
            with self.assertRaises(ValueError):measure(p,37000,phase="PROVE")
            for name in ("audits.json","proposal.json","vectors.json"):
                (p/name).unlink()
            self.assertEqual(measure(p,0,phase="PROVE"),dict(submission_bytes=1650,allowance=0,token_ceiling=2000))
            with self.assertRaises(ValueError):measure(p,0,phase="ADMIT")
            (p/"Proof.lean").unlink()
            self.assertEqual(measure(p,0,phase="ADMIT")["submission_bytes"],1100)
            with self.assertRaises(ValueError):measure(p,0,phase="PROVE")

    def test_exclusive_save_no_secrets_and_reprice(self):
        s,q=registry(2)
        a=Transport(s,window=1)
        desc=[descriptor(),descriptor("C01")]
        with tempfile.TemporaryDirectory(dir=".") as directory:
            p=Path(directory)/"local"
            def call(actor,descriptors,**kw):
                return prepare(actor,p,s,q,descriptors,baseline=BASE,clock=lambda:s["asof"],window=1,**kw)
            b=call(a,desc)
            self.assertEqual(b["queue_bodies"][0]["direction_key"],KEY)
            self.assertEqual(p.stat().st_mode&0o777,0o600)
            self.assertNotIn(KEY,p.read_text())
            self.assertNotIn("submit/",p.read_text())
            self.assertEqual(call(a,desc)["queue_bodies"],[])
            self.assertEqual(a.calls,1)
            before=p.read_bytes()
            subject(s,0,"ADMIT")
            with self.assertRaises(ValueError):call(Transport(s,wave=5,window=1),desc)
            self.assertEqual(p.read_bytes(),before)
            with p.with_name("local.lock").open("a") as lock:
                fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
                with self.assertRaises(BlockingIOError):call(a,desc)
            d=[descriptor(phase="PROVE",cost=8000)]
            out=call(Transport(s,wave=5,window=1),d)
            self.assertEqual([x["phase"] for x in out["queue_bodies"]],["PROVE"])
            self.assertEqual(json.loads(p.read_text())["consumed_wave"],4)

    def test_no_bad_or_incomplete_descriptor_can_issue_or_persist(self):
        s,q=registry()
        with tempfile.TemporaryDirectory(dir=".") as directory:
            p=Path(directory)/"local"
            for field,value in (("head","malformed"),("submission_bytes",5000),("attempt",2),("baseline",OLDER)):
                d=descriptor()
                d[field]=value
                with self.assertRaises(ValueError):prepare(Transport(s),p,s,q,[d],baseline=BASE,clock=lambda:s["asof"])
                self.assertFalse(p.exists())



class ExtraGuards(unittest.TestCase):
    def test_missing_tracking_cannot_turn_a_failure_into_a_fresh_attempt(self):
        s,q=registry()
        subject(s,0,"ADMIT",status="FAILED")
        s["tracking"]=[]
        s["queue"][0]["state"]="QUEUED"
        with self.assertRaisesRegex(ValueError,"missing current attempt"):batch(s,q)

    def test_no_fake_clock_on_unstarted_root(self):
        s,q=registry()
        b=batch(s,q,ready=[])
        self.assertIsNone(b["roots"]["ROOT-00"]["hard_end"])
        self.assertEqual(b["roots"]["ROOT-00"]["clock_basis"],"not started")
        b=batch(s,q)
        self.assertEqual(b["roots"]["ROOT-00"]["hard_end"],s["asof"]+32400)
        self.assertEqual(b["roots"]["ROOT-00"]["clock_basis"],"projected first reservation")

    def test_held_to_paid_transfer_never_drops_tokens(self):
        s,q=registry()
        subject(s,0,"ADMIT",status="RUNNING")
        b=batch(s,q)
        s,q=registry()
        subject(s,0,"ADMIT",cost=4000)
        with self.assertRaisesRegex(ValueError,"regressed"):batch(s,q,previous=b["checkpoint"])

    def test_sole_denied_admission_has_no_fake_attempt_limit(self):
        s,q=registry()
        q["C00"]["ADMIT"]=[5000]
        a=batch(s,q)
        q["C00"]["ADMIT"]=[5000,5500]
        b=batch(s,q,previous=a["checkpoint"],denied=["C00"])
        self.assertEqual(chosen(b),["C00"])
        self.assertEqual(b["roots"]["ROOT-00"]["added"],[27500,14400,4])

    def test_six_edges_exceed_depth_across_live_results_and_dormant_children(self):
        s,q=registry(7,True)
        for i in range(6):
            conditional(s,i,i+1)
        for i in range(5):
            subject(s,i,"ADMIT",old=True)
            subject(s,i,"PROVE",old=True)
        s["queue"][5]["state"]="QUEUED"
        with self.assertRaisesRegex(ValueError,"continuation"):
            batch(s,q,continuations={"C05":"C06"})
        subject(s,5,"ADMIT",old=True)
        subject(s,5,"PROVE",old=True)
        s["queue"][6]["state"]="QUEUED"
        self.assertEqual(batch(s,q)["deferred"]["C06"],"DEPTH_OR_CYCLE")

    def test_fifth_ordinary_child_invalidates_branch(self):
        s,q=registry(6,True)
        subject(s,0,"ADMIT",old=True)
        subject(s,0,"PROVE",old=True)
        for i in range(1,6):
            conditional(s,0,i)
            s["queue"][i]["state"]="QUEUED"
        b=batch(s,q)
        self.assertFalse(chosen(b))
        self.assertEqual(b["deferred"]["C01"],"PARENT_REQUIRED")


if __name__=="__main__":
    unittest.main()
