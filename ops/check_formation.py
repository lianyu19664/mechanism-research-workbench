"""Real role commits, protected replay and the Worker, all in disposable repositories."""
import copy
import json
import os
from pathlib import Path
import secrets
import shutil
import site
import subprocess
import sys
import tempfile
import unittest

if __package__:
    from . import catalog, formation as f, probes
    from .check_replay import world_fixture, candidate_fixture
else:
    import catalog
    import formation as f
    import probes
    from check_replay import world_fixture, candidate_fixture

RAW = b'Synthetic bounded service rule. Queue starts within capacity. Admit up to the cap.'


def research(kind='BEHAVIOR'):
    code, config = world_fixture()
    domain = dict(name='Queue', anchors=['RULE'], units='slots', versions='v1',
                  scope='bounded service', controls=['admit'], roles=['scheduler'],
                  quantifiers=['all capacities, initial queues and arrival traces'],
                  observations=['initial queue size'], legal_actions=['admit', 'wait'],
                  risk='lost requests', endpoint=['Scheduler', 'Slots', 'Peak', 'Horizon', 'Bound', 'Slots'],
                  scope_conditions=['Initial queue is within the physical capacity.'], external=[])
    world = dict(object='Synthetic queue allocation', domain=domain, baseline='no-admission',
                 assumption_links={'S1': dict(lean=['Queue.legal'], note='The initial state is legal.')},
                 replay=config, sources=[dict(id='RULE', url='https://example.invalid/queue/v1',
                 version='v1', locator='Service', raw_sha256=f.h(RAW))],
                 gap=kind, known=[dict(anchor='RULE', result='Only a one-step bound is known.', covered=[])])
    return world, code


def candidate(pin, key='DEMO', path='COVERAGE'):
    addition, cfg = candidate_fixture()
    card = dict(id=key, path=path, edge=dict(parent=None, kind='ROOT'), world_digest=pin, probes=cfg)
    ed = dict(id=key, target='P', title='Peak service', question='Does peak occupancy saturate?',
              keywords=['service'], headline='Service bound', next='Evaluate overflow', summary='Finite horizon')
    ob = dict(admit={'Task.admit': 'Queue.admissible'}, final={'Task.prove': 'Queue.P'})
    return dict(edition=ed, card=card, obligations=ob), addition


class Governance(unittest.TestCase):
    def test_gap_modes(self):
        world, _ = research('INDISTINGUISHABLE')
        group = f.gap_search(world)['witnesses']
        self.assertEqual(len({x['baseline'] for x in group}), 1)
        self.assertEqual(len({x['outcome'] for x in group}), 2)
        self.assertFalse(set.intersection(*(set(x['actions']) for x in group)))
        self.assertEqual(len(f.gap_search(dict(world, gap='BEHAVIOR'))['points']), 4)
        world['gap'] = 'THEORY'
        points = f.gap_search(world)['points']
        world['known'][0]['covered'] = points[:3]
        self.assertEqual(f.gap_search(world)['points'], points[3:])
        world['known'][0]['covered'] = points
        with self.assertRaisesRegex(ValueError, 'NO_INDEPENDENT_GAP'):
            f.gap_search(world)
        world['known'][0]['covered'] = []
        world['replay']['cases'] = [[4, 0, [1, 1]], [4, 0, [1, 0]]]
        with self.assertRaisesRegex(ValueError, 'NO_INDEPENDENT_GAP'):
            f.gap_search(dict(world, gap='INDISTINGUISHABLE'))

    def test_pareto_frontier_both_caps_and_duplicates(self):
        def item(key, **changes):
            row = dict(id=key, root='queue', semantic=key, status='ELIGIBLE', gap='service',
                       premises=['init'], risks=[], contributions=['COVERAGE'], coverage=['a', 'b'])
            return {**row, **changes}
        ref = item('YY')
        for other in (item('A', premises=['init', 'quiet']), item('B', coverage=['a']),
                      item('C', risks=['truncation']), item('D', contributions=[])):
            self.assertTrue(f.dominates(ref, other))
            self.assertFalse(f.dominates(other, ref))
        self.assertFalse(f.dominates(ref, item('other', gap='different', coverage=['a'])))
        self.assertFalse(f.dominates(ref, item('trade', coverage=['a'], premises=[])))
        group = [item('AA', coverage=['a']), item('BB'), item('CC', semantic='BB'), item('DD'),
                 item('EE'), item('FF', root='another'), item('GG', status='EXPLORE')]
        self.assertEqual(f.rank(group), ['BB', 'DD'])
        self.assertEqual([r['status'] for r in group], [
            'DOMINATED', 'SELECTED', 'DUPLICATE', 'SELECTED', 'QUOTA', 'QUOTA', 'EXPLORE'])

    def test_edge_is_an_obligation_not_a_label(self):
        data, _ = candidate('0'*64)
        card, ob = data['card'], data['obligations']
        parent = dict(id='PARENT', target='B', domain={'name': 'Q'})
        ed = dict(data['edition'], domain=parent['domain'], parent='PARENT', relation='NECESSARY')
        card['edge'] = dict(parent='PARENT', kind='NECESSARY', bridge='Task.bridge')
        check = lambda: f.check_edge(card, ed, {'PARENT': parent}, ob, None)
        with self.assertRaisesRegex(ValueError, 'BRIDGE'):
            check()
        ob['admit']['Task.bridge'] = 'Q.B → Q.P'
        check()
        card['edge']['kind'] = 'SUFFICIENT'
        with self.assertRaisesRegex(ValueError, 'RELATION'):
            check()
        ed['relation'] = 'SUFFICIENT'
        with self.assertRaisesRegex(ValueError, 'BRIDGE'):
            check()
        parent['parent'] = ed['id']
        with self.assertRaisesRegex(ValueError, 'CYCLE'):
            check()

    def test_source_and_world_cannot_hide_constants_or_change_scope(self):
        world, code = research()
        files = {'World.lean': code.encode(), 'world.json': f.canon(world), 'sources/RULE.raw': RAW}
        first = f.freeze_world(files, 'a'*40)
        self.assertEqual(first['model_digest'], f.h(code.encode()))
        for key, value, why in (('sources/RULE.raw', RAW + b'!', 'SOURCE_PIN'),
                                ('World.lean', code.replace('0 < cap', '37 < cap').encode(), 'PARAMETERIZATION'),
                                ('world.json', f.canon(dict(world, grade='KEEP')), 'WORLD_SCOPE')):
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, why):
                f.freeze_world({**files, key: value}, 'a'*40)
        data, lean = candidate(f.h(first))
        for where in ('edition', 'card'):
            forged = copy.deepcopy(data)
            forged[where]['grade'] = 'KEEP'
            with self.assertRaisesRegex(ValueError, 'CANDIDATE_'):
                list(f.candidate_files({'DEMO.json': f.canon(forged), 'DEMO.lean': lean.encode()}, first))
        with self.assertRaisesRegex(ValueError, 'CANDIDATE_DECLARATIONS'):
            f.prepare_candidate(first, code, data, lean + 'def distraction := 5\n', {})

    def test_permissions_and_single_proof_kernel(self):
        workflow = (f.ROOT / '.github/workflows/formation.yml').read_text()
        compute, publish = workflow.split('\n  publish:')
        self.assertNotIn('id-token:', compute)
        self.assertIn('env -i', compute)
        self.assertIn('secrets.WB_HOLDOUT_SALT', compute)
        self.assertNotIn('WB_HOLDOUT_SALT', publish)
        self.assertIn('id-token: write', publish)
        self.assertIn('environment: formation', publish)
        self.assertIn('needs: recompute', publish)
        verify = (f.ROOT / '.github/workflows/verify.yml').read_text()
        self.assertEqual(verify.count('control/wb kernel'), 1)
        self.assertNotIn('control/diff.py', verify)


class Round(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix='formation-git-')
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.root = self.home / 'trusted'
        self.root.mkdir()
        # Exercise the current controller from round one, independent of the live catalog.
        paths = f.git(f.ROOT, 'ls-files', '-z', '--cached', '--others', '--exclude-standard', '--',
                      '.github/workflows', 'lean-toolchain', 'control/*.py', 'control/wb',
                      'control/policy.json', 'control/schemas', 'control/toolchain',
                      'ops/*.py', 'ops/*.mjs', 'ops/research/markets.json', 'registry', 'ui')
        for path in paths.decode().split('\x00'):
            src = f.ROOT / path
            if path and src.is_file():
                dest = self.root / path
                dest.parent.mkdir(exist_ok=True, parents=True)
                shutil.copy2(src, dest)
        control = self.root / 'control'
        f.save(control / 'sources.json', [])
        f.save(control / 'obligations.json', {})
        catalog.freeze(control)
        f.git(self.root, 'init', '-q', '-b', 'main')
        self.commit(self.root)
        self.set_paths('first')
        self.secret = secrets.token_hex(32)
        self.env = dict(PATH=os.environ['PATH'], HOME=str(self.home), RUNNER_TEMP=str(self.home),
                        LANG='C.UTF-8', PYTHONDONTWRITEBYTECODE='1', PYTHONPATH=site.getusersitepackages())
        self.check_clean()

    def commit(self, repo):
        f.git(repo, 'add', '--all')
        f.git(repo, '-c', 'user.name=Test', '-c', 'user.email=test@localhost',
              'commit', '-qm', 'Synthetic integration fixture')

    def set_paths(self, label):
        self.work = self.home / ('draft-' + label)
        self.output = self.home / ('release-' + label)
        self.base = f.rev(self.root)
        self.model = self.work / 'discovery/model'

    def run_cmd(self, *args, root=None, extra=None, reject=None):
        result = subprocess.run(list(map(str, args)), cwd=root or self.root, env={**self.env, **(extra or {})},
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=480)
        self.assertNotIn(self.secret, result.stdout)
        if reject:
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(reject, result.stdout, result.stdout[-1800:])
        else:
            self.assertEqual(result.returncode, 0, result.stdout[-2400:])
        return result.stdout

    def role(self, name, reject=None):
        out = self.run_cmd(sys.executable, '-B', 'ops/formation.py', name, self.work, reject=reject)
        if not reject:
            return json.loads(out)

    def check_clean(self):
        self.assertEqual(f.git(self.root, 'status', '--porcelain'), b'')
        self.assertEqual(f.load(self.root / 'control/sources.json'), [])
        self.assertEqual(f.load(self.root / 'control/obligations.json'), {})
        self.assertEqual(f.load(self.root / 'control/index.json')['claims'], [])

    def start(self):
        start = self.role('begin')
        self.assertEqual(start['baseline'], self.base)
        world, code = research()
        f.save(self.model / 'world.json', world)
        (self.model / 'World.lean').write_text(code)
        (self.model / 'sources/RULE.raw').write_bytes(RAW)
        return start

    def draft(self, paths):
        self.start()
        freeze = self.role('freeze-world')
        for key, path in paths.items():
            data, lean = candidate(freeze['world_digest'], key, path)
            folder = self.work / 'discovery/candidates'
            f.save(folder / (key + '.json'), data)
            (folder / (key + '.lean')).write_text(lean)
        candidates = self.role('nominate')
        f.save(self.work / 'discovery/adversary/cases.json',
               dict(batch=candidates['commit'], cases=[[9, 2, [0, 2, 6]]]))
        self.head = self.role('challenge')['commit']
        self.check_clean()
        f.git(self.root, 'fetch', '--no-tags', '--depth=4', str(self.work), self.head)

    def recompute(self, reject=None, **extra):
        ci = dict(CI='true', GITHUB_ACTIONS='true', GITHUB_REPOSITORY_ID='1517044711',
                  GITHUB_REF='refs/heads/main', GITHUB_RUN_ATTEMPT='1', GITHUB_SHA=self.base,
                  GITHUB_EVENT_NAME='workflow_dispatch', GITHUB_OUTPUT=str(self.home/'output'),
                  WB_HOLDOUT_SALT=self.secret)
        out = self.run_cmd(sys.executable, '-B', 'ops/formation.py', 'recompute', self.head, self.output,
                           extra={**ci, **extra}, reject=reject)
        self.check_clean()
        if not reject:
            self.assertEqual(json.loads(out), f.load(self.output/'publication.json'))
            return self.output / 'tree'

    def test_reject_early_candidate_or_later_world_edit(self):
        self.start()
        p = self.work / 'discovery/candidates/DRAFT.json'
        f.save(p, {})
        self.role('freeze-world', 'ROLE_BOUNDARY_model')
        p.unlink()
        self.role('freeze-world')
        (self.model / 'World.lean').write_text('import Init\n')
        self.role('nominate', 'ROLE_BOUNDARY_candidates')
        self.check_clean()

    def test_isolated_empty_round_and_successor(self):
        self.draft({})
        self.recompute('HOLDOUT_SECRET', WB_HOLDOUT_SALT='')
        self.recompute('CREDENTIAL_BOUNDARY', GITHUB_TOKEN='test-only')
        first = self.recompute()
        self.assertEqual(f.load(first / 'control/sources.json'), [])
        batch = f.load(first / 'ops/research/rounds/1.json')
        self.assertEqual(batch['selected'], [])
        f.git(self.root, 'apply', '--index', str(self.output / 'catalog.patch'))
        self.assertEqual(f.rev_tree(self.root), f.load(self.output / 'publication.json')['tree'])
        self.commit(self.root)
        self.set_paths('successor')
        self.draft({})
        second = self.recompute()
        successor = f.load(second / 'ops/research/rounds/2.json')
        self.assertEqual(successor['previous'], f.h(batch))
        self.assertEqual(successor['selected'], [])
        (second / 'ops/research/rounds/1.json').unlink()
        self.run_cmd(sys.executable, '-B', 'ops/catalog.py', '--check', root=second, reject='ROUND_SEQUENCE')

    def test_protected_nonempty_round_real_kernel_worker_and_tamper(self):
        self.draft({'DEMO': 'COVERAGE', 'SCOUT': 'EXPLORE'})
        tree = self.recompute()
        evidence = tree / 'ops/research/rounds/1.json'
        batch = f.load(evidence)
        self.assertEqual(batch['selected'], ['DEMO'])
        self.assertEqual([r['status'] for r in batch['candidates']], ['SELECTED', 'EXPLORE'])
        row = batch['candidates'][0]
        self.assertEqual(set(row['contributions']), {'COVERAGE', 'DERIVATION'})
        self.assertEqual(row['evidence']['replay']['holdout']['mode'], 'protected')
        self.assertNotIn(self.secret.encode(), evidence.read_bytes())
        index = f.load(tree / 'control/index.json')
        self.assertEqual([r['id'] for r in index['claims']], ['DEMO'])
        self.assertEqual(index['assessments'][0]['grade'], 'KEEP')
        self.assertEqual(index['claims'][0]['formation_digest'], f.h(index['claims'][0]['formation']['record']))
        spec = f.load(tree / 'control/spec/DEMO.json')
        self.assertIsNone(spec['payoff_bridge_digest'])
        f.verify_frozen(tree/'control', 'DEMO', spec)
        self.run_cmd(sys.executable, '-B', 'ops/catalog.py', '--check', root=tree)
        check = self.run_cmd('node', 'ops/check-worker.mjs', '--catalog', tree, '--publication',
                             self.output/'publication.json', root=tree)
        self.assertIn('temporary Lean catalog and protected publication', check)
        self.assertIn('fail 0', check)
        self.assertIn('skipped 0', check)
        self.run_kernel(tree)
        tampered = copy.deepcopy(batch)
        tampered['candidates'][0]['evidence']['replay']['intervention'][0]['original'][1] += 1
        f.save(evidence, tampered)
        self.run_cmd(sys.executable, '-B', 'ops/catalog.py', '--check', root=tree, reject='FORMATION_EVIDENCE')
        f.save(evidence, batch)
        (tree / 'control/models/DEMO.lean').write_bytes((tree / 'control/models/DEMO.lean').read_bytes() + b'\n')
        self.run_cmd(sys.executable, '-B', 'ops/catalog.py', '--check', root=tree, reject='FORMATION_INPUT_DRIFT')

    def test_protected_market_admission_and_conditional_composition(self):
        topic = json.loads(self.run_cmd(sys.executable, '-B', 'ops/formation.py', 'draft', self.work))
        self.head = topic['draft']
        f.git(self.root, 'fetch', '--no-tags', '--depth=4', str(self.work), self.head)
        tree = self.recompute(GITHUB_RUN_ID='2')
        key = topic['claim']
        self.assertEqual(f.load(tree / 'ops/research/rounds/1.json')['selected'], [key])
        folder = self.home / 'admission'
        folder.mkdir()
        f.admission(key, folder, tree/'control')
        f.save(self.home / 'stage/job.json', dict(id=key, meta=dict(phase='ADMIT'),
               parts={p.name: p.read_text() for p in folder.iterdir()}))
        script = 'import kernel; kernel.kernel()'
        out = self.run_cmd(sys.executable, '-B', '-c', script, root=tree, extra={'PYTHONPATH': 'control'})
        self.assertEqual(out.count('lake build Solution'), 1)
        self.assertEqual(f.load(self.home/'stage/kernel.json')['targets'], ['Task.compose', 'Task.admit'])
        self.run_cmd('node', 'ops/check-worker.mjs', '--catalog', tree, '--publication',
                     self.output/'publication.json', root=tree)
        self.run_cmd(sys.executable, '-B', 'ops/catalog.py', '--check', root=tree)

    def run_kernel(self, tree):
        job = dict(id='DEMO', meta=dict(phase='ADMIT'), parts={
            'Model.lean': (tree / 'control/models/DEMO.lean').read_text(),
            'Admission.lean': 'theorem Task.admit : Queue.admissible := by\n'
                              '  exact ⟨4, 0, [1, 1], by unfold Queue.legal; decide⟩\n'})
        f.save(self.home / 'stage/job.json', job)
        script = ("import prepare,kernel; prepare.formed_claim(dict(claim='DEMO',phase='ADMIT')); "
                  "kernel.kernel()")
        out = self.run_cmd(sys.executable, '-B', '-c', script, root=tree, extra={'PYTHONPATH': 'control'})
        self.assertEqual(out.count('lake build Solution'), 1)
        status = f.load(self.home / 'stage/kernel.json')
        self.assertEqual((status['mode'], status['build'], status['no_sorry']), ('lake-build', 0, True))


if __name__ == '__main__':
    unittest.main()
