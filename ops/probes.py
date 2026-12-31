"""Pre-freeze checks. Only trusted draft models enter the local Lean project."""
from __future__ import annotations

import argparse
import ast
import itertools
import json
import math
import operator
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'control'))
import lean_deps
from common import h, load, require

OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
       ast.FloorDiv: operator.floordiv, ast.Mod: operator.mod,
       ast.Lt: operator.lt, ast.Gt: operator.gt, ast.Eq: operator.eq,
       ast.LtE: operator.le, ast.GtE: operator.ge, ast.NotEq: operator.ne}
NAME = r"[A-Za-z_][A-Za-z_0-9]*"


def integer(v):
    require(type(v) is int and v.bit_length() <= 512, 'PROBE_INTEGER')
    return v


def boolean(v):
    require(type(v) is bool, 'PROBE_BOOL')
    return v


def expression(source, names):
    """Small integer expressions from data. No Python eval, attributes or calls."""
    require(isinstance(source, str) and 0 < len(source) <= 512, 'PROBE_EXPRESSION')
    tree = ast.parse(source, mode='eval').body
    require(sum(1 for _ in ast.walk(tree)) <= 96, 'PROBE_COMPLEXITY')

    def compile_node(node):
        if isinstance(node, ast.Name):
            require(node.id in names, 'PROBE_UNKNOWN_NAME')
            return operator.itemgetter(node.id)
        if isinstance(node, ast.Constant):
            value = integer(node.value)
            return lambda r: value
        if isinstance(node, ast.UnaryOp):
            arg = compile_node(node.operand)
            if isinstance(node.op, ast.USub):
                return lambda r: -integer(arg(r))
            if isinstance(node.op, ast.Not):
                return lambda r: not boolean(arg(r))
        if isinstance(node, ast.BoolOp):
            args = list(map(compile_node, node.values))
            fold = all if isinstance(node.op, ast.And) else any
            return lambda r: fold(boolean(f(r)) for f in args)
        if isinstance(node, ast.IfExp):
            test, yes, no = map(compile_node, [node.test, node.body, node.orelse])
            return lambda r: yes(r) if boolean(test(r)) else no(r)
        if isinstance(node, ast.BinOp) and type(node.op) in OPS:
            a, b = compile_node(node.left), compile_node(node.right)
            op = OPS[type(node.op)]
            def binary(r):
                x, y = integer(a(r)), integer(b(r))
                if isinstance(node.op, (ast.FloorDiv, ast.Mod)):
                    require(y > 0, 'PROBE_DENOMINATOR')
                return integer(op(x, y))
            return binary
        if isinstance(node, ast.Compare) and all(type(o) in OPS for o in node.ops):
            args = list(map(compile_node, [node.left, *node.comparators]))
            def compare(r):
                lhs = integer(args[0](r))
                for op, f in zip(node.ops, args[1:]):
                    rhs = integer(f(r))
                    if not OPS[type(op)](lhs, rhs):
                        return False
                    lhs = rhs
                return True
            return compare
        raise ValueError('PROBE_UNSUPPORTED_EXPRESSION')

    return compile_node(tree)


def finite_probe(spec, goal='PROVE'):
    """Enumerate a bounded slice, including mutations of the rule output."""
    require(goal in ('PROVE', 'REFUTE'), 'PROBE_GOAL')
    require(set(spec) == {'domains', 'assumptions', 'claim', 'drop', 'observe',
                          'boundary', 'replace'}, 'PROBE_FIELDS')
    domains = spec['domains']
    require(isinstance(domains, dict) and 2 <= len(domains) <= 16 and
            all(re.fullmatch(NAME, k) and isinstance(v, list) and 1 <= len(v) <= 256 and
                len(set(map(integer, v))) == len(v) for k, v in domains.items()), 'PROBE_DOMAINS')
    size = math.prod(map(len, domains.values()))
    require(size <= 100000, 'PROBE_GRID_TOO_LARGE')
    drop, output = spec['drop'], spec['replace']
    rules = spec['assumptions']
    require(isinstance(rules, dict) and 1 <= len(rules) <= 16 and drop in rules and
            output in domains and len(domains[output]) > 1, 'PROBE_MUTATION')
    parse = lambda s: expression(s, domains)
    core = parse(rules[drop])
    others = [parse(s) for k, s in rules.items() if k != drop]
    claim, observe, boundary = map(parse, (spec['claim'], spec['observe'], spec['boundary']))
    report = dict(total=size, feasible=0, boundaries={})
    good, bad, best = {}, {}, {}
    keys = [k for k in domains if k != output]
    for row in itertools.product(*domains.values()):
        point = dict(zip(domains, row))
        if not all(boolean(f(point)) for f in others):
            continue
        delta = integer(boundary(point))
        side = 'below' if delta < 0 else 'above' if delta > 0 else 'equal'
        legal = boolean(core(point))
        rank = (not legal, abs(delta))
        if side not in best or rank < best[side]:
            best[side] = rank
            report['boundaries'][side] = dict(point=point, feasible=legal, delta=delta)
        matches = boolean(claim(point)) == (goal == 'PROVE')
        inputs = tuple(point[k] for k in keys)
        if not legal:
            if not matches:
                bad.setdefault(inputs, point)
            continue
        report['feasible'] += 1
        if not matches:
            return dict(report, status='refuted', counterexample=point)
        good.setdefault(inputs, point)
        value = integer(observe(point))
        if 'witness' not in report:
            report.update(witness=point, observation=value)
        elif value != report['observation'] and any(
                report['witness'][k] != point[k] for k in keys):
            report.setdefault('contrast', point)
    if not good:
        return dict(report, status='empty-grid')
    if 'contrast' not in report or len(report['boundaries']) < 3:
        return dict(report, status='degenerate')
    for key in bad:
        if key in good:
            return dict(report, status='pass', original=good[key], sensitivity=bad[key])
    return dict(report, status='no-sensitivity')


def _strip(source):
    # Preserve offsets when removing strings and nested Lean comments.
    buf = list(source)
    depth, quoted, i = 0, False, 0
    while i < len(source):
        if not depth and not quoted and source.startswith('--', i):
            end = source.find('\n', i)
            if end == -1:
                end = len(source)
        elif not quoted and source.startswith('/-', i):
            depth += 1
            end = i + 2
        elif depth and source.startswith('-/', i):
            depth -= 1
            end = i + 2
        elif not depth and source[i] == '"':
            quoted = not quoted
            end = i + 1
        elif quoted and source[i] == '\\':
            end = min(len(source), i + 2)
        elif depth or quoted:
            end = i + 1
        else:
            i += 1
            continue
        while i < end:
            if buf[i] != '\n':
                buf[i] = ' '
            i += 1
    return ''.join(buf)


def static_checks(source):
    """Syntactic hints only. Local guards may need manual checking."""
    src = _strip(source)
    decls = list(re.finditer(r'(?m)^[ \t]*(?:(?:private|protected|noncomputable)\s+)*'
                             r'(?:def|abbrev|theorem|lemma)\s+([\w.\x27]+)', src))
    warnings = []
    for index, decl in enumerate(decls):
        stop = decls[index+1].start() if index+1 < len(decls) else len(src)
        chunk = src[decl.start():stop]
        def warn(code, offset):
            warnings.append(dict(code=code, declaration=decl[1],
                                 line=src.count('\n', 0, decl.start()+offset)+1))
        if 'noncomputable' in decl[0] and not re.search(r'ℝ|ℂ|\b(?:Real|Complex|Classical|Measure)\b', chunk):
            warn('CHECK_NONCOMPUTABLE', 0)
        if re.search(r'\bNat\b|ℕ|\.length\b|\.natAbs\b', chunk):
            for sub in re.finditer(r'([\w.]+|\))\s*-(?!>)\s*([\w.]+|\()', chunk):
                if sub[1] in ('else', 'then', 'return', 'in') or re.match(
                        r'\([^()]*:\s*(?:Int|ℤ)\s*\)', chunk[sub.start(2):]):
                    continue
                a, b = map(re.escape, sub.groups())
                if sub[2] != '0' and not re.search(
                    rf'(?<![\w.])(?:{b}\s*(?:≤|<=|<)\s*{a}|{a}\s*(?:≥|>=|>)\s*{b})(?![\w.])',
                    chunk[:sub.start()]):
                    warn('NAT_SUBTRACTION', sub.start())
        for div in re.finditer(r'/\s*(\([^()\n]*\)|[\w.]+|\S)', chunk):
            denominator = div[1].strip('() ')
            if re.fullmatch(r'[0-9]+', denominator) and int(denominator) > 0:
                continue
            arg = re.escape(div[1])
            if not re.search(rf'(?<![\w.])(?:0\s*(?:<|≠|!=)\s*{arg}|{arg}\s*(?:>|≠|!=)\s*0)(?![\w.])',
                             chunk[:div.start()]):
                warn('DIVISION_GUARD', div.start())
    return warnings


def slice_checks(projection, config, grid):
    """Check the Python witnesses against the model, including the changed output.

    Only identifiers and bounded integer literals enter Lean here. The pointwise
    claim takes the original inputs followed by the replaceable output.
    """
    finite = config['finite']
    inputs, output = projection['inputs'], finite['replace']
    rule, claim = projection['rule'], projection['claim']
    require(set(projection) == {'inputs', 'rule', 'claim'} and rule != claim and
            all(isinstance(n, str) and re.fullmatch(lean_deps.MODULE, n)
                and n in config['inspect'] for n in (rule, claim)) and
            isinstance(inputs, list) and len(inputs) == len(set(inputs)) and
            set(inputs) == set(finite['domains']) - {output}, 'PROBE_SLICE')
    goal = config.get('goal', 'PROVE') == 'PROVE'
    points = [grid[k] for k in ('witness', 'contrast', 'original')]
    points.extend(b['point'] for b in grid['boundaries'].values() if b['feasible'])
    checks = []
    for changed, point in [(False, p) for p in points] + [(True, grid['sensitivity'])]:
        args = ' '.join(f'({integer(point[k])})' for k in inputs)
        value = f'({integer(point[output])})'
        comparison = '≠' if changed else '='
        neg = '¬ ' if changed == goal else ''
        checks.append(f'example : {rule} {args} {comparison} {value} := by decide')
        checks.append(f'example : {neg}{claim} {args} {value} := by unfold {claim}; decide')
    return '\n'.join(dict.fromkeys(checks)) + '\n'


def lean_draft(config, imported):
    """Typed names only. No tactic or command text from a candidate card."""
    target, premise = config['target'], config['premise']
    extra = config.get('inspect', [])
    require(isinstance(extra, list) and len(extra) <= 12 and target != premise, 'PROBE_INSPECT')
    names = [target, premise, *extra]
    require(all(isinstance(n, str) and re.fullmatch(lean_deps.MODULE, n) for n in names),
            'PROBE_IDENTIFIER')
    goal = config.get('goal', 'PROVE')
    require(goal in ('PROVE', 'REFUTE'), 'PROBE_GOAL')
    text = f'import {imported}\nset_option autoImplicit false\n#version\n'
    text += '#eval IO.println "PROBE_INSPECT_BEGIN"\n'
    for name in names:
        text += f'#check @{name}\nset_option pp.all true in\n#print {name}\n'
    text += f'#check ({target} : Prop)\n#check ({premise} : Prop)\n'
    text += '#eval IO.println "PROBE_INSPECT_END"\n'
    for label, name, negate in [('PREMISE', premise, True), ('TARGET', target, goal == 'PROVE')]:
        # A closed Prop for existence, a closed Prop for the unsigned target.
        # A failed bounded tactic is inconclusive, never acceptance evidence.
        ty = ('¬ ' if negate else '') + name
        instances = ''
        if negate:
            instances = ''.join(
                f'      | (intro h; have test := h {values}; omega)\n'
                for values in ('0', '1', '0 1', '1 0'))
        text += f'''
set_option maxHeartbeats 40000 in
example : True := by
  first
  | have found : {ty} := by
      first
      | (unfold {name}; decide)
      | simp [{name}] <;> omega
{instances}    trace "PROBE_{label}_HIT"
    exact True.intro
  | trace "PROBE_{label}_UNKNOWN"
    exact True.intro
'''
    return text


def _lean(model, draft, env):
    with tempfile.TemporaryDirectory(prefix='formation-') as tmp:
        work = Path(tmp)
        cache = Path(os.environ.get('RUNNER_TEMP', tmp)) / 'lean-deps'
        files = lean_deps.project_files(env)
        files.update({'Frozen.lean': model, 'Solution.lean': draft})
        for filename, content in files.items():
            (work / filename).write_text(content)
        lean_deps.materialize(env, cache/'sources', work)
        process_env = {'LANG': 'C.UTF-8', 'PATH': os.environ['PATH'], 'HOME': tmp,
                       'MATHLIB_CACHE_DIR': str(cache/'mathlib')}
        elan = Path(os.environ.get('ELAN_HOME', Path.home()/'.elan'))
        if elan.is_dir():
            process_env['ELAN_HOME'] = str(elan)
        if 'mathlib' in env['packages']:
            modules = [m for m in env['imports'] if m.startswith('Mathlib.')]
            if modules:
                subprocess.run(['lake', 'exe', 'cache', 'get', '--repo=leanprover-community/mathlib4',
                                *modules], cwd=work, env=process_env, capture_output=True, timeout=300)
        proc = subprocess.run(['lake', 'build', 'Solution'], cwd=work, env=process_env,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=240, text=True)
        out = proc.stdout
        status = 'pass'
        version = re.escape(env['toolchain'].split(':v')[1])
        if (proc.returncode or not re.search(rf'(?m)\bLean {version}$', out)
                or re.search(r'declaration uses .?sorry\b', out)):
            status = 'error'
        elif 'PROBE_PREMISE_HIT' in out:
            status = 'inconsistent'
        elif 'PROBE_TARGET_HIT' in out:
            status = 'refuted'
        elif not all(f'PROBE_{name}_UNKNOWN' in out for name in ('PREMISE','TARGET')):
            status = 'error'
        return dict(status=status, output=out)


def receipt(model, draft, env, grid, lean):
    """Stable transcript without build durations, temporary paths or cache messages."""
    text = lean['output']
    require(lean['status'] == 'pass' and
            all(text.count(f'PROBE_{key}') == 1 for key in
                ('INSPECT_BEGIN', 'INSPECT_END', 'PREMISE_UNKNOWN', 'TARGET_UNKNOWN', 'SLICE_OK'))
            and 'PROBE_PREMISE_HIT' not in text and 'PROBE_TARGET_HIT' not in text,
            'PROBE_MISSING_TRACE')
    block = text.split('PROBE_INSPECT_BEGIN', 1)[1].partition('PROBE_INSPECT_END')[0]
    block = re.sub(r'(?m)^info: .*?Solution\.lean:\d+:\d+:\s*', '', block).strip()
    require(block and all(n in block for n in re.findall(r'(?m)^#print (\S+)', draft)),
            'PROBE_MISSING_EXPANSION')
    return {'finite': grid, 'lean': {'toolchain': env['toolchain'], 'inputs': h([model, draft, env]),
            'print': block, 'premise': 'UNKNOWN', 'target': 'UNKNOWN', 'slice': 'OK'}}


def run(model_source, config, *, env=None, require_lean=False, statements=(), projection=None):
    """Run stage one before any Lean build. Return status and inspectable evidence."""
    report = dict(status='error', warnings=static_checks(model_source))
    try:
        require({'target', 'premise', 'finite'} <= set(config) <=
                {'target', 'premise', 'finite', 'goal', 'inspect'}, 'PROBE_CONFIG')
        env = env if env is not None else lean_deps.environment(None)
        lean_deps.model_imports(model_source, env)
        require(not re.search(r'\b(?:sorry|sorryAx|admit|axiom)\b', _strip(model_source)), 'PROBE_HOLE')
        draft = lean_draft(config, 'JudgeImports' if env['packages'] else 'Frozen')
        grid = finite_probe(config['finite'], config.get('goal', 'PROVE'))
        report.update(finite=grid, status=grid['status'])
        if grid['status'] != 'pass':
            return report
        if projection is not None:
            draft += slice_checks(projection, config, grid)
            draft += '#eval IO.println "PROBE_SLICE_OK"\n'
        if not shutil.which('lake') or not shutil.which('lean'):
            report.update(status='error' if require_lean else 'static-only', reason='NO_LEAN')
            return report
        for statement in statements:
            require(isinstance(statement, str) and statement.strip() and
                    not re.search(r'[\r\n#]|--|/-|\b(?:sorry|sorryAx|admit|axiom|import|theorem)\b', statement),
                    'PROBE_DECLARATION')
            draft += f'#check ({statement} : Prop)\n'
        lean = _lean(model_source, draft, env)
        report.update(lean=lean, status=lean['status'])
        if projection is not None and lean['status'] == 'pass':
            report['evidence'] = receipt(model_source, draft, env, grid, lean)
    except (TypeError, ValueError, KeyError, SyntaxError, OSError, subprocess.SubprocessError) as e:
        report.update(status='error', error=str(e))
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('model', type=Path, help='trusted Lean draft')
    parser.add_argument('--card', type=Path, help='formation card, omit for static checks only')
    parser.add_argument('--edition', type=Path, help='select the locked environment from a draft edition')
    parser.add_argument('--require-lean', action='store_true')
    args = parser.parse_args()
    source = args.model.read_text()
    if not args.card:
        if args.require_lean:
            parser.error('--require-lean requires --card')
        print(json.dumps(static_checks(source), ensure_ascii=False, indent=2))
        return 0
    edition = load(args.edition) if args.edition else {}
    env = lean_deps.environment(edition.get('lean_profile'), edition.get('lean_imports'))
    card = load(args.card)
    report = run(source, card['probes'], env=env, require_lean=args.require_lean,
                 projection=card.get('mechanism', {}).get('slice'))
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return int(report['status'] not in ('pass', 'static-only'))


if __name__ == '__main__':
    raise SystemExit(main())
