"""Compile the frozen Lean goals once with Lake."""
import os
import re
import subprocess
import tempfile
from pathlib import Path

from common import C, OUT, h, load, require, save
from composition import build as compose
import lean_deps


def parts(job):
    goals = load(C/'obligations.json')[job['id']]
    yield 'Admission.lean', goals['admit']
    if job['meta']['phase'] != 'ADMIT':
        yield 'Proof.lean', goals['final']


def no_holes(source):
    # Task.admit is a frozen theorem name and may also occur in later proofs.
    source = re.sub(r'(?<![\w.])Task\.admit\b', '', source)
    require(not re.search(r'\b(?:sorry|sorryAx|admit)\b', source), 'FORBIDDEN_PROOF')


def grammar(job):
    code = []
    for filename, goals in parts(job):
        source = job['parts'][filename]
        no_holes(source)
        # Candidate files contain theorem bodies, not commands or Lake configuration.
        require(not re.search(r'\b(?:import|module|prelude|set_option|run_tac|run_elab|'
                              r'initialize|builtin_initialize|syntax|macro|elab|axiom|'
                              r'unsafe|implemented_by|extern|IO)\b|#|--|/-|[«»\x00]', source),
                'FORBIDDEN_PROOF')
        headers = [line for line in source.splitlines() if line.strip() and not line[0].isspace()]
        wanted = [f'theorem {name} : {ty} := by' for name, ty in goals.items()]
        require(headers == wanted and len(re.findall(r'\btheorem\b', source)) == len(wanted),
                'TARGET_HEADER_' + filename)
        code.append(source)
    return '\n'.join(code)


def project(job, env):
    targets = [name for _, goals in parts(job) for name in goals]
    solution = grammar(job)
    phase = job['meta']['phase']
    goals = load(C/'obligations.json')[job['id']]
    if phase == 'REPLAY':
        require('Task.refute' in targets, 'INVALID_REPLAY')
        targets.append('Task.replay')
        solution += '\ntheorem Task.replay : ' + goals['final']['Task.refute'] + ' := by\n  exact Task.refute\n'
    plan = compose(job['id'], goals)
    if plan:
        targets.insert(0, 'Task.compose')
        solution = plan['before'] + solution
        if phase != 'ADMIT':
            targets.append('Task.assembled')
            solution += '\n' + plan['after']
    entry = 'JudgeImports' if env['packages'] else 'Frozen'
    header = (f'import {entry}\nset_option autoImplicit false\n'
              'set_option maxRecDepth 8192\nset_option maxHeartbeats 2400000\n')
    files = lean_deps.project_files(env)
    files.update({'Frozen.lean': job['parts']['Model.lean'], 'Solution.lean': header + solution + '\n'})
    for name, source in files.items():
        if name.endswith('.lean'):
            no_holes(source)
    return files, targets


def build(work, env, cache):
    # No Actions command channels, credentials or writable workspace caches in the build environment.
    proc_env = {'PATH': os.environ['PATH'], 'HOME': str(work), 'LANG': 'C.UTF-8',
                'MATHLIB_CACHE_DIR': str(cache/'mathlib')}
    lean_deps.materialize(env, cache/'sources', work)
    if 'mathlib' in env['packages']:
        modules = [m for m in env['imports'] if m == 'Mathlib' or m.startswith('Mathlib.')]
        if modules:
            print('lake exe cache get', *modules, flush=True)
            try:
                subprocess.run(['lake', 'exe', 'cache', 'get', '--repo=leanprover-community/mathlib4', *modules],
                               cwd=work, env=proc_env, timeout=300, check=True)
            except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
                print('Mathlib cache unavailable; building from locked sources', flush=True)
    print('lake build Solution', flush=True)
    proc = subprocess.run(['lake', 'build', 'Solution'], cwd=work, env=proc_env,
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    raw = proc.stdout
    (OUT/'build.out').write_bytes(raw)
    if proc.returncode:
        print('LAKE_REJECTED build', proc.returncode, flush=True)
        print(raw.decode(errors='replace').replace('::', '∶∶')[-6000:])
        raise ValueError('LAKE_STATUS_' + str(proc.returncode))
    # Catch holes introduced by tactics too, without rejecting unrelated linter warnings.
    require(not re.search(rb'declaration uses .?sorry\b', raw), 'FORBIDDEN_PROOF')
    return h(raw)


def kernel():
    job = load(OUT/'job.json')
    env = lean_deps.for_job(job)
    files, targets = project(job, env)
    cert = OUT/'cert'
    cert.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='lean-build-') as folder:
        work = Path(folder)
        for name, source in files.items():
            (cert/name).write_text(source)
            (work/name).write_text(source)
        log = build(work, env, OUT.parent/'lean-deps')
    save(OUT/'kernel.json', dict(mode='lake-build', version=env['toolchain'].split(':v')[1],
                                 build=0, no_sorry=True, targets=targets,
                                 environment=h(env), source=h(files), log=log))
    print('LEAN_BUILD_OK', job['id'], len(targets), 'targets')
