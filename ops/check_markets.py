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
from composition import build


class Discovery(unittest.TestCase):
    def setUp(self):
        self.home = self.enterContext(tempfile.TemporaryDirectory())
        self.control = Path(self.home)/'control'
        f.save(self.control/'index.json', dict(claims=[]))
        self.enterContext(patch.dict(os.environ, {'PATH': os.environ['PATH']}, clear=True))

    def test_selection_uses_sources_gaps_history_and_external_directions(self):
        topics = f.pool(control=self.control)
        self.assertEqual(len(topics), 3*len(probes.MARKETS))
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
        self.assertTrue(f.pool('', source, self.control))  # the boundary breaks a match
        root = f.root_id(item['title'], [item['id']])
        self.assertFalse(f.pool('', source, self.control, unavailable={root}))
        f.save(self.control/'editions/ORIGINAL.json', dict(market=item['reference'], target='balance'))
        self.assertEqual(f.pool('', source, self.control)[0]['claim'], 'REPLICA-LOWER')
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
                if ed['goal'] == 'PROVE':
                    self.assertEqual(f.market_plan(ed)['basis'][0]['url'], topic['source']['url'])
                self.assertIn('example :', checks)
                if ref == 'fee-cap':
                    sample = report['intervention'][0]
                    self.assertEqual((sample['original'], sample['alternative']), ([0,70,370],[0,70,600]))
                    self.assertIn('相差 230 微 BTC', ed['example'])
                with self.assertRaisesRegex(ValueError, 'MARKET_FORMULA'):
                    f.prepare_candidate(first, lean, data, addition.replace('false', 'true'), {})


class NativeMarkets(unittest.TestCase):
    def test_each_rule_checks_actual_and_alternative_prefixes(self):
        # A temporary empty index keeps these regressions independent of what has shipped.
        with tempfile.TemporaryDirectory() as tmp, patch.dict(
                os.environ, dict(PATH=os.environ['PATH'], WB_TEST_LEAN_DIAGNOSTICS='1'), clear=True):
            control = Path(tmp)
            f.save(control/'index.json', dict(claims=[]))
            for topic in f.pool(control=control):
                with self.subTest(claim=topic['claim']):
                    world, _, model = f.market_world(topic['source'])
                    cfg = world['replay']
                    first = dict(world=world)
                    data, claim = f.market_candidate(topic, first)
                    ed, source, ob, card, _ = f.prepare_candidate(first, model, data, claim, {})
                    report, checks = probes.replay(cfg, card['probes'])
                    self.assertEqual(report['status'], 'pass')
                    if plan := f.market_plan(ed):
                        f.save(control/'plans'/(ed['id']+'.json'), plan)
                        checks += build(ed['id'], ob, control=control)['before']
                    result = probes.native(source, f.target(ed), goal=ed['goal'], replay_checks=checks)
                    self.assertEqual(result['status'], 'pass', result['risks'])
