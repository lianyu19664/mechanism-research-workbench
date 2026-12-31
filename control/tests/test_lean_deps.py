"""Offline lock and import-boundary checks. Run with python3 -B control/tests/test_lean_deps.py."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import lean_deps as deps
from common import h, load


MATH = [
    'Mathlib.Basic.Real.Basic',
    'Mathlib.Data.Rat.Defs',
    'Mathlib.Algebra.BigOperators.Group.Finset.Basic',
    'Mathlib.Analysis.Convex.Function',
    'Mathlib.Order.CompleteLattice.Basic',
    'Mathlib.Probability.ProbabilityMassFunction.Basic',
    'Mathlib.MeasureTheory.Integral.Bochner.Basic',
]
BAT = 'Batteries.Data.Nat.Lemmas'


class LeanDeps(unittest.TestCase):
    def test_compatibility(self):
        default = deps.environment(None)
        self.assertFalse(default['packages'])
        self.assertNotIn('JudgeImports.lean', deps.project_files(default))
        for profile, module in [('mathlib-nat', 'Mathlib.Data.Nat.Init'), ('batteries-nat', BAT)]:
            env = deps.environment(profile)
            self.assertEqual(env['imports'], [module])
            deps.model_imports('import '+module+'\n', env)
            with self.assertRaisesRegex(ValueError, 'UNLOCKED_IMPORT'):
                deps.environment(profile, MATH)

    def test_mixed_mathlib_batteries(self):
        imports = MATH + [BAT]
        env = deps.environment('mathlib', imports)
        model = ''.join(f'import {name}\n' for name in imports)
        deps.model_imports(model, env)
        files = deps.project_files(env)
        self.assertEqual(files['JudgeImports.lean'], 'import Frozen\n' + model)
        self.assertEqual(json.loads(files['lean-lock.json']), env)
        pins = load(deps.LOCK)['packages']
        manifest = json.loads(files['lake-manifest.json'])
        self.assertTrue(manifest['fixedToolchain'])
        self.assertEqual({p['name']: p['rev'] for p in manifest['packages']},
                         {k: p['rev'] for k, p in pins.items()})
        self.assertEqual(deps.environment('mathlib-nat')['manifest'], manifest)
        self.assertEqual(h(env), h(deps.environment('mathlib', imports)))
        self.assertNotEqual(h(env), h(deps.environment('mathlib', imports[::-1])))
        self.assertEqual(list(deps.environment('batteries', [BAT])['packages']), ['batteries'])

    def test_invalid_modules(self):
        for names in [None, [], MATH[0], MATH*2, [3], [{}], ['Mathlib'], ['Mathlib.DataX.Real'],
                      ['Mathlib.Data...Nat'], ['Mathlib.Data.Real\nimport Lean'], ['Mathlib.Tactic'],
                      ['Mathlib.Data.*'], ['Init'], ['Batteries.Lean'], ['--help'], ['../outside'],
                      ['Mathlib.Data.'+'A'*245], ['Mathlib.Data.X'+str(i) for i in range(65)]]:
            with self.subTest(names=names), self.assertRaisesRegex(ValueError, 'UNLOCKED_IMPORT'):
                deps.environment('mathlib', names)
        for profile in [None, 'batteries', 'missing']:
            with self.assertRaises(ValueError):
                deps.environment(profile, MATH)

    def test_frozen_header(self):
        env = deps.environment('mathlib', MATH[:1])
        for source in ['import Init\nimport Mathlib.Data.Rat.Defs\n',
                       'import Init\n\nimport Lean\n',
                       'import Mathlib.Data.Real.Basic\nprelude\n',
                       'import Init Mathlib.Data.Real.Basic\n']:
            with self.assertRaisesRegex(ValueError, 'UNLOCKED_IMPORT'):
                deps.model_imports(source, env)

    def test_job_rechecks_lock(self):
        model = 'import Init\n'
        with tempfile.TemporaryDirectory() as tmp, patch.object(deps, 'metadata') as metadata:
            original = deps.C
            directory = Path(tmp)
            (directory/'spec').mkdir()
            (directory/'toolchain').mkdir()
            (directory/'toolchain/lakefile.toml').write_bytes((original/'toolchain/lakefile.toml').read_bytes())
            (directory/'policy.json').write_bytes((original/'policy.json').read_bytes())
            spec = dict(lean_profile='mathlib', lean_imports=MATH,
                        lean_lock=h(deps.environment('mathlib', MATH)), model_digest=h(model.encode()))
            path = directory/'spec/X.json'
            job = {'id': 'X', 'parts': {'Model.lean': model}}
            with patch.object(deps, 'C', directory):
                for imports in (MATH, MATH[:1]):
                    spec['lean_imports'] = imports
                    path.write_text(json.dumps(spec))
                    metadata.return_value = dict(id='X', spec_digest=h(path.read_bytes()),
                                                 lean_lock=spec['lean_lock'])
                    if imports == MATH:
                        self.assertEqual(deps.for_job(job)['imports'], imports)
                    else:
                        with self.assertRaisesRegex(ValueError, 'DEPENDENCY_LOCK'):
                            deps.for_job(job)

    def test_pinned_module_is_real_file(self):
        env = deps.environment('batteries', [BAT])
        def materialize_fixture(name, pin, cache, dest):
            dest.mkdir(parents=True)
            (dest/'lean-toolchain').write_text(env['toolchain'])
            (dest/'lake-manifest.json').write_text(json.dumps(dict(name=name, packages=[])))
        with tempfile.TemporaryDirectory() as tmp, patch.object(deps, 'unpack', materialize_fixture):
            project = Path(tmp)
            with self.assertRaisesRegex(ValueError, 'MISSING_PINNED_MODULE'):
                deps.materialize(env, project/'cache', project)


if __name__ == '__main__':
    unittest.main()
