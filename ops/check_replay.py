"""Synthetic closed-loop controls. No live model, salt or catalog is used."""
import json
import os
import unittest
from unittest.mock import patch

if __package__:
    from . import probes
else:
    import probes


def world_fixture():
    return """import Init
namespace Queue

def step (cap : Nat) (alternative : Bool) (q x : Nat) : Nat :=
  if alternative then q else min cap (q + x)

def trace (cap seed : Nat) (xs : List Nat) (alternative : Bool) : List Nat :=
  match xs with
  | [] => [seed]
  | x :: rest => seed :: trace cap (step cap alternative seed x) rest alternative

def legal (cap seed : Nat) (xs : List Nat) : Prop :=
  0 < cap ∧ seed ≤ cap ∧ xs ≠ []

def good (cap seed : Nat) (xs ys : List Nat) : Prop :=
  ys.foldl max 0 = min cap (seed + xs.sum)

def goodWithin (margin cap seed : Nat) (xs ys : List Nat) : Prop :=
  min cap (seed + xs.sum) ≤ ys.foldl max 0 + margin

end Queue
""", dict(reference='queue-v1', namespace='Queue',
          cases=[[4, 0, [1, 1]], [4, 0, [1, 3]], [4, 0, [1, 4]], [5, 1, [0, 2, 3]]])


def candidate_fixture():
    return """namespace Queue

def admissible : Prop := ∃ (cap seed : Nat) (xs : List Nat), legal cap seed xs

def P : Prop :=
  ∀ (cap seed : Nat) (xs : List Nat), legal cap seed xs →
    good cap seed xs (trace cap seed xs false)

def failure : Prop := ¬ P

end Queue
""", dict(target='Queue.P', goal='PROVE')


def refusal_fixture():
    model, world = world_fixture()
    model = model.replace('if alternative then q else min cap (q + x)',
                          'if alternative then min cap (q + x) else q')
    world.update(reference='queue-refusal-v1',
                 cases=[[4, k, [0, 0]] for k in (0, 1, 2, 4)] + [[4, 0, [3, 2]]])
    candidate, config = candidate_fixture()
    return model + candidate, world, dict(config, goal='REFUTE')


class IsolatedFixture(unittest.TestCase):
    def setUp(self):
        isolated = patch.dict(os.environ, {'PATH': os.environ['PATH'], 'WB_TEST_LEAN_DIAGNOSTICS': '1'}, clear=True)
        isolated.start()
        self.addCleanup(isolated.stop)
        self.model, self.world = world_fixture()
        self.candidate, self.config = candidate_fixture()


class Replay(IsolatedFixture):
    def test_refute_mixed(self):
        _, world, config = refusal_fixture()
        result, _ = probes.replay(world, config)
        self.assertEqual(result['status'], 'pass')
        self.assertEqual(len(result['feasible']), 5)
        self.assertEqual(result['counterexamples'], [dict(policy=0, case=world['cases'][-1])])
        self.assertEqual(result['coverage'], [probes.h(world['cases'][-1])])
        self.assertEqual(probes.replay(world, self.config)[0]['status'], 'refuted')
        self.assertEqual(probes.replay(self.world, config)[0]['status'], 'no-refutation')

    def test_forall_policy_counterexamples(self):
        rows = [(0, 'a', True, True), (0, 'b', True, False),
                (1, 'a', True, False), (1, 'b', True, True)]
        test = lambda r: probes.finite_probe(r, 'REFUTE', strategies=2)
        result = test(rows)
        self.assertEqual(result['status'], 'pass')
        self.assertTrue(result['strategy_exhaustive'])
        self.assertEqual([x['case'] for x in result['counterexamples']], ['b', 'a'])
        self.assertEqual(test(rows[:2])['status'], 'incomplete-strategies')
        rows[2] = (1, 'a', False, False)  # an illegal loss cannot refute this policy
        self.assertEqual(test(rows)['status'], 'no-refutation')
        self.assertEqual(probes.finite_probe(rows, strategies=2)['status'], 'pass')
        self.assertEqual(probes.finite_probe([(0, 'a', False, True)])['status'], 'empty-grid')

    def test_legal_replay_and_ablation(self):
        result, checks = probes.replay(self.world, self.config)
        self.assertEqual(result['status'], 'pass')
        self.assertEqual(result['coverage'], result['feasible'])
        self.assertEqual(len(set(result['witnesses'])), 2)
        self.assertLessEqual(set(result['witnesses']), set(result['feasible']))
        self.assertEqual(result['intervention'][-1],
                         dict(case=[5, 1, [0, 2, 3]], original=[1, 1, 3, 5],
                              alternative=[1, 1, 1, 1], first=2, holds=[True, False]))
        self.assertIn(result['ablation']['derived'], checks)
        self.assertEqual(result['ablation']['trace'], [3, 2, 2])
        world = dict(self.world, cases=[[4, 0, [1, 1]], [4, 0, [2, 0]]])
        self.assertEqual(probes.replay(world, self.config)[0]['status'], 'degenerate')
        with self.assertRaisesRegex(ValueError, 'PROBE_LEGAL'):
            probes.replay(dict(world, cases=world['cases'] + [[4, 5, [1, 1]]]), self.config)
        with self.assertRaisesRegex(ValueError, 'PROBE_REFERENCE'):
            probes.replay(dict(self.world, reference='candidate.py'), self.config)
        with self.assertRaisesRegex(ValueError, 'PROBE_CONFIG'):
            probes.replay(self.world, dict(self.config, target='Queue.P\n#eval 1'))

    def test_fragile_margin_and_endogenous_phase_boundary(self):
        world = dict(self.world, cases=[[64, 0, [20, 21]], [64, 0, [32, 32]], [64, 1, [30, 34]]])
        result, _ = probes.replay(world, dict(self.config, margin=40))
        self.assertEqual(result['status'], 'fragile-constant')
        self.assertEqual(result['perturbations']['author'],
                         [dict(delta=d, stable=d < 0) for d in [-2, -1, 1, 2]])
        stable, _ = probes.replay(world, dict(self.config, margin=10))
        self.assertEqual(stable['status'], 'pass')
        self.assertEqual(stable['perturbations']['capacity_peaks'], [3, 4, 4])
        with self.assertRaisesRegex(ValueError, 'PROBE_CONFIG'):
            probes.replay(world, dict(self.config, margin=40, protocol=True))

    def test_salt_isolation(self):
        first, _ = probes.replay(self.world, self.config)
        self.assertEqual(first['holdout']['mode'], 'local-test')
        with self.assertRaisesRegex(ValueError, 'HOLDOUT_SECRET'):
            probes.replay(self.world, self.config, protected=True)
        os.environ['CI'] = 'true'
        with self.assertRaisesRegex(ValueError, 'HOLDOUT_SECRET'):
            probes.replay(self.world, self.config)
        secret = probes.h('fixture salt one')
        os.environ.update(WB_HOLDOUT_SALT=secret, GITHUB_TOKEN=secret)
        with self.assertRaisesRegex(ValueError, 'HOLDOUT_SECRET'):
            probes.replay(self.world, self.config, protected=True)
        del os.environ['GITHUB_TOKEN']
        samples, commitment = probes._holdout(self.world, True)
        actual, _ = probes.replay(self.world, self.config, protected=True)
        self.assertEqual(actual['holdout'], commitment)
        self.assertEqual(commitment['mode'], 'protected')
        _, another_round = probes._holdout(self.world, True, scope=probes.h('next round'))
        self.assertNotEqual(commitment, another_round)
        self.assertNotEqual(first['holdout']['commitment'], commitment['commitment'])
        self.assertNotIn(secret, json.dumps(actual))
        for sample in samples:
            self.assertNotIn(json.dumps(sample), json.dumps(actual))
            self.assertNotIn(sample, self.world['cases'])
        os.environ['WB_HOLDOUT_SALT'] = probes.h('fixture salt two')
        second, other = probes._holdout(self.world, True)
        self.assertNotEqual(samples, second)
        self.assertNotEqual(commitment, other)


class KernelReplay(IsolatedFixture):
    def test_kernel_replays_mixed_refutation_and_perturbations(self):
        # Independent namespaces allow one isolated build for all positive
        # equalities, including the trajectories that explain the rejection.
        model, public, config = refusal_fixture()
        _, checks = probes.replay(public, config)
        trial = dict(self.world, namespace='Margin',
                     cases=[[64, 0, [20, 21]], [64, 0, [32, 32]], [64, 1, [30, 34]]])
        scope = (self.model + self.candidate).removeprefix('import Init\n')
        model += scope.replace('Queue', 'Margin').replace('good cap', 'goodWithin 40 cap')
        result, changed = probes.replay(trial, dict(self.config, target='Margin.P', margin=40))
        self.assertEqual(result['status'], 'fragile-constant')
        report = probes.native(model, config['target'], goal='REFUTE', replay_checks=checks + changed)
        self.assertFalse(report['search']['positive'])

    def test_unseen_trajectory_mismatch_is_rejected_by_kernel(self):
        # This implementation agrees on all public points and the fixed
        # boundary tests. On the selected hidden point even the final state
        # and peak agree. Only replaying the intermediate states exposes it.
        samples, _ = probes._holdout(self.world, False)
        cap, seed, xs = next((c, s, x) for c, s, x in samples
                             if c > 5 and x[0] > 0 and x[0] not in x[1:] and s + sum(x[1:]) >= c)
        original = probes.reference(self.world, [cap, seed, xs])
        altered = probes.reference(self.world, [cap, seed, [0, *xs[1:]]])
        self.assertNotEqual(original[1], altered[1])
        self.assertEqual(original[-1], altered[-1])
        self.assertEqual(max(original), max(altered))
        model = self.model.replace('if alternative then',
                                   f'if cap = {cap} ∧ q = {seed} ∧ x = {xs[0]} then q else if alternative then')
        _, checks = probes.replay(self.world, self.config)
        with self.assertRaisesRegex(ValueError, 'PROBE_BUILD .*Solution'):
            probes.native(model + self.candidate, self.config['target'], replay_checks=checks)


if __name__ == '__main__':
    unittest.main()
