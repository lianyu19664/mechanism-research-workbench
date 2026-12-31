"""Offline discovery tests and Actions-only Lean checks for all market families."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

if __package__:
    from . import formation as f, probes
else:
    import formation as f
    import probes


class Discovery(unittest.TestCase):
    def setUp(self):
        self.home = self.enterContext(tempfile.TemporaryDirectory())
        self.control = Path(self.home)/'control'
        f.save(self.control/'index.json', dict(claims=[]))
        self.enterContext(patch.dict(os.environ, {'PATH': os.environ['PATH']}, clear=True))

    def test_selection_uses_sources_gaps_history_and_external_directions(self):
        topics = f.pool(control=self.control)
        self.assertEqual(len(topics), 2*len(probes.MARKETS))
        self.assertEqual(topics[0]['source']['published_fees'], [70, 300])
        self.assertEqual(f.pool('限价单', control=self.control)[0]['source']['reference'], 'immediate-fill')
        source = Path(self.home)/'rule.json'
        item = dict(topics[0]['source'], id='REPLICA', keywords=['独立账户'])
        f.save(source, item)
        self.assertEqual(f.pool('独立账户', source, self.control)[0]['claim'], 'REPLICA-BALANCE')
        f.save(source, dict(item, published_fees=[300, 300]))
        with self.assertRaisesRegex(ValueError, 'SOURCE_EXAMPLE_MISMATCH'):
            f.pool('', source, self.control)
        f.save(source, dict(item, examples=[[10, 1, [2, 3]]], published_fees=None))
        self.assertFalse(f.pool('', source, self.control))
        f.save(self.control/'index.json', dict(claims=[dict(id=t['claim']) for t in topics]))
        self.assertFalse(f.pool(control=self.control))

    def test_market_roles_and_replay(self):
        for topic in f.pool(control=self.control):
            with self.subTest(claim=topic['claim']):
                world, raw, lean = f.market_world(topic['source'])
                ref = world['replay']['reference']
                files = {'World.lean': lean.encode(), 'world.json': f.canon(world),
                         'sources/'+topic['source']['id']+'.raw': raw}
                first = f.freeze_world(files, 'a'*40, self.control)
                data, addition = f.market_candidate(topic, first)
                ed, model, ob, card, env = f.prepare_candidate(first, lean, data, addition, {})
                probes.validate_source(model, env)
                report, checks = probes.replay(world['replay'], card['probes'])
                self.assertEqual(report['status'], 'pass')
                self.assertEqual(report['holdout']['count'], 8)
                self.assertEqual(bool(f.market_plan(ed)), ed['goal'] == 'PROVE')
                self.assertIn('example :', checks)
                if ref == 'fee-cap':
                    sample = report['intervention'][0]
                    self.assertEqual((sample['original'], sample['alternative']), ([0,70,370],[0,70,600]))
                with self.assertRaisesRegex(ValueError, 'MARKET_FORMULA'):
                    f.prepare_candidate(first, lean, data, addition.replace('false', 'true'), {})


class NativeMarkets(unittest.TestCase):
    def test_each_rule_checks_actual_and_alternative_prefixes(self):
        # One disposable project per mechanism. Neither user data nor credentials
        # are involved; the normal protected workflow repeats the selected one.
        with patch.dict(os.environ, dict(PATH=os.environ['PATH'], WB_TEST_LEAN_DIAGNOSTICS='1'), clear=True):
            for item in f.load(f.ROOT/f.RESEARCH/'markets.json'):
                with self.subTest(reference=item['reference']):
                    world, _, model = f.market_world(item)
                    cfg = world['replay']
                    ns = cfg['namespace']
                    claim = probes.market_claim(item['reference'], ns, True)
                    report, checks = probes.replay(cfg, dict(target=ns+'.balance', goal='PROVE'))
                    self.assertEqual(report['status'], 'pass')
                    result = probes.native(model + claim, ns+'.balance', replay_checks=checks)
                    self.assertEqual(result['status'], 'pass', result['risks'])
