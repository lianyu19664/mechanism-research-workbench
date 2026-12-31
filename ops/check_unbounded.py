"""Concurrency regression cases. No network calls or tasks are dispatched."""
import io
import json
import tempfile
from pathlib import Path
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

if __package__:
    from . import planner
    from .check_root_budget import registry, batch, chosen, subject, Transport, BASE, KEY, descriptor
    from .root_budget import prepare
else:
    import planner
    from check_root_budget import registry, batch, chosen, subject, Transport, BASE, KEY, descriptor
    from root_budget import prepare


class LocalWindow(unittest.TestCase):
    def test_uncapped_default_preserves_all_eligible_and_server_order(self):
        state,quotes=registry(96)
        self.assertEqual(len(planner.plan(state)["selection"]),96)
        actor=Transport(state,weights={"ROOT-14":13000,"ROOT-00":7000})
        b=batch(state,quotes,actor)
        self.assertEqual(chosen(b),[row["claim"] for row in actor.r["ranked"]])
        self.assertEqual(len(b["selection"]),96)
        self.assertEqual([t["position"] for t in b["selection"]],list(range(1,97)))
        self.assertEqual(actor.calls,1)
        self.assertIsNone(b["window"])
        self.assertIsNone(b["unfilled"])

    def test_only_explicit_positive_per_call_limits_survive(self):
        s,q=registry(72)
        a=planner.plan(s,window=37)
        self.assertEqual(len(a["selection"]),37)
        self.assertEqual(a["unfilled"],0)
        second=planner.advance(a,s)
        self.assertEqual(len(second["selection"]),35)
        self.assertIsNone(second["window"])
        self.assertEqual(len(second["unconfirmed"]),37)
        self.assertEqual(len(batch(s,q,window=49)["selection"]),49)
        self.assertEqual(batch(s,q,window=1000)["unfilled"],928)
        for bad in (0,-2,True,1.5,"large"):
            with self.assertRaises(ValueError):planner.plan(s,window=bad)
            with self.assertRaises(ValueError):batch(s,q,window=bad)

    def test_phase_one_always_serial(self):
        s,q=registry(64)
        s["phase"]=1
        for value in (None,40,1):
            plan=planner.plan(s,window=value)
            self.assertEqual(chosen(plan),["C00"])
            self.assertEqual(plan["window"],1)
        subject(s,0,"ADMIT",status="RUNNING")
        self.assertFalse(chosen(planner.plan(s)))

    def test_active_join_can_fill_seventy_remaining_roots_on_fresh_rank(self):
        s,q=registry(78)
        first=batch(s,q,window=8)
        for i in range(8):
            subject(s,i,"ADMIT",status="RUNNING")
        actor=Transport(s)
        actor.r["active"]=True
        joined=batch(s,q,actor,previous=first["checkpoint"])
        self.assertEqual(actor.calls,1)
        self.assertEqual(len(joined["selection"]),70)
        self.assertEqual(joined["checkpoint"]["consumed_wave"],4)
        self.assertEqual(joined["wave"],4)
        self.assertTrue(joined["joining"])
        self.assertTrue(all(t["claim"] not in chosen(first) for t in joined["selection"]))
        self.assertEqual(joined["roots"]["ROOT-00"]["tokens"],92000)
        self.assertNotIn(KEY,json.dumps(joined["checkpoint"]))
        actor.r["key"]="f"*64
        with self.assertRaisesRegex(ValueError,"active rank key"):
            batch(s,q,actor,previous=first["checkpoint"])
        actor.r.update(key=KEY,active=False)
        with self.assertRaisesRegex(ValueError,"activity changed"):
            batch(s,q,actor,previous=first["checkpoint"])
        actor.r.update(active=True,wave=3)
        with self.assertRaisesRegex(ValueError,"stale"):
            batch(s,q,actor,previous=first["checkpoint"])

    def test_same_wave_after_terminal_rejected_even_if_key_unchanged(self):
        s,q=registry(48)
        first=batch(s,q,ready=["C00"])
        subject(s,0,"ADMIT")
        actor=Transport(s)
        actor.r["active"]=False
        with self.assertRaisesRegex(ValueError,"stale"):
            batch(s,q,actor,previous=first["checkpoint"])
        actor.r.update(active=True)
        with self.assertRaisesRegex(ValueError,"activity changed"):
            batch(s,q,actor,previous=first["checkpoint"])
        actor.r.update(active=False,wave=5)
        self.assertEqual(len(batch(s,q,actor,previous=first["checkpoint"])["selection"]),48)

    def test_unconfirmed_never_blocks_unrelated_roots_and_counts_for_explicit_window(self):
        s,q=registry(64)
        first=batch(s,q,window=17)
        next_batch=batch(s,q,previous=first["checkpoint"])
        self.assertEqual(len(next_batch["unconfirmed"]),17)
        self.assertEqual(len(next_batch["selection"]),47)
        explicit=batch(s,q,previous=first["checkpoint"],window=50)
        self.assertEqual(len(explicit["selection"]),33)
        self.assertEqual(explicit["unfilled"],0)
        self.assertFalse(set(chosen(first)) & set(chosen(next_batch)))

    def test_late_rank_rows_remain_validated(self):
        s,q=registry(72)
        actor=Transport(s)
        actor.r["ranked"][-1]["score"]+=1
        with self.assertRaisesRegex(ValueError,"rank disagrees"):batch(s,q,actor,window=1)
        actor=Transport(s)
        actor.r["active"]=1
        with self.assertRaisesRegex(ValueError,"activity changed"):batch(s,q,actor)

    def test_repair_only_path_has_no_local_truncation_or_rank_call(self):
        s,q=registry(55)
        for i in range(55):
            subject(s,i,"ADMIT",status="FAILED")
        actor=Transport(s)
        b=batch(s,q,actor,repair=True)
        self.assertEqual(actor.calls,0)
        self.assertEqual(len(b["selection"]),55)
        self.assertIsNone(b["direction_key"])

    def test_shared_root_siblings_protected_during_large_active_join(self):
        s,q=registry(64)
        s["nodes"][1]["root"]=s["catalog"][1]["root"]="ROOT-00"
        subject(s,0,"ADMIT",status="RUNNING")
        actor=Transport(s)
        actor.r["active"]=True
        b=batch(s,q,actor)
        self.assertEqual(len(b["selection"]),62)
        self.assertEqual(b["deferred"]["C01"],"PATH_CPU")
        self.assertEqual(b["roots"]["ROOT-00"]["tokens"],92000)
        self.assertEqual(b["roots"]["ROOT-00"]["cpu"],7200)

    def test_controller_does_not_inherit_an_obsolete_transport_default(self):
        s,q=registry(60)
        legacy=Transport(s,window=8)
        with tempfile.TemporaryDirectory(dir=".") as d:
            b=prepare(legacy,Path(d)/"local",s,q,[descriptor(c) for c in q],
                      baseline=BASE,clock=lambda:s["asof"])
            self.assertEqual(len(b["queue_bodies"]),60)
            self.assertEqual(legacy.calls,1)

    def test_cli_defaults_null_in_json_and_respects_positive_limit(self):
        s,q=registry(65)
        with tempfile.TemporaryDirectory(dir=".") as d:
            f=Path(d)/"state.json"
            f.write_text(json.dumps(s))
            for extra,n in (([],65),(["--window","50"],50)):
                stream=io.StringIO()
                with patch("sys.argv",["planner.py",str(f),*extra]),redirect_stdout(stream):
                    planner.main()
                v=json.loads(stream.getvalue())
                self.assertEqual(len(v["selection"]),n)
                self.assertEqual(v["unfilled"],None if not extra else 0)


if __name__=="__main__":
    unittest.main()
