"""Compile the frozen Lean goals once with Lake."""
import os
import re
import subprocess
import tempfile
from pathlib import Path

from common import C, OUT, h, load, require, save
from composition import build as compose
import lean_deps
from submission import no_holes, proof_surface, validate_files


def grammar(job):
    validate_files(job['parts'], job['meta']['phase'])
    goals = load(C/'obligations.json')[job['id']]
    plan = compose(job['id'], goals)
    parts = [('Admission.lean', goals['admit'])]
    if job['meta']['phase'] != 'ADMIT':
        parts.append(('Proof.lean', goals['final']))
    code, targets = [], []
    for filename, declarations in parts:
        source = job['parts'][filename]
        proof_surface(source)
        headers = [line for line in source.splitlines() if line.strip() and not line[0].isspace()]
        if plan and filename == 'Proof.lean' and len(headers) == len(declarations) - 1:
            # Only the assembled conclusion may be omitted. All other frozen
            # signatures keep their order, including leaves after the target.
            declarations = {k: v for k, v in declarations.items() if k != plan['summary']['target']}
        wanted = [f'theorem {name} : {ty} := by' for name, ty in declarations.items()]
        require(headers == wanted and len(re.findall(r'\btheorem\b', source)) == len(wanted),
                'TARGET_HEADER_' + filename)
        code.append(source)
        targets.extend(declarations)
    return '\n'.join(code), targets, goals, plan


def project(job, env):
    solution, targets, goals, plan = grammar(job)
    phase = job['meta']['phase']
    if plan:
        targets.insert(0, 'Task.compose')
        solution = plan['before'] + solution
        if phase != 'ADMIT':
            targets.append('Task.assembled')
            solution += '\n' + plan['after']
            target = plan['summary']['target']
            if target not in targets:
                targets.append(target)
                solution += f"\ntheorem {target} : {goals['final'][target]} := by\n  exact Task.assembled\n"
    if phase == 'REPLAY':
        require('Task.refute' in targets, 'INVALID_REPLAY')
        targets.append('Task.replay')
        solution += '\ntheorem Task.replay : ' + goals['final']['Task.refute'] + ' := by\n  exact Task.refute\n'
    entry = 'JudgeImports' if env['packages'] else 'Frozen'
    header = (f'import {entry}\nset_option autoImplicit false\n'
              'set_option maxRecDepth 8192\nset_option maxHeartbeats 2400000\n')
    # The controller alone may issue commands. Lean checks transitive axiom
    # dependencies in this same build, including generated replay/bridge terms.
    solution += '\n' + '\n'.join('#print axioms ' + name for name in targets)
    files = lean_deps.project_files(env)
    files.update({'Frozen.lean': job['parts']['Model.lean'], 'Solution.lean': header + solution + '\n'})
    for name, source in files.items():
        if name.endswith('.lean'):
            no_holes(source)
    return files, targets


def check_axioms(log, targets):
    """Require one complete Lean 4.37 #print axioms report per frozen theorem."""
    reports = re.findall(
        r"'(Task\.[\w']+)' (?:does not depend on any axioms|depends on axioms:\s*\[([^\]]+)\])[ \t]*$",
        log, re.MULTILINE)
    require(targets and sorted(n for n, _ in reports) == sorted(targets), 'AXIOM_REPORT')
    for _, names in reports:
        if names:
            require({n.strip() for n in names.split(',')} <= {'propext', 'Quot.sound', 'Classical.choice'},
                    'FORBIDDEN_AXIOM')


def build(work, env, cache, targets):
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
    check_axioms(raw.decode(errors='replace'), targets)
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
        log = build(work, env, OUT.parent/'lean-deps', targets)
    save(OUT/'kernel.json', dict(mode='lake-build', version=env['toolchain'].split(':v')[1],
                                 build=0, no_sorry=True, targets=targets,
                                 environment=h(env), source=h(files), log=log))
    print('LEAN_BUILD_OK', job['id'], len(targets), 'targets')
