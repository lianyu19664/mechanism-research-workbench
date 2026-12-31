"""Exercise the pre-freeze probes without changing the active catalog."""
import shutil
import subprocess
import unittest
from pathlib import Path
from unittest.mock import patch

if __package__:
    from . import probes
else:
    import probes

MODEL = """import Init
namespace Trial
def reserve (x : Nat) : Nat := if 2 ≤ x then x - 1 else x
def admissible : Prop := reserve 3 = 2
def frontier : Prop := ∀ x : Nat, reserve x ≥ 2 ↔ x ≥ 3
end Trial
"""

def card():
    return dict(target='Trial.frontier', premise='Trial.admissible', inspect=['Trial.reserve'],
                finite=dict(domains={'x': [0,1,2,3,4], 'y': [0,1,2,3,4]},
                            assumptions={'reserve': 'y == (x - 1 if x >= 2 else x)'},
                            drop='reserve', replace='y', observe='y', boundary='x-3',
                            claim='(y >= 2 and x >= 3) or (y < 2 and x < 3)'))


class Probes(unittest.TestCase):
    def test_grid(self):
        f = card()['finite']
        evidence = probes.finite_probe(f)
        self.assertEqual(evidence['status'], 'pass')
        self.assertEqual(evidence['feasible'], 5)
        self.assertEqual(evidence['boundaries']['equal']['point'], dict(x=3, y=2))
        self.assertEqual(evidence['original']['x'], evidence['sensitivity']['x'])
        self.assertNotEqual(evidence['original']['y'], evidence['sensitivity']['y'])
        self.assertEqual(probes.finite_probe(dict(f, claim='not ('+f['claim']+')'), 'REFUTE')['status'], 'pass')

    def test_weak_statement(self):
        f = card()['finite']
        self.assertEqual(probes.finite_probe(dict(f, claim='x >= 0'))['status'], 'no-sensitivity')
        self.assertEqual(probes.finite_probe(dict(f, observe='0'))['status'], 'degenerate')
        self.assertEqual(probes.finite_probe(dict(f, boundary='x-5'))['status'], 'degenerate')
        f['assumptions']['reserve'] = 'x < 0'
        self.assertEqual(probes.finite_probe(f)['status'], 'empty-grid')

    def test_unsafe_expressions(self):
        for expr in ("open('file')", 'x.__class__', '2**255', 'x//0', '0.25', 'x+unknown'):
            self.assertEqual(probes.run(MODEL, dict(card(), finite=dict(card()['finite'], claim=expr)))['status'], 'error')
        with self.assertRaisesRegex(ValueError, 'GRID_TOO_LARGE'):
            probes.finite_probe(dict(card()['finite'], domains={k: list(range(50)) for k in 'xyz'}))
        self.assertEqual(probes.run(MODEL, dict(card(), target='T\n#eval 1'))['status'], 'error')

    @patch.object(probes, '_lean', side_effect=AssertionError('early build'))
    def test_find_equality_counterexample_first(self, _):
        cfg = card()
        cfg['finite']['claim'] = '(y >= 2 and x > 3) or (y < 2 and x <= 3)'
        result = probes.run(MODEL, cfg)
        self.assertEqual(result['status'], 'refuted')
        self.assertEqual(result['finite']['counterexample'], dict(x=3, y=2))

    def test_static(self):
        text = """-- def noise (a b : Nat) := a - b
/- outer /- def hidden (a : Nat) := a / 0 -/ -/
noncomputable def v (xs : List Int) := xs.foldl (· + ·) 0
def loss (a b : Nat) := a - b
def ratio (a b : Int) := a / b
def good (a b : Nat) (h : b ≤ a) := a - b
def named (a b : Nat) (h : b ≠ 0) := a / b
def units (n : Nat) := n / 10
def signed (a b : Int) := a-b
"""
        self.assertEqual([(w['code'],w['line']) for w in probes.static_checks(text)],
                         [('CHECK_NONCOMPUTABLE',3),('NAT_SUBTRACTION',4),('DIVISION_GUARD',5)])

    @patch.object(probes.shutil, 'which', return_value=None)
    def test_no_lean(self, _):
        self.assertEqual(probes.run(MODEL, card())['status'], 'static-only')
        self.assertEqual(probes.run(MODEL, card(), require_lean=True)['status'], 'error')

    @patch.object(probes.shutil, 'which', return_value='lean')
    def test_single_build(self, _):
        def fake(cmd, **kwargs):
            self.assertEqual(cmd, ['lake','build','Solution'])
            project = kwargs['cwd']
            self.assertEqual((project/'Frozen.lean').read_text(), MODEL)
            source = (project/'Solution.lean').read_text()
            self.assertIn('pp.all true', source)
            self.assertIn('#print Trial.reserve', source)
            self.assertIn('have found : ¬ Trial.frontier', source)
            self.assertNotIn('sorry', source)
            return subprocess.CompletedProcess(cmd, 0, 'Lean 4.37.0\nPROBE_PREMISE_UNKNOWN PROBE_TARGET_HIT')
        with patch.object(probes.subprocess, 'run', side_effect=fake) as build:
            self.assertEqual(probes.run(MODEL, card())['status'], 'refuted')
            self.assertEqual(build.call_count, 1)

    @unittest.skipUnless(shutil.which('lean') and shutil.which('lake'), 'Lean unavailable')
    def test_real_lean(self):
        for src, expected in ((MODEL, 'pass'),
                              (MODEL.replace('reserve 3 = 2', 'reserve 3 = 0'), 'inconsistent'),
                              (MODEL.replace('∀ x : Nat, reserve x ≥ 2 ↔ x ≥ 3','∀ x : Nat, x > 3'), 'refuted')):
            result = probes.run(src, card(), require_lean=True)
            self.assertEqual(result['status'], expected, result)
        fixture = Path(__file__).parent/'fixtures'/'probes'/'SignalControl.lean'
        proc = subprocess.run(['lean', str(fixture)], cwd=probes.ROOT, check=True, capture_output=True, timeout=40)
        self.assertEqual(proc.stdout.strip(), b'0')


if __name__ == '__main__':
    unittest.main()
