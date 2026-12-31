"""Offline Queue tests. All control responses and log fragments are synthetic."""
from concurrent.futures import ThreadPoolExecutor
import json
from threading import Barrier, Lock
import unittest
from unittest.mock import patch

if __package__:
    from . import action_routes, orchestrator
else:
    import action_routes, orchestrator


def tasks(n):
    return [dict(claim=f"C{i:03}",phase="ADMIT",head=f"{i+1:040x}",variant="NORMAL",
                 token_ceiling=3000,branch=f"submit/c{i:03}") for i in range(n)]


class Fixture:
    def __init__(self, batch, *, simultaneous=None, failed=False):
        self.rows = batch
        self.failed = failed
        self.gate = Barrier(simultaneous, timeout=5) if simultaneous else None
        self.lock = Lock()
        self.requests, self.events, self.diagnostics = [], [], []
        self.replies = {}
        self.ranks = 0

    def control(self, action, body):
        if action == "rank":
            self.ranks += 1
            assert body == {}
            ranked = [dict(claim="ABSENT",phase="ADMIT"), *reversed(self.rows)]
            return 200,dict(ranked=ranked,key="d"*64)
        if action == "dispatch":
            n = int(body["claim"][1:])+1
            ticket, run = "T"+f"{n:032x}", str(90000+n)
            reply = dict(ticket=ticket,run=run,phase=body["phase"],claim=body["claim"],
                         head=body["head"],variant=body["variant"],attempt=1,
                         state="CERTIFIED",code="ADMITTED",jobs="ALL_GREEN")
            if self.failed:
                reply.update(state="FAILED",code="RED_BUILD",summary="DO_NOT_FORWARD",
                             jobs=dict(BUILD="failure",failedStep="Build Lean"))
            with self.lock:
                self.requests.append(body)
                self.replies[ticket] = reply
            if self.gate:
                self.gate.wait()
            return 202,dict(ticket=ticket,run=run,phase=body["phase"])
        if action == "sync":
            assert set(body)=={"ticket"}
            return 200,dict(self.replies[body["ticket"]])
        raise AssertionError("unexpected action")

    def logs(self, run):
        with self.lock:
            self.diagnostics.append(run)
        return 'FMW_ERROR {"stage":"kernel","reason":"DEPENDENCY_LOCK","type":"ValueError"}\n'

    def queue(self, **kwargs):
        return orchestrator.Queue(self.control,self.logs,
                                  lambda claim,event:self.events.append((claim,event)), **kwargs)


class QueueChecks(unittest.TestCase):
    def test_empty_queue_performs_no_controller_io(self):
        fixture = Fixture([])
        queue = fixture.queue()
        self.assertEqual(queue.run([]), [])
        self.assertEqual(queue.run_ranked([]), [])
        self.assertEqual(fixture.ranks, 0)
        self.assertFalse(fixture.requests or fixture.events or fixture.diagnostics)

    def test_33_concurrent_without_default_executor_limit(self):
        batch = tasks(33)
        fixture = Fixture(batch,simultaneous=len(batch))
        queue = fixture.queue()
        self.assertIsNone(queue.window)
        results = queue.run(iter(batch))
        self.assertEqual([r["claim"] for r in results],[t["claim"] for t in batch])
        self.assertEqual(len(fixture.requests),len(batch))
        for reply in results:
            events = [e for c,e in fixture.events if c==reply["claim"]]
            self.assertEqual(len(events),2)
            self.assertEqual(events[0]["kind"],"ticket")
            self.assertEqual(events[0]["ticket"],reply["ticket"])
            self.assertEqual(events[1],reply)
        self.assertFalse(fixture.diagnostics)

    def test_ranked_selects_every_prepared_eligible_job(self):
        prepared = tasks(37)
        fixture = Fixture(prepared[4:],simultaneous=33)
        results = fixture.queue().run_ranked(prepared)
        self.assertEqual([r["claim"] for r in results],[t["claim"] for t in reversed(prepared[4:])])
        self.assertEqual((fixture.ranks,len(fixture.requests)),(1,33))
        self.assertTrue(all(t["direction_key"]=="d"*64 for t in fixture.requests))
        self.assertFalse(any("direction_key" in t for t in prepared))

    def test_explicit_window_and_dynamic_sizing(self):
        batch = tasks(33)
        for window in (1,7,21,1000):
            fixture = Fixture(batch)
            queue = fixture.queue(window=window)
            with patch.object(orchestrator,"ThreadPoolExecutor",wraps=ThreadPoolExecutor) as pools:
                self.assertEqual(len(queue.run(batch)),len(batch))
                pools.assert_called_once_with(max_workers=min(window,len(batch)))
            self.assertEqual(len(queue.run_ranked(batch)), min(window,len(batch)))
        for window in (True,False,0,-1,3.0,"8"):
            with self.assertRaises(ValueError):
                fixture.queue(window=window)

    def test_phase_one_serial_and_rank_locked(self):
        batch = tasks(23)
        fixture = Fixture(batch)
        for window in (None,34):
            queue = fixture.queue(phase=1,window=window)
            with patch.object(orchestrator,"ThreadPoolExecutor",wraps=ThreadPoolExecutor) as pools:
                self.assertEqual(len(queue.run(batch)),len(batch))
                pools.assert_called_once_with(max_workers=1)
            with self.assertRaises(ValueError):
                queue.run_ranked(batch)
        self.assertEqual(fixture.ranks,0)
        for phase in (True,0,3,"2"):
            with self.assertRaises(ValueError):
                fixture.queue(phase=phase)

    def test_routes_and_diagnostics_cover_all_failed_tasks(self):
        batch = tasks(39)
        fixture = Fixture(batch,failed=True)
        results = fixture.queue().run(batch)
        routes = action_routes.reduce_state({"runs":results,"proofs":[]})
        self.assertEqual((routes["runs"],len(routes["routes"])),(39,39))
        self.assertEqual(routes["counts"],{"BUILD_REVIEW":39})
        alerts = [(claim,e) for claim,e in fixture.events if e.get("kind")=="diagnostic"]
        self.assertEqual(len(alerts),39)
        self.assertEqual(sorted(fixture.diagnostics), sorted(r["run"] for r in results))
        self.assertNotIn("DO_NOT_FORWARD",json.dumps(fixture.events))
        by_claim = {r["claim"]:r["run"] for r in results}
        for claim, event in alerts:
            self.assertEqual((event["claim"],event["run"],event["cause"]),
                             (claim,by_claim[claim],"REJECTED"))
            self.assertNotIn("ticket",event)
            self.assertNotIn("head",event)

    def test_reject_cross_task_and_rebound_responses(self):
        batch = tasks(1)
        for changes in (dict(ticket="wrong"),dict(claim="C981"),dict(head="d"*40),dict(phase="PROVE"),
                        dict(variant="STALE"),dict(run="90003"),dict(run=None),dict(attempt=True),
                        dict(attempt=2),dict(code="PROVED"),dict(jobs="missing")):
            fixture = Fixture(batch)
            def changed(action,body):
                st, response = fixture.control(action,body)
                if action=="sync":
                    response.update(changes)
                return st,response
            queue = fixture.queue()
            queue.control = changed
            with self.assertRaises(ValueError):
                queue.run_ranked(batch)
            self.assertEqual([e.get("kind") for _,e in fixture.events],["ticket"])
            self.assertFalse(fixture.diagnostics)

    def test_first_sync_learns_run_and_attempt_once(self):
        task = tasks(1)[0]
        for updates in (dict(run="444"),dict(attempt=2)):
            fixture = Fixture([task],failed=True)
            responses = iter([dict(state="RUNNING",code=None),dict(state="RUNNING",code=None),updates])
            def uncertain(action,body):
                status, reply = fixture.control(action,body)
                if action=="dispatch":
                    return status,dict(ticket=reply["ticket"], issue="DISPATCH_UNCERTAIN")
                return status,{**reply,**next(responses)}
            queue = fixture.queue()
            queue.control = uncertain
            with patch.object(orchestrator.time,"sleep"),self.assertRaises(ValueError):
                queue.run([task])
            self.assertEqual(len(fixture.events),2)
            self.assertFalse(fixture.diagnostics)

    def test_empty_and_duplicate_rejected_before_work(self):
        batch=tasks(2)
        fixture=Fixture(batch)
        queue=fixture.queue()
        with patch.object(orchestrator,"ThreadPoolExecutor",side_effect=AssertionError):
            self.assertEqual(queue.run([]),[])
            self.assertEqual(queue.run_ranked([]),[])
            with self.assertRaises(ValueError):
                queue.run([batch[0],batch[0]])
            with self.assertRaises(ValueError):
                queue.run_ranked([batch[0],batch[0]])
        self.assertFalse(fixture.requests)
        self.assertEqual(fixture.ranks,0)


if __name__=="__main__":
    unittest.main()
