"""Metadata-only tests of published admission, lease and root constraints."""
from pathlib import Path
import sqlite3
import unittest
import time

class Reservations(unittest.TestCase):
    def setUp(self):
        db=self.db=sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        source=Path(__file__).resolve().parents[1]/'registry'
        db.executescript((source/'schema.sql').read_text())
        db.executescript((source/'migrations/unbounded_phase_2.sql').read_text())
        self.sha='a'*40
        db.execute("INSERT INTO baselines(sha, tree_oid, manifest, policy) VALUES (?,'tree','manifest','{}')",(self.sha,))
        db.execute('INSERT INTO control(id,current_sha) VALUES(1,?)',(self.sha,))
        for i in range(100):
            r=str(i)
            db.execute('INSERT INTO budgets(root,token_limit,cpu_limit) VALUES (?,120000,21600)',(r,))
            db.execute("INSERT INTO claims(id,root,baseline,title,question,anchor,scope,spec_digest,semantic,priority) VALUES(?,?,?,'sample','q','fixed','scope','pin',?,1)",(r,r,self.sha,r))
    def reserve(self,i,seq=1,amount=4000,when=None,base=None):
        r=str(i)
        k=r+'-'+str(seq)
        self.db.execute("""INSERT INTO subjects(id,claim,root,semantic,phase,variant,branch,head,baseline,attempt,lineage,budget_id,seed_commit,seed,charge,cap,state,expires)
          VALUES(?,?,?,?,'ADMIT','NORMAL','submit/test','head',?,?,?,?, 'seed','sample',?,3600,'QUEUED',?)""",
          (k,r,r,r,base or self.sha,seq,r,k,amount,when or int(time.time())+4800))
    def test_serial_acceptance(self):
        self.reserve(0)
        with self.assertRaisesRegex(sqlite3.IntegrityError,'wave limit'):self.reserve(1)
    def test_concurrent_reservations(self):
        self.db.execute('UPDATE control SET phase=2')
        for i in range(96):self.reserve(i)
        with self.assertRaisesRegex(sqlite3.IntegrityError,'UNIQUE'):self.reserve(0,2)
        with self.assertRaisesRegex(sqlite3.IntegrityError,'budget'):self.reserve(96,amount=116001)
        with self.assertRaisesRegex(sqlite3.IntegrityError,'stale dispatch'):self.reserve(97,when=1)
        with self.assertRaisesRegex(sqlite3.IntegrityError,'stale dispatch'):self.reserve(98,base='b'*40)
        self.assertEqual(self.db.execute('SELECT count(*),sum(token),sum(cpu) FROM holds').fetchone(),(96,96*4000,96*3600))

if __name__=='__main__':unittest.main()
