"""Real Lean controls, always run with the pinned toolchain on PATH."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

if __package__:
    from . import probes
else:
    import probes

SIGNAL = Path(__file__).parent / 'fixtures/probes/SignalControl.lean'

MODEL = """import Init
namespace Queue
def reserve (x : Nat) : Nat := if 2 ≤ x then x - 1 else x
def frontier : Prop := ∀ x : Nat, reserve x ≥ 2 ↔ x ≥ 3
end Queue
"""


class Surface(unittest.TestCase):
    @patch.object(probes, '_lean', side_effect=AssertionError('unsafe build'))
    def test_rejected_before_compilation(self, _):
        for code in [
            'axiom injected : False', 'initialize hidden : Nat ← pure 0',
            'run_cmd return', '#eval 1', 'elab "x" : term => return .bvar 0',
            'set_option maxHeartbeats 0', 'attribute [simp] Queue.reserve',
            'syntax "x" : command', 'def f := by exact 1', 'def f := 1\n  run_cmd return',
            'def f := 1\n  /- once /- twice -/ -/ initialize x : Nat ← pure 1',
            'def f := 0\n  #eval 0', 'def f := 1\n  set_option autoImplicit true',
            'def f := 0\n  axiom z : False', 'def f := 1\u2028#eval 1',
            'unsafe def f := 1', 'def «f» := 1', 'def f := 1 /-',
            'def f := 1\n  -- ignore\n  macro_rules', 'import Lean',
        ]:
            with self.subTest(code=code), self.assertRaises(ValueError):
                probes.native(MODEL+code+'\n', 'Queue.frontier')
        for k, v in [('statements', ['Queue.frontier\n#eval 0']),
                     ('inspect', ['Queue.reserve\n#eval 0'])]:
            with self.assertRaises(ValueError):
                probes.native(MODEL, 'Queue.frontier', **{k: v})
        with self.assertRaisesRegex(ValueError, 'PROBE_TARGET'):
            probes.native(MODEL, 'Queue.frontier\n#eval 1')

    def test_only_locked_imports(self):
        env = probes.lean_deps.environment('batteries-nat')
        src = MODEL.replace('import Init', 'import Batteries.Data.Nat.Lemmas')
        self.assertEqual(list(probes.validate_source(src, env)), ['Queue.reserve', 'Queue.frontier'])
        with self.assertRaisesRegex(ValueError, 'UNLOCKED_IMPORT'):
            probes.validate_source(src)
        self.assertEqual(probes.static_checks(MODEL + '/- outer /- #eval 0 -/ -/\n'), [])
        self.assertEqual(probes.static_checks('import Init\nnoncomputable def f := 1\n'),
                         [dict(code='CHECK_NONCOMPUTABLE', declaration='f')])

    @patch.object(probes.shutil, 'which', return_value=None)
    def test_no_compiler_no_evidence(self, _):
        with self.assertRaisesRegex(ValueError, 'NO_LEAN'):
            probes.native(MODEL, 'Queue.frontier')

    def test_compiler_does_not_inherit_credentials_or_expose_inputs(self):
        def reject(args, cwd, env, stdout, **kwargs):
            self.assertEqual(args, ('lake', 'build', 'Solution'))
            self.assertIn('name = "Frozen"\nneeds = ["WBController"]', (cwd/'lakefile.toml').read_text())
            self.assertNotIn('import WBController', (cwd/'Frozen.lean').read_text())
            self.assertEqual(env['HOME'], str(cwd))
            self.assertFalse({'WB_HOLDOUT_SALT', 'GITHUB_TOKEN', 'ACTIONS_ID_TOKEN_REQUEST_TOKEN'} & env.keys())
            stdout.write(b'error: WBController.lean:1:2: private sample must not appear')
            return subprocess.CompletedProcess(args, 1)
        with patch.object(probes.shutil, 'which', side_effect=lambda name: '/test/bin/' + name), \
             patch.dict(os.environ, {'WB_HOLDOUT_SALT': 'local-test', 'WB_TEST_LEAN_DIAGNOSTICS': '1'}), \
             patch.object(probes.subprocess, 'run', side_effect=reject), \
             self.assertRaisesRegex(ValueError, 'PROBE_BUILD') as err:
            probes.native(MODEL, 'Queue.frontier')
        self.assertNotIn('private', str(err.exception))


class Native(unittest.TestCase):
    def setUp(self):
        debug = patch.dict(os.environ, {'WB_TEST_LEAN_DIAGNOSTICS': '1'})
        debug.start()
        self.addCleanup(debug.stop)

    def test_short_budget_reclassifies_arithmetic(self):
        data = probes.native(MODEL, 'Queue.frontier', statements=['Queue.frontier'])
        self.assertEqual(data['status'], 'solved', data)
        self.assertEqual(data['heartbeats'], 40000)
        self.assertEqual(data['search'], dict(positive=True, negative=False, left=False, right=False))
        row = data['declarations']['Queue.frontier']
        self.assertIn('Queue.reserve', row['refs'])
        self.assertEqual([b['kind'] for b in row['binders']], ['forall'])

    def test_short_budget_checks_opposite(self):
        model = 'import Init\ndef impossible : Prop := (3 : Nat) = 4\n'
        data = probes.native(model, 'impossible')
        self.assertEqual(data['status'], 'refuted', data)
        self.assertTrue(data['search']['negative'])
        self.assertFalse(data['search']['positive'])

    def test_conjunction_peels_below_binders(self):
        model = MODEL + """
def hard (n : Nat) : Prop :=
  ∀ xs : List Nat, (xs.reverse ++ [n]).sum = xs.sum + n ∧
    xs.foldl (fun s x => s + x*x) n = xs.reverse.foldl (fun s x => s + x*x) n
def padded : Prop :=
  ∀ n : Nat, (Queue.reserve n ≥ 2 ↔ n ≥ 3) ∧ hard n
"""
        data = probes.native(model, 'padded')
        self.assertEqual(data['status'], 'conjunction', data)
        self.assertTrue(data['search']['left'])
        self.assertFalse(data['search']['right'])
        self.assertFalse(data['search']['positive'])

    def test_real_dependencies_binders_axioms_and_guards(self):
        model = """import Init
namespace Facts
def cut (a b : Nat) := a - b
def safeCut (a b : Nat) (_ : b ≤ a) := a - b
def divide (a b : Nat) := a / b
def safeDivide (a b : Nat) (_ : b ≠ 0) := a / b
def other (a b c : Nat) (_ : b ≠ 0) := a / c
def intCut (a b : Int) := a - b
def aliasCut (a b : Nat) := cut a b
def noUse : True = True := propext Iff.rfl
def P : Prop := ∀ a b : Nat, b ≤ a → aliasCut a b ≤ a -- noUse
end Facts
"""
        result = probes.native(model, 'Facts.P')
        decls = result['declarations']
        row = decls['Facts.P']
        self.assertIn('Facts.aliasCut', row['direct'])
        self.assertIn('Facts.cut', row['refs'])
        self.assertNotIn('Facts.noUse', row['refs'])
        self.assertIn('propext', decls['Facts.noUse']['axioms'])
        self.assertEqual(set(row['binders'][-1]['depends']), {'a', 'b'})
        for name, guarded in [('cut', False), ('safeCut', True), ('divide', False),
                              ('safeDivide', True), ('other', False)]:
            with self.subTest(name=name):
                op = 'NAT_SUBTRACTION' if 'cut' in name.lower() else 'DIVISION_GUARD'
                self.assertEqual(decls['Facts.'+name]['arithmetic'], [dict(op=op, guarded=guarded)])
        self.assertEqual(decls['Facts.intCut']['arithmetic'], [])

    def test_late_strategy_and_whole_trajectory(self):
        source = '''import Init
def P : Prop := ∀ xs : List Nat, ∃ f : List Nat → Nat, f xs = xs.sum
'''
        data = probes.native(source, 'P')
        self.assertEqual(data['status'], 'unobservable', data)
        self.assertIn('FUTURE_STRATEGY', data['risks'])
        self.assertIn('NO_PRIOR_OBSERVATION', data['risks'])

    def test_forecast_oracle_is_rejected_structurally(self):
        data = probes.native(SIGNAL.read_text(), 'SignalControl.P1')
        self.assertEqual(data['status'], 'unobservable', data)
        self.assertTrue({'NO_PRIOR_OBSERVATION', 'EXOGENOUS_ORACLE', 'COMPRESSED_BASELINE'}
                        <= set(data['risks']), data)
        row = data['declarations']['SignalControl.P1']
        kinds = [b['kind'] for b in row['binders']]
        self.assertEqual(kinds[kinds.index('exists'):][:3], ['exists', 'forall', 'premise'])
        self.assertIn('SignalControl.d', row['refs'])

    def test_forecast_numeric_fixture_in_trusted_harness(self):
        # The candidate contains definitions only; evaluation belongs to this test.
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/'Numeric.lean'
            path.write_text(SIGNAL.read_text()+'''
open SignalControl
example : V 1 some (sample 6) = 4 := by decide
example : V 1 some (sample 8) = 0 := by decide
example : V 1 some (sample 9) = -2 := by decide
#eval V 1 some (sample 8)
''')
            result = subprocess.run([shutil.which('lean'), path], cwd=folder, check=True, timeout=45,
                                    capture_output=True, env=dict(HOME=folder, PATH='/usr/bin:/bin'))
            self.assertEqual(result.stdout.strip(), b'0')


if __name__ == '__main__':
    unittest.main()
