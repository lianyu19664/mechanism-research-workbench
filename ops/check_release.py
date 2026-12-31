"""Offline checks of the exploration launcher. No Git writes or network access."""
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ops import formation, submit


class Release(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch('builtins.print'))

    def test_root_must_be_able_to_finish_both_phases(self):
        root = dict(root='ready', blocked=0, no_gain=0, hard_end=None, token_limit=12000,
                    tokens_spent=0, token_hold=0, cpu_limit=7200, cpu_spent=0, cpu_hold=0)
        budgets = [root, dict(root, root='expired', hard_end=1), dict(root, root='closed', blocked=1),
                   dict(root, root='hold', token_hold=1), dict(root, root='spent', cpu_spent=1),
                   dict(root, root='stalled', no_gain=2)]
        self.assertEqual(submit.unavailable_roots(dict(budgets=budgets)),
                         {'expired', 'closed', 'hold', 'spent', 'stalled'})

    def test_only_the_dispatched_run_can_publish(self):
        receipt = json.dumps(dict(workflow_run_id=123, html_url='offline'))
        status = dict(head_sha='base', run_attempt=1, status='completed', conclusion='success')
        with patch.object(submit, 'command', side_effect=[receipt, json.dumps(status)]) as shell:
            self.assertEqual(submit.workflow('formation', 'base', draft='draft'), '123')
            self.assertEqual(json.loads(shell.call_args_list[0].kwargs['data']),
                             {'ref': 'main', 'inputs': {'draft': 'draft'}})
            self.assertTrue(shell.call_args.args[-1].endswith('/actions/runs/123'))
        for bad in (dict(head_sha='other'), dict(run_attempt=2), dict(conclusion='failure')):
            with patch.object(submit, 'command', side_effect=[receipt, json.dumps(status | bad)]), \
                    self.assertRaises(ValueError):
                submit.workflow('formation', 'base', draft='draft')

    def test_wrong_tree_or_unselected_topic_stops_before_main(self):
        topic = dict(baseline='base', draft='draft', claim='TOPIC', round=1)
        proof = dict(baseline='base', tree='expected', index=submit.h(b'{}'))
        with tempfile.TemporaryDirectory() as folder:
            tmp = Path(folder)
            (tmp / 'release/control').mkdir(parents=True)
            (tmp / 'release/control/index.json').write_text('{}')
            (tmp / 'publication.json').write_text(json.dumps(proof))
            batch = tmp / 'release/ops/research/rounds/1.json'
            batch.parent.mkdir(parents=True)
            batch.write_text(json.dumps(dict(commits=dict(adversary='draft'), selected=[])))
            for tree, error in [('other', 'PUBLICATION_MISMATCH'), ('expected', 'NOT_SELECTED')]:
                with patch.object(submit, 'command') as shell, patch.object(submit, 'workflow', return_value='1'), \
                        patch.object(formation, 'git', return_value=b''), patch.object(formation, 'rev', return_value='base'), \
                        patch.object(formation, 'rev_tree', return_value=tree), self.assertRaisesRegex(ValueError, error):
                    submit.publish(tmp, topic)
                self.assertFalse(any('origin' in cmd.args for cmd in shell.call_args_list))

    def test_complete_snapshot_needs_a_current_bound_admission(self):
        node = dict(id='TOPIC', stage='ADMITTED', admission_current=1, admitted='result')
        admission = dict(id='result', baseline='base', head='head', claim='TOPIC', phase='ADMIT',
                         state='CERTIFIED', job_state='ALL_GREEN', links=dict(run='offline'))
        state = dict(baseline='base', status='COMPLETE', counts=dict(busy=0), errors=[], missing=[],
                     nodes=[node], proofs=[admission])

        def read(doc):
            with patch.object(submit.urllib.request, 'urlopen', return_value=io.BytesIO(json.dumps(doc).encode())):
                submit.snapshot('base', 'TOPIC', 'head')

        read(state)
        for bad in (dict(counts=dict(busy=1)), dict(missing=['preview']), dict(errors=['drift']),
                    dict(nodes=[dict(node, admission_current=0)]), dict(proofs=[dict(admission, head='other')])):
            with self.assertRaises(ValueError):
                read(state | bad)
