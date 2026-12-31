"""Pre-freeze diagnostics. Candidate code is pure Lean data for a fixed controller."""
from __future__ import annotations

import argparse
import hmac
import json
import os
from pathlib import Path
import re
import resource
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'control'))
import lean_deps
from common import h, load, require

# No text supplied in a question may introduce a command into the inspector.
_NAME = lean_deps.MODULE
_SURFACE = re.compile(
    r'\b(?:sorry|sorryAx|admit|axiom|unsafe|partial|opaque|builtin_initialize|initialize|'
    r'run_cmd|run_tac|run_elab|elab|elab_rules|macro|macro_rules|syntax|declare_syntax_cat|'
    r'notation|infix[lr]?|prefix|postfix|scoped|local|attribute|instance|deriving|export|'
    r'implemented_by|extern|compiler|meta|command|tactic|by|do|IO|EIO|Lean|Lake|System|'
    r'native_decide|ofReduceBool|ofReduceNat|include|omit|option|open|variable|universe|'
    r'WBProbe|WBController|wbPart|wbPositive|wbNegative|wbLeft|wbRight|Frozen|JudgeImports|Solution|'
    r'theorem|lemma|example|inductive|structure|class|section|set_option|termination_by|'
    r'decreasing_by|def|abbrev|namespace|end)\b|[#@"`$;«»\\]'
)


def _strip(source):
    """Remove line and nested block comments without joining adjacent tokens."""
    i = depth = 0
    out = list(source)
    while i < len(source):
        if depth == 0 and source.startswith('--', i):
            j = source.find('\n', i)
            if j == -1:
                j = len(source)
        elif source.startswith('/-', i):
            depth += 1
            j = i + 2
        elif depth and source.startswith('-/', i):
            depth -= 1
            j = i + 2
        elif depth:
            j = i + 1
        else:
            i += 1
            continue
        for k in range(i, j):
            if out[k] != '\n':
                out[k] = ' '
        i = j
    require(not depth, 'PROBE_COMMENT')
    return ''.join(out)


def validate_source(source, env=None):
    """Only plain definitions and abbreviations, with explicit namespace blocks.

    An import is resolved exclusively against the controller lock. Declaration
    continuations must be indented. No quoting, strings, tactics or attributes.
    """
    env = env if env is not None else lean_deps.environment(None)
    require(isinstance(source, str) and 0 < len(source.encode()) <= 64000
            and all(c == '\n' or c.isprintable() for c in source)
            and '/-!' not in source and '/--' not in source, 'PROBE_SURFACE')
    lean_deps.model_imports(source, env)
    plain = _strip(source)
    chunks, names, stack = [], [], []
    header = re.match(r'(?:import '+_NAME+r'\n)+', plain)
    require(header, 'UNLOCKED_IMPORT')
    body = plain[header.end():].removeprefix('set_option autoImplicit false\n')
    continuation = False
    for s in body.splitlines():
        if not s.strip():
            continue
        if s.startswith(' '):
            require(continuation and not _SURFACE.search(s), 'PROBE_SURFACE')
            chunks[-1] += '\n' + s
            continue
        continuation = False
        if m := re.fullmatch(r'(namespace|end) (' + _NAME + r') *', s):
            require(not _SURFACE.search(m[2]) and not m[2].startswith('_root_'), 'PROBE_NAMESPACE')
            if m[1] == 'namespace':
                stack.append(m[2])
            else:
                require(stack and stack.pop() == m[2], 'PROBE_NAMESPACE')
            continue
        m = re.match(r'(?:noncomputable +)?(?:def|abbrev) +(' + _NAME + r')\b', s)
        require(m and not _SURFACE.search(s[m.start(1):]), 'PROBE_SURFACE')
        names.append('.'.join([*stack, m[1]]))
        chunks.append(s)
        continuation = True
    require(not stack and 0 < len(names) <= 128 and len(names) == len(set(names)),
            'PROBE_DECLARATIONS')
    return dict(zip(names, chunks))


def static_checks(source, env=None):
    """Syntactic notices only. Arithmetic and dependency checks require the kernel."""
    return [dict(code='CHECK_NONCOMPUTABLE', declaration=name)
            for name, decl in validate_source(source, env).items()
            if decl.startswith('noncomputable ')]


# Fixed controller module. It is never imported by Frozen, so the candidate
# gets exactly its pinned imports, and cannot change the reporting context.
_INSPECTOR = r'''
import Lean
import Lean.Util.CollectAxioms

open Lean Meta
namespace WBProbe

-- Expose ordinary conditional bounds to arithmetic without adding a
-- candidate-selected tactic or relying on an oracle for an opaque ite.
theorem leIte (p : Prop) [Decidable p] (x y z : Nat) :
    z ≤ (if p then x else y) ↔ (p ∧ z ≤ x) ∨ (¬ p ∧ z ≤ y) :=
  if h : p then by simp [h] else by simp [h]

theorem iteLe (p : Prop) [Decidable p] (x y z : Nat) :
    (if p then x else y) ≤ z ↔ (p ∧ x ≤ z) ∨ (¬ p ∧ y ≤ z) :=
  if h : p then by simp [h] else by simp [h]

-- Closure over the submitted module. Retain the names of all outgoing library
-- edges; collectAxioms independently follows imported definitions and proofs.
def direct (ci : ConstantInfo) : Array Name :=
  ci.type.getUsedConstants ++ (ci.value?.map Expr.getUsedConstants).getD #[]

partial def closure (env : Environment) (root : Name) : Array Name := Id.run do
  let mut todo := #[root]
  let mut seen := #[]
  while !todo.isEmpty do
    let n := todo.back!
    todo := todo.pop
    if seen.contains n then continue
    seen := seen.push n
    if env.getModuleIdxFor? root == env.getModuleIdxFor? n then
      if let some ci := env.find? n then todo := todo ++ direct ci
  return seen.erase root

def names (xs : Array Name) : Json :=
  toJson ((xs.map (fun n => n.toString)).toList.eraseDups.mergeSort)

def numeral? (e : Expr) : Option Nat :=
  if e.isAppOfArity ``OfNat.ofNat 3 then e.getAppArgs[1]!.rawNatLit?
  else e.rawNatLit?

def orderGuard (a b g : Expr) (div : Bool) : Bool :=
  let xs := g.getAppArgs
  if xs.size < 2 then false else
  let l := xs[xs.size - 2]!
  let r := xs.back!
  if div then
    (g.isAppOf ``LT.lt && numeral? l == some 0 && r == b) ||
    (g.isAppOf ``GT.gt && numeral? r == some 0 && l == b) ||
    (g.isAppOf ``Ne && ((l == b && numeral? r == some 0) || (r == b && numeral? l == some 0)))
  else
    ((g.isAppOf ``LE.le || g.isAppOf ``LT.lt) && l == b && r == a) ||
    ((g.isAppOf ``GE.ge || g.isAppOf ``GT.gt) && r == b && l == a)

partial def facts (e : Expr) : List Expr :=
  if e.isAppOfArity ``And 2 then facts e.getAppArgs[0]! ++ facts e.getAppArgs[1]! else [e]

-- Retain guards only within their scope. Fresh fvars keep shadowed binders distinct.
partial def arithmetic (e : Expr) (guards : List Expr := []) : MetaM (Array Json) := do
  let e := e.consumeMData
  match e with
  | .lam n d b _ | .forallE n d b _ =>
    let before ← arithmetic d guards
    withLocalDeclD n d fun f => do
      return before ++ (← arithmetic (b.instantiate1 f) (facts d ++ guards))
  | .letE _ _ v b _ => arithmetic (b.instantiate1 v) guards
  | .app .. =>
    let xs := e.getAppArgs
    let sub := e.isAppOf ``Nat.sub || (e.isAppOfArity ``HSub.hSub 6 && xs[0]!.isConstOf ``Nat)
    let div := e.isAppOf ``Nat.div || e.isAppOf ``Int.ediv || e.isAppOf ``HDiv.hDiv
    let mut acc := #[]
    if (sub || div) && xs.size >= 2 then
      let a := xs[xs.size-2]!
      let b := xs.back!
      let safe := (numeral? b).any (fun n => if div then n > 0 else n == 0) ||
                  guards.any (fun g => orderGuard a b g div)
      acc := acc.push <| Json.mkObj [
        ("op", toJson (if div then "DIVISION_GUARD" else "NAT_SUBTRACTION")), ("guarded", toJson safe)]
    for i in [:xs.size] do
      let gs := if e.isAppOfArity ``ite 5 && i == 3 then facts xs[1]! ++ guards else guards
      acc := acc ++ (← arithmetic xs[i]! gs)
    return acc
  | .proj _ _ b => arithmetic b guards
  | _ => return #[]

def field? (e : Expr) : Option (Nat × Expr) :=
  if e.isAppOfArity ``Prod.fst 3 then some (0, e.appArg!)
  else if e.isAppOfArity ``Prod.snd 3 then some (1, e.appArg!)
  else match e with
    | .proj _ i b => some (i, b)
    | _ => none

-- Gather positional input paths, including a single indirection through local
-- functions such as derived measurements. This does not classify natural language.
partial def projections (env : Environment) (root : Name) (e : Expr) (k : Nat)
    (fuel : Nat := 1) : List Nat := Id.run do
  let mut result := []
  if let some (i, b) := field? e then
    if b == mkBVar k then result := [i]
  if fuel > 0 then
    if let some n := e.getAppFn.constName? then
      if env.getModuleIdxFor? n == env.getModuleIdxFor? root then
        if let some body := (env.find? n).bind (·.value?) then
          result := result ++ projections env root (body.beta e.getAppArgs) k (fuel-1)
  match e with
  | .lam _ _ b _ | .forallE _ _ b _ => return result ++ projections env root b (k+1) fuel
  | .app .. =>
    for a in e.getAppArgs do result := result ++ projections env root a k fuel
    return result
  | _ => return result

partial def paths (env : Environment) (root : Name) (e : Expr) : List Json := Id.run do
  let mut acc := []
  match e with
  | .lam _ _ b _ =>
    let fields := (projections env root b 0).eraseDups
    if fields.length > 1 then acc := [Json.mkObj [("joint", toJson fields)]]
    return acc ++ paths env root b
  | .app .. =>
    if e.getAppFn.isBVar then
      for arg in e.getAppArgs do
        if let some (i, _) := field? arg then
          acc := Json.mkObj [("read", toJson i)] :: acc
    for a in e.getAppArgs do acc := acc ++ paths env root a
    return acc
  | _ => return []

partial def arguments (prev : List (String × Expr)) (e : Expr) (strategy : Expr) : List Json := Id.run do
  let mut acc := []
  match e with
  | .app .. =>
    let args := e.getAppArgs
    for i in [:args.size] do
      let a := args[i]!
      if e.getAppFn == strategy then
        let deps := prev.filterMap (fun (n, v) => if a.containsFVar v.fvarId! then some n else none)
        acc := Json.mkObj [("reads", toJson deps)] :: acc
      if let some n := e.getAppFn.constName? then
        let fixed := a.isLambda && !a.bindingBody!.hasLooseBVar 0
        if a == strategy || fixed then
          acc := Json.mkObj [("function", toJson n.toString), ("slot", toJson i),
                    ("fixed", toJson fixed)] :: acc
      acc := acc ++ arguments prev a strategy
    return acc
  | _ => return []

partial def spine (e : Expr) (prev : List (String × Expr) := []) (policies : List Expr := [])
    : MetaM (List Json) := do
  let e := e.consumeMData
  if e.isAppOfArity ``Iff 2 || e.isAppOfArity ``And 2 || e.isAppOfArity ``Or 2 then
    return (← spine e.getAppArgs[0]! prev policies) ++ (← spine e.getAppArgs[1]! prev policies)
  let ex := e.isAppOfArity ``Exists 2 && e.appArg!.isLambda
  if e.isForall || ex then
    let f := if ex then e.appArg! else e
    let d := f.bindingDomain!
    let p ← isProp d
    let policy := ex && ((← whnf d).isForall || d.isAppOf ``Fin)
    let k := if ex then "exists" else if p then "premise" else "forall"
    let depends := prev.filterMap (fun (n, v) => if d.containsFVar v.fvarId! then some n else none)
    let n := f.bindingName!
    let row := Json.mkObj [("name", toJson n.toString), ("kind", toJson k),
      ("strategy", toJson policy), ("type", toJson (← ppExpr d).pretty),
      ("sequence", toJson ((← whnf d).isAppOf ``List)), ("depends", toJson depends),
      ("enclosing", toJson (prev.map Prod.fst)),
      ("refs", names d.getUsedConstants)]
    let more ← withLocalDeclD n d fun v =>
      spine (f.bindingBody!.instantiate1 v) ((n.toString, v) :: prev)
            (if policy then v :: policies else policies)
    return row :: more
  return policies.flatMap (arguments prev e)

partial def split? (env : Environment) (root : Name) (e : Expr) (fuel : Nat := 8)
    : Option (Expr × Expr) := do
  let e := e.consumeMData
  if e.isAppOfArity ``And 2 then return (e.getAppArgs[0]!, e.getAppArgs[1]!)
  if let .forallE n d b bi := e then
    let (l, r) ← split? env root b fuel
    return (.forallE n d l bi, .forallE n d r bi)
  if fuel == 0 then none else
    let n ← e.getAppFn.constName?
    guard (env.getModuleIdxFor? root == env.getModuleIdxFor? n)
    let v ← (env.find? n).bind (·.value?)
    split? env root (v.beta e.getAppArgs) (fuel-1)

def report (n : Name) : MetaM Json := do
  let env ← getEnv
  let ci ← getConstInfo n
  let some v := ci.value? | throwError "missing definition body"
  let xs ← spine v
  let ax ← Lean.collectAxioms n
  return Json.mkObj [("name", toJson n.toString), ("direct", names (direct ci)),
    ("refs", names (closure env n)), ("axioms", names ax), ("prop", toJson ci.type.isProp),
    ("spine", toJson xs), ("arithmetic", toJson (← arithmetic v)),
    ("paths", toJson (paths env n v)), ("split", toJson (split? env n v).isSome)]

elab "wbPart% " n:ident i:num : term => do
  let env ← getEnv
  let ci ← getConstInfo n.getId
  let some v := ci.value? | throwError "missing target definition"
  let some (a, b) := split? env n.getId v | return mkConst ``False
  return if i.getNat == 0 then a else b

end WBProbe

-- Check each complete command with Lean's own parser before Frozen.lean exists.
run_cmd do
  unless Lean.versionString == "4.37.0" do throwError "version mismatch"
  let env ← getEnv
  for i in [:__COUNT__] do
    let chunk ← IO.FS.readFile s!"decl-{i}.txt"
    match Parser.runParserCategory env `command chunk with
    | .ok stx =>
      unless stx.isOfKind ``Parser.Command.declaration do throwError "non-declaration"
    | .error _ => throwError "invalid or trailing command"
'''


def _draft(names, target, statements, replay_checks, packages):
    # All free text here is controller-owned. Statements are simple proposition
    # references or bridges; replay_checks comes exclusively from replay().
    text = ('import JudgeImports\n' if packages else 'import Frozen\n') + 'import WBController\n'
    text += 'set_option autoImplicit false\nopen Lean Meta\n'
    for stmt in statements:
        require(isinstance(stmt, str) and
                re.fullmatch(r'(?:¬ )?'+_NAME+r'(?: (?:→|↔) '+_NAME+r')?', stmt),
                'PROBE_STATEMENT')
        text += f'example : Prop := {stmt}\n'
    text += replay_checks + '\n'
    goals = {'Positive': target, 'Negative': '¬ '+target,
             'Left': 'wbPart% '+target+' 0', 'Right': 'wbPart% '+target+' 1'}
    for label, proposition in goals.items():
        # The kernel checks a witness inside some, even when a later probe
        # succeeds in the opposite direction. An unsuccessful tactic gives none.
        text += f'''
set_option maxHeartbeats 40000 in
def wb{label} : Option (PLift ({proposition})) := by
  first
  | have p : {proposition} := by decide
    exact some ⟨p⟩
  | have p : {proposition} := by simp [GE.ge, WBProbe.leIte, WBProbe.iteLe, {", ".join(names)}] <;> omega
    exact some ⟨p⟩
  | have p : {proposition} := by omega
    exact some ⟨p⟩
  | exact none
'''
    text += f'''
run_cmd do
  Lean.Elab.Command.liftTermElabM do
    for n in #[{", ".join("`" + n for n in names)}] do
      let result ← WBProbe.report n
      IO.println ("WB_DECL " ++ result.compress)
    for (n, key) in #[{", ".join('("' + n + '", `wb' + n + ')' for n in goals)}] do
      let ci ← getConstInfo key
      let some v := ci.value? | throwError "missing budget result"
      let term ← whnf v
      unless term.isAppOf ``Option.some || term.isAppOf ``Option.none do
        throwError "unknown budget result"
      IO.println s!"WB_SEARCH {{n}} {{term.isAppOf ``Option.some}}"
'''
    return text


def _limits():
    resource.setrlimit(resource.RLIMIT_CPU, (240, 250))
    resource.setrlimit(resource.RLIMIT_FSIZE, (512 << 20, 512 << 20))


def _lean(model, declarations, draft, env):
    tools = [shutil.which(t) for t in ('lake', 'lean')]
    require(all(tools), 'NO_LEAN')
    with tempfile.TemporaryDirectory(prefix='wb-form-') as tmp:
        work = Path(tmp)
        cache = Path(os.environ.get('RUNNER_TEMP', tmp)) / 'lean-deps'
        files = lean_deps.project_files(env)
        # Lake builds the trusted parser before Frozen without importing it into the model.
        files['lakefile.toml'] = files['lakefile.toml'].replace(
            'name = "Frozen"', 'name = "Frozen"\nneeds = ["WBController"]')
        files['lakefile.toml'] += '\n[[lean_lib]]\nname = "WBController"\n'
        imports = ''.join(f'import {m}\n' for m in env['imports'])
        files['WBController.lean'] = imports + _INSPECTOR.replace('__COUNT__', str(len(declarations)))
        for i, s in enumerate(declarations.values()):
            (work / f'decl-{i}.txt').write_text(s)
        for filename, content in files.items():
            (work / filename).write_text(content)
        lean_deps.materialize(env, cache/'sources', work)
        paths = dict.fromkeys([*(str(Path(t).parent) for t in tools), '/usr/bin', '/bin'])
        process_env = dict(LANG='C.UTF-8', PATH=os.pathsep.join(paths), HOME=tmp, TMPDIR=tmp,
                           LEAN_NUM_THREADS='2', MATHLIB_CACHE_DIR=str(cache / 'mathlib'))

        def execute(*cmd):
            with tempfile.TemporaryFile(dir=tmp) as log:
                process = subprocess.run(cmd, cwd=work, env=process_env, timeout=300, stdin=subprocess.DEVNULL,
                                         stdout=log, stderr=subprocess.STDOUT, preexec_fn=_limits)
                log.seek(0)
                output = log.read(8 << 20).decode(errors='replace')
            # Never forward generated obligations or a counterexample from the holdout.
            loc = re.search(r'error: (?:WBController|Solution|Frozen)\.lean:\d+:\d+', output)
            if process.returncode or re.search(r'declaration uses .?sorry\b', output):
                message = f'PROBE_BUILD {" ".join(cmd)} {process.returncode} {loc[0] if loc else ""}'
                if loc:
                    section = re.split(r'(?m)^(?:error|warning|info|trace): ', output[loc.end():], maxsplit=1)[0]
                    if '(deterministic) timeout' in section or 'maximum number of heartbeats' in section:
                        message += ' HEARTBEATS'
                if (os.environ.get('WB_TEST_LEAN_DIAGNOSTICS') == '1' and
                        not os.environ.get('WB_HOLDOUT_SALT') and loc):
                    # Explicitly enabled only for the fixed, public test fixtures.
                    message += '\n' + output[loc.start():loc.start()+3000]
                raise ValueError(message)
            return output

        modules = [m for m in env['imports'] if m.startswith('Mathlib.')]
        if modules:
            execute('lake', 'exe', 'cache', 'get', '--repo=leanprover-community/mathlib4', *modules)
        (work / 'Frozen.lean').write_text(model)
        (work / 'Solution.lean').write_text(draft)
        return execute('lake', 'build', 'Solution')


def _structure(decls, target):
    risks = set()
    row = decls[target]
    related = {target, *row['refs']} & decls.keys()
    premises, sequences = set(), set()
    for name, decl in decls.items():
        spine = decl.pop('spine')
        decl['binders'] = [item for item in spine if 'kind' in item]
        decl['arguments'] = [item for item in spine if 'kind' not in item]
        if name not in related:
            continue
        if any(a['op'] == 'DIVISION_GUARD' and not a['guarded'] for a in decl['arithmetic']):
            risks.add('UNGUARDED_DIVISION')
    for binder in row['binders']:
        if binder['kind'] == 'premise':
            premises.update(binder['refs'])
        if binder['strategy'] and sequences.intersection(binder['enclosing']):
            risks.add('FUTURE_STRATEGY')
        if binder['sequence']:
            sequences.add(binder['name'])
    if any(b['strategy'] for b in row['binders']):
        arguments = row['arguments']
        active, fixed = ({(a['function'], a['slot']) for a in arguments if a.get('fixed') is flag}
                         for flag in (False, True))
        readers = {fn for fn, _ in active} & decls.keys()
        reads = {p['read'] for fn in readers for p in decls[fn]['paths'] if 'read' in p}
        if any(sequences.intersection(a.get('reads', [])) for a in arguments):
            risks.update(('FUTURE_INPUT', 'NO_PRIOR_OBSERVATION'))
        if reads:
            risks.add('NO_PRIOR_OBSERVATION')
        # A premise jointly restricts what the policy reads and another field.
        # Do not infer that such a signal can be produced before observing the outcome.
        for p in premises & decls.keys():
            if any(reads.intersection(f.get('joint', [])) for f in decls[p]['paths']):
                risks.add('EXOGENOUS_ORACLE')
        if active & fixed:
            risks.add('COMPRESSED_BASELINE')
    return sorted(risks)


def native(model, target, *, goal='PROVE', env=None, inspect=(), statements=(), replay_checks=''):
    """Controller entry point. CLI data can never supply replay_checks."""
    env = env if env is not None else lean_deps.environment(None)
    chunks = validate_source(model, env)
    require(goal in ('PROVE', 'REFUTE') and target in chunks and set(inspect) <= chunks.keys(),
            'PROBE_TARGET')
    draft = _draft(sorted(chunks), target, statements, replay_checks, env['packages'])
    out = _lean(model, chunks, draft, env)
    rows = [json.loads(r) for r in re.findall(r'WB_DECL (\{[^\n]+\})', out)]
    decls = {r['name']: r for r in rows}
    answers = re.findall(r'WB_SEARCH (\w+) (true|false)', out)
    search = {k.lower(): v == 'true' for k, v in answers}
    require(len(rows) == len(chunks) and decls.keys() == chunks.keys() and decls[target]['prop']
            and len(answers) == 4 and set(search) == {'positive', 'negative', 'left', 'right'}
            and not (search['positive'] and search['negative']), 'PROBE_REPORT')
    require(all(set(row['axioms']) <= {'propext', 'Classical.choice', 'Quot.sound'}
                for row in rows), 'FORBIDDEN_AXIOM')
    risks = _structure(decls, target)
    expected, opposite = ('positive', 'negative') if goal == 'PROVE' else ('negative', 'positive')
    if search[opposite]:
        status = 'refuted'
    elif risks:
        status = 'unobservable' if set(risks) - {'UNGUARDED_DIVISION'} else 'unsafe-arithmetic'
    elif decls[target]['split'] and (search['left'] or search['right']):
        status = 'conjunction'
    elif search[expected]:
        status = 'solved'
    else:
        status = 'pass'
    return dict(status=status, declarations=decls, risks=risks, search=search, heartbeats=40000,
                toolchain=env['toolchain'], inputs=h([model, env, target, goal, draft]))

# Trusted executors live in this controller. A research file can select a known
# model and supply bounded data, never code, an evaluator or a replacement rule.


def finite_probe(rows, goal='PROVE', *, strategies=1):
    """Rows are (strategy, exogenous input, joint legality, unsigned outcome).

    Test ∃ policy, ∀ input, legal → good. One policy gives plain ∀. In
    particular, negation allows a different bad input for each *fixed* policy.
    This is bounded evidence only, never a proof of a universal claim.
    """
    require(goal in ('PROVE', 'REFUTE') and type(strategies) is int and
            1 <= strategies <= 256, 'PROBE_QUANTIFIERS')
    matrix = [dict() for _ in range(strategies)]
    feasible, bad = set(), {}
    for policy, case, legal, holds in rows:
        require(type(policy) is int and 0 <= policy < strategies and
                type(legal) is bool and type(holds) is bool, 'PROBE_ROW')
        key = h(case)
        require(key not in matrix[policy], 'PROBE_DUPLICATE')
        matrix[policy][key] = legal
        if legal:
            feasible.add(key)
            if not holds:
                bad.setdefault(policy, case)
    exhaustive = all(m.keys() == matrix[0].keys() and any(m.values()) for m in matrix)
    if not feasible:
        status = 'empty-grid'
    elif not exhaustive:
        status = 'incomplete-strategies'
    elif goal == 'REFUTE':
        status = 'pass' if len(bad) == strategies else 'no-refutation'
    else:
        status = 'pass' if len(bad) < strategies else 'refuted'
    return dict(status=status, feasible=sorted(feasible), strategy_exhaustive=exhaustive,
                counterexamples=[dict(policy=p, case=case) for p, case in sorted(bad.items())])



# Each reference has two implementations: Python prefix accounting below and
# a pure Lean model. Source files supply observations, never executable rules.
MARKETS = ('fee-cap', 'immediate-fill', 'call-spread', 'maker-weight')


def market_model(ref, ns):
    """Parameterized public rule and counterfactual, frozen before choosing a claim."""
    require(ref in MARKETS and re.fullmatch(lean_deps.MODULE, ns), 'PROBE_REFERENCE')
    legal = '0 < cap ∧ 0 < rate ∧ xs ≠ []'
    helper = ''
    if ref == 'fee-cap':
        actual = '(xs.map (fun x => min cap (rate * x))).sum'
        other = 'min (cap * xs.length) (rate * xs.sum)'
        metric = ('ys.getLastD 0 + min (unused cap rate xs) (excess cap rate xs) = '
                  'min (cap * xs.length) (rate * xs.sum)')
        helper = '''def unused (cap rate : Nat) (xs : List Nat) : Nat :=
  (xs.map (fun x => if rate * x ≤ cap then cap - rate * x else 0)).sum

def excess (cap rate : Nat) (xs : List Nat) : Nat :=
  (xs.map (fun x => if cap ≤ rate * x then rate * x - cap else 0)).sum

'''
    elif ref == 'immediate-fill':
        actual = 'xs.foldl (fun filled x => min cap (filled + rate * x)) 0'
        other = 'if cap ≤ rate * xs.sum then cap else 0'
        metric = 'ys.getLastD 0 = min cap (rate * xs.sum)'
    elif ref == 'call-spread':
        helper = '''def call (k x : Nat) : Nat :=
  if k ≤ x then x - k else 0

'''
        actual = '(xs.map (fun x => min cap (call rate x))).sum'
        other = '(xs.map (call rate)).sum'
        metric = 'ys.getLastD 0 + (xs.map (call (rate + cap))).sum = (xs.map (call rate)).sum'
    else:
        legal += ' ∧ xs.foldl max 0 ≤ cap'
        actual = '(xs.map (fun x => if x ≤ cap then rate * x * (cap - x) else 0)).sum'
        other = 'rate * cap * xs.sum'
        metric = 'ys.getLastD 0 + (xs.map (fun x => rate * x * x)).sum = rate * cap * xs.sum'
    return f"""import Init
namespace {ns}

{helper}def step (cap rate : Nat) (xs : List Nat) (alternative : Bool) : Nat :=
  if alternative then {other} else {actual}

def trace (cap rate : Nat) (xs : List Nat) (alternative : Bool) : List Nat :=
  (List.range (xs.length + 1)).map (fun n => step cap rate (xs.take n) alternative)

def legal (cap rate : Nat) (xs : List Nat) : Prop :=
  {legal}

def good (cap rate : Nat) (xs ys : List Nat) : Prop :=
  {metric}

end {ns}
"""


def market_path(ref, case, alternative):
    c, r, xs = _case(case)
    require(c > 0 and r > 0 and xs and (ref != 'maker-weight' or max(xs) <= c), 'PROBE_LEGAL')
    path = [0]
    total = 0
    for i, x in enumerate(xs, 1):
        total += x
        if ref == 'fee-cap':
            y = min(i*c, r*total) if alternative else path[-1] + min(c, r*x)
        elif ref == 'immediate-fill':
            y = (c if r*total >= c else 0) if alternative else min(c, r*total)
        elif ref == 'call-spread':
            y = path[-1] + max(x-r, 0) - (0 if alternative else max(x-r-c, 0))
        else:
            y = path[-1] + r*x*(c if alternative else c-x)
        path.append(y)
    return path


def market_metric(ref, case, value):
    c, r, xs = case
    if ref == 'fee-cap':
        low = sum(max(c-r*x, 0) for x in xs)
        high = sum(max(r*x-c, 0) for x in xs)
        return value + min(low, high) == min(len(xs)*c, r*sum(xs))
    if ref == 'immediate-fill':
        return value == min(c, r*sum(xs))
    if ref == 'call-spread':
        return value == sum(min(c, max(x-r, 0)) for x in xs)
    return value + r*sum(x*x for x in xs) == r*c*sum(xs)


def boundaries(ref, c, r):
    """Three samples that cross the rule's own cut, with no fitted constant."""
    if ref == 'maker-weight':
        c = max(4, c // 2 * 2)
        return [[c, r, [c//2 + d, c//2]] for d in (-1, 0, 1)]
    if ref == 'call-spread':
        return [[c, r, [r, r+c+d]] for d in (-1, 0, 1)]
    # Preserve the source parameters. For a fractional cut the last two
    # observations are adjacent ticks on either side, not a fitted new cap.
    edge = c // r
    if ref == 'immediate-fill':
        return [[c, r, [0, n]] for n in range(max(0, edge-1), edge+2)]
    return [[c, r, [int(r < c), n]] for n in range(max(0, edge-1), edge+2)]


def market_claim(ref, ns, name):
    """Generate ordinary Lean Prop definitions. All proof bodies stay controller-owned."""
    bind, args = '(cap rate : Nat) (xs : List Nat)', 'cap rate xs'
    actual = '(trace cap rate xs false).getLastD 0'
    other = '(trace cap rate xs true).getLastD 0'
    metric = {'balance': 'good cap rate xs (trace cap rate xs false)',
              'lower': actual + ' ≤ ' + other, 'upper': other + ' ≤ ' + actual,
              'equivalence': actual + ' = ' + other}[name]
    parts = ''
    if name != 'equivalence':
        if ref == 'fee-cap' and name == 'balance':
            terms = (f'{actual} + unused {args} = cap * xs.length',
                     f'{actual} + excess {args} = rate * xs.sum')
        else:
            cut = {'fee-cap': 'rate * xs.sum ≤ cap * xs.length',
                   'immediate-fill': 'rate * xs.sum < cap',
                   'call-spread': 'xs.foldl max 0 ≤ rate + cap',
                   'maker-weight': 'xs.sum + xs.sum ≤ cap * xs.length'}[ref]
            terms = (f'({cut}) → {metric}', f'¬ ({cut}) → {metric}')
        for label, term in zip(('left', 'right'), terms):
            parts += f'def {label} : Prop := ∀ {bind}, legal {args} → {term}\n'
    return f"""namespace {ns}

def admissible : Prop := ∃ {bind}, legal {args}

{parts}def {name} : Prop :=
  ∀ {bind}, legal {args} → {metric}

def failure : Prop := ¬ {name}

end {ns}
"""


def market_replay(world, cfg, hidden, commitment):
    ref, cases, ns = world['reference'], world['cases'], world['namespace']
    name = cfg['target'].split('.')[-1]
    require(set(cfg) == {'target', 'goal'} and cfg['target'] == ns + '.' + name
            and name in ('balance', 'lower', 'upper', 'equivalence')
            and cfg['goal'] == ('REFUTE' if name == 'equivalence' else 'PROVE'), 'MARKET_TARGET')
    checks, observations = [], []
    for point in cases + hidden:
        c, r, xs = point
        args = f'{c} {r} {xs}'
        checks.append(f'example : {ns}.legal {args} := by unfold {ns}.legal; decide')
        a, b = (reference(world, point, alt) for alt in (False, True))
        holds = []
        for alt, path in enumerate((a, b)):
            trace = f'{ns}.trace {args} {str(bool(alt)).lower()}'
            checks.append(f'example : {trace} = {path} := by decide')
            if name == 'balance':
                ok = market_metric(ref, point, path[-1])
                checks.append(f'example : {"" if ok else "¬ "}{ns}.good {args} ({trace}) := '
                              f'by unfold {ns}.good; decide')
            elif name in ('lower', 'upper'):
                # Swapping the rules tests that the direction actually matters.
                other = (b, a)[alt][-1]
                op = '≤' if name == 'lower' else '≥'
                ok = path[-1] <= other if name == 'lower' else path[-1] >= other
                checks.append(f'example : {"" if ok else "¬ "}(({trace}).getLastD 0 {op} {other}) := by decide')
            else:
                ok = path[-1] == b[-1]
                checks.append(f'example : ({trace}).getLastD 0 {"=" if ok else "≠"} {b[-1]} := by decide')
            holds.append(ok)
        first = next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), None)
        observations.append(dict(case=point, original=a, alternative=b, first=first, holds=holds))
    public = observations[:len(cases)]
    grid = finite_probe([(0, o['case'], True, o['holds'][0]) for o in public], cfg['goal'])
    if cfg['goal'] == 'PROVE' and not all(o['holds'][0] for o in observations[len(cases):]):
        grid['status'] = 'holdout-failed'
    coverage = sorted(h(o['case']) for o in public if o['holds'][0] != o['holds'][1])
    distinct = {o['original'][-1]: h(o['case']) for o in public}
    if not coverage or len(distinct) < 2:
        grid['status'] = 'degenerate'
    grid.update(coverage=coverage, intervention=public, witnesses=list(distinct.values())[:2],
                holdout=commitment, strategy_count=1, risks=[], ablation=None,
                perturbations=dict(author=[], boundary=boundaries(ref, *cases[0][:2])))
    return grid, '\n'.join(checks) + '\n'


# DIRECT: same-price inverse futures versus long-call / short-put settlement.
# One point is [n,m,[g,c,t,r,a,d,v,w,x,b]]. Signed x and b are deliberate.
INVERSE = 'inverse-expiry-v1'
INVERSE_NS = 'InverseExpiry'
INVERSE_MODEL = """import Init
namespace InverseExpiry

def legal (n m g c t r a d v w x : Int) : Prop :=
  0 < n ∧ 0 < m ∧ 0 < g ∧ 0 < c ∧ 0 < t ∧ 0 < r ∧ 0 ≤ a ∧ 0 ≤ d ∧
  0 < w ∧ w < v ∧ -w ≤ x ∧ x ≤ w

def magnitude (z : Int) : Int := Int.ofNat z.natAbs

-- Equal strike, expiry and settlement price. At most one leg exercises.
def exercise (c t r v x : Int) : Int :=
  min (min c t * v) (r * magnitude x)

def gross (n m g x : Int) (future : Bool) : Int :=
  (if future then m else n) * g * x

def step (n m g c t r a d v x : Int) (future : Bool) : Int :=
  gross n m g x future -
    (if future then m * (a * v + d * (v - x))
     else n * exercise c t r v x)

def trace (n m g c t r a d v x : Int) (future : Bool) : List Int :=
  [0, gross n m g x future, step n m g c t r a d v x future]

def twice (z : Int) : Int := z + z

def loss (n m g c t r a d v x b : Int) (future : Bool) : Int :=
  magnitude (twice ((trace n m g c t r a d v x future).getLastD 0 -
    (trace n m g c t r a d v x true).getLastD 0) - b)

def good (n m g c t r a d v w x b : Int) (future : Bool) (budget : Int) : Prop :=
  loss n m g c t r a d v x b future ≤ budget ∧
  (budget ≤ loss n m g c t r a d v 0 b future ∨
   budget ≤ loss n m g c t r a d v (-w) b future ∨
   budget ≤ loss n m g c t r a d v w b future)

def swing (n m g d w : Int) : Int := magnitude (n * g - m * (g + d)) * w

def wing (n c t r v w : Int) : Int := n * min (min c t * v) (r * w)

end InverseExpiry
"""

# An offset is denominated in half-units, so the midpoint need not be rounded.
_INVERSE_BUDGET = """swing n m g d w + max (swing n m g d w) (wing n c t r v w) +
       magnitude (b - (twice (m * (a + d) * v) - wing n c t r v w -
         min (swing n m g d w) (wing n c t r v w)))"""

INVERSE_CLAIM = f"""namespace InverseExpiry

def admissible : Prop :=
  ∃ n m g c t r a d v w x : Int, legal n m g c t r a d v w x

def sharp : Prop :=
  ∀ n m g c t r a d v w x b : Int, legal n m g c t r a d v w x →
    good n m g c t r a d v w x b false
      ({_INVERSE_BUDGET})

def failure : Prop := ¬ sharp

end InverseExpiry
"""


def inverse_values(case):
    require(isinstance(case, list) and len(case) == 3 and isinstance(case[2], list)
            and len(case[2]) == 10, 'PROBE_CASE')
    values = [case[0], case[1], *case[2]]
    n, m, g, c, t, r, a, d, v, w, x, b = values
    require(all(type(i) is int for i in values) and abs(b) < 2**52 and
            0 < g <= 100000 and max(map(abs, [n, m, c, t, r, a, d, v, w, x])) <= 4096,
            'PROBE_CASE')
    require(min(n, m, c, t, r) > 0 and min(a, d) >= 0 and 0 < w < v and abs(x) <= w,
            'PROBE_LEGAL')
    return values


def inverse_bounds(case):
    """Bracket both exercise kinks on the first grid, including the ATM transition."""
    n, m, g, c, t, r, a, d, v, w, _, b = inverse_values(case)
    cut, rem = divmod(min(c, t) * v, r)
    require(not rem and 0 < cut < w, 'INVERSE_BOUNDARY')
    xs = {0, 1, cut-1, cut, cut+1, w}
    return [[n, m, [g, c, t, r, a, d, v, w, x, b]] for x in sorted(xs | {-z for z in xs})]


def inverse_path(values, future, x):
    n, m, g, c, t, r, a, d, v, _, _, _ = values
    if future:
        gross = m*g*v - m*g*(v-x)
        charge = m*a*v + m*d*(v-x)
    else:
        gross = charge = 0
        for intrinsic, side in ((x, 1), (-x, -1)):
            if intrinsic > 0:
                gross += side*n*g*intrinsic
                charge += min(c*n*v, t*n*v, r*n*intrinsic)
    return [0, gross, gross-charge]


def inverse_replay(world, cfg, hidden, commitment):
    ns, cases = world['namespace'], world['cases']
    require(ns == INVERSE_NS and cfg == dict(target=ns+'.sharp', goal='PROVE'), 'INVERSE_TARGET')
    checks, rows = [], []
    formula = ' '.join(_INVERSE_BUDGET.split())
    for case in cases + hidden:
        values = inverse_values(case)
        n, m, g, c, t, r, a, d, v, w, x, b = values
        args = ' '.join(f'({i})' for i in values[:-1])
        checks.append(f'example : {ns}.legal {args} := by unfold {ns}.legal; decide')
        # Independent exact optimum on this finite grid. Check the closed form
        # in Lean, separately from the two endpoint inequalities and all traces.
        spread = [inverse_path(values, False, z)[-1] - inverse_path(values, True, z)[-1]
                  for z in range(-w, w+1)]
        budget = max(abs(2*y-b) for y in spread)
        checks.append(f'open {ns} in\nexample : (fun (n m g c t r a d v w x b : Int) => '
                      f'{formula}) {args} ({b}) = {budget} := by decide')
        paths, holds = [], []
        for future in (False, True):
            flag = str(future).lower()
            paths.append(inverse_path(values, future, x))
            for z in sorted({x, 0, -w, w}):
                inputs = ' '.join(f'({i})' for i in [*values[:9], z])
                path = inverse_path(values, future, z)
                checks.append(f'example : {ns}.trace {inputs} {flag} = {path} := by decide')
            errors = [abs(2*(0 if future else y)-b) for y in spread]
            ok = errors[w+x] <= budget <= max(errors[0], errors[w], errors[-1])
            checks.append(f'example : {"" if ok else "¬ "}{ns}.good {args} ({b}) {flag} {budget} := '
                          f'by unfold {ns}.good; decide')
            holds.append(ok)
        first = next((i for i, pair in enumerate(zip(*paths)) if pair[0] != pair[1]), None)
        rows.append(dict(case=case, original=paths[0], alternative=paths[1], first=first, holds=holds))
    public = rows[:len(cases)]
    grid = finite_probe([(0, row['case'], True, row['holds'][0]) for row in public])
    if not all(row['holds'][0] for row in rows[len(cases):]):
        grid['status'] = 'holdout-failed'
    coverage = sorted(h(row['case']) for row in public if row['first'] is not None
                      and row['holds'][0] != row['holds'][1])
    distinct = {row['original'][-1]: h(row['case']) for row in public}
    if not coverage or len(distinct) < 2:
        grid['status'] = 'degenerate'
    grid.update(coverage=coverage, intervention=public, witnesses=list(distinct.values())[:2],
                holdout=commitment, strategy_count=1, risks=[], ablation=None,
                perturbations=dict(author=[], boundary=inverse_bounds(cases[0])))
    return grid, '\n'.join(dict.fromkeys(checks)) + '\n'


def _case(point):
    require(isinstance(point, list) and len(point) == 3 and isinstance(point[2], list)
            and len(point[2]) <= 12 and all(type(n) is int and 0 <= n <= 4096
            for n in [point[0], point[1], *point[2]]), 'PROBE_CASE')
    return point


def reference(world, point, alternative=False):
    """Replay an independent numeric reference chosen on the trusted baseline."""
    if world['reference'] == INVERSE:
        values = inverse_values(point)
        return inverse_path(values, alternative, values[-2])
    if world['reference'] in MARKETS:
        return market_path(world['reference'], point, alternative)
    require(world['reference'] in ('queue-v1', 'queue-refusal-v1') and type(alternative) is bool,
            'PROBE_REFERENCE')
    cap, seed, arrivals = _case(point)
    refuse = alternative != (world['reference'] == 'queue-refusal-v1')
    path = [seed]
    for demand in arrivals:
        admitted = 0 if refuse else min(cap - path[-1], demand)
        path.append(path[-1] + admitted)
    return path


def gap_point(cfg, case, actions):
    """A gap is an observable difference, never a proof about all inputs."""
    original, other = reference(cfg, case), reference(cfg, case, True)
    if cfg['reference'] in MARKETS or cfg['reference'] == INVERSE:
        return dict(point=h(case), baseline=other[-1], outcome=original[-1], actions=actions,
                    original=original, alternative=other)
    cap, seed, arrivals = case
    require(0 < cap and seed <= cap and len(arrivals) >= 2, 'GAP_ILLEGAL_CASE')
    accepted, idle = sorted((original, other), key=max, reverse=True)
    served = max(accepted) == seed + sum(arrivals)
    return dict(point=h(case), baseline=idle[-1], outcome=served,
                actions=[actions[0 if served else 1]], original=original, alternative=other)


_LOCAL_SALT = 'local-test-only:public-queue-holdout'


def _holdout(world, protected, scope=''):
    # No candidate field selects a seed. Separate domains for draws and the
    # commitment so the public digest cannot serve as a sample generator.
    ci = any(os.environ.get(k, '').lower() in ('true', '1') for k in ('CI', 'GITHUB_ACTIONS'))
    salt = os.environ.get('WB_HOLDOUT_SALT')
    if protected or ci:
        require(protected is True and salt and len(salt.strip()) >= 32 and salt != _LOCAL_SALT
                and all(salt != os.environ.get(k) for k in
                        ('GITHUB_TOKEN', 'ACTIONS_ID_TOKEN_REQUEST_TOKEN', 'CLOUDFLARE_API_TOKEN')),
                'HOLDOUT_SECRET')
    secret = (salt or _LOCAL_SALT).encode()
    binding = h([scope, world])

    def derive(domain):
        return hmac.digest(secret, f'workbench/holdout/1/{binding}/{domain}'.encode(), 'sha256')

    cases = []
    for i in range(64):
        b = derive(f'draw/{i}')
        cap = 4 + b[0]
        seed = b[1] % (cap - 2)
        if len(cases) < 3:
            # Cover below, at and above the discrete capacity boundary.
            total = cap - seed + len(cases) - 1
            a = b[2] % (total + 1)
            c = b[3] % (total - a + 1)
            arrivals = [a, c, total - a - c]
        else:
            # Also vary horizon and distance from the boundary independently.
            arrivals = [x % (cap + 1) for x in b[3:5 + b[2] % 7]]
        if world['reference'] in MARKETS:
            seed = 1 + b[1] % 12
            arrivals = [1 + x % cap for x in b[3:5 + b[2] % 7]]
            if world['reference'] == 'call-spread':
                arrivals = [x + seed * 2 for x in arrivals]
        if world['reference'] == INVERSE:
            n, v = 1 + b[0], 2 + b[1]
            m, w = (n if b[2] % 2 else 1 + b[3]), 1 + b[4] % (v - 1)
            x = int.from_bytes(b[5:7], 'big') % (2*w+1) - w
            bias = int.from_bytes(b[7:10], 'big', signed=True)
            case = [n, m, [1 + b[10], 1 + b[11], 1 + b[12], 1 + b[13], b[14], b[15], v, w, x, bias]]
        else:
            case = [cap, seed, arrivals]
        if case not in cases and case not in world['cases']:
            cases.append(case)
        if len(cases) == 8:
            break
    require(len(cases) == 8, 'HOLDOUT_SIZE')
    return cases, dict(mode='protected' if protected else 'local-test', count=len(cases),
                       commitment=derive('commit/' + h(cases)).hex())


def replay(world, config, *, protected=False, scope=''):
    """Return reference evidence and *required* kernel checks for native().

    The latter are private ephemeral input. Only publish evidence after native
    succeeds. Bind actual declarations to the tested formula by definitional
    equality, including the precise legal condition and strategy order.
    """
    require(set(world) == {'reference', 'namespace', 'cases'} and
            re.fullmatch(lean_deps.MODULE, world['namespace']), 'PROBE_WORLD')
    ns, cases = world['namespace'], world['cases']
    require(isinstance(cases, list) and 2 <= len(cases) <= 32 and
            len(set(map(h, cases))) == len(cases), 'PROBE_GRID')
    require({'goal', 'target'} <= set(config) <= {'goal', 'target', 'margin', 'strategies'}
            and re.fullmatch(lean_deps.MODULE, config['target']) and
            config['target'].startswith(ns + '.'), 'PROBE_CONFIG')
    n, margin = config.get('strategies', 1), config.get('margin')
    require(type(n) is int and n in (1, 2) and ('margin' not in config or
            type(margin) is int and 1 <= margin <= 1024), 'PROBE_PARAMETER')
    goal, target = config['goal'], config['target']
    hidden, commitment = _holdout(world, protected, scope)
    if world['reference'] == INVERSE:
        return inverse_replay(world, config, hidden, commitment)
    if world['reference'] in MARKETS:
        return market_replay(world, config, hidden, commitment)
    bind = '(cap seed : Nat) (xs : List Nat)'
    args = 'cap seed xs'
    policy = 'false' if n == 1 else '(a.val == 1)'
    quantifier = '' if n == 1 else '∃ a : Fin 2, '
    name = 'good' if margin is None else 'goodWithin'
    prop = name if margin is None else f'{name} {margin}'
    metric = ('ys.foldl max 0 = min cap (seed + xs.sum)' if margin is None else
              'min cap (seed + xs.sum) ≤ ys.foldl max 0 + m')
    metric_args = 'cap seed' if margin is None else 'm cap seed'
    checks = [
        f'example : {ns}.{name} = (fun ({metric_args} : Nat) (xs ys : List Nat) => {metric}) := rfl',
        f'example : {ns}.legal = (fun {bind} => 0 < cap ∧ seed ≤ cap ∧ xs ≠ []) := rfl',
        f'example : {ns}.admissible = (∃ {bind}, {ns}.legal {args}) := rfl',
        f'example : {target} = ({quantifier}∀ {bind}, {ns}.legal {args} → '
        f'{ns}.{prop} {args} ({ns}.trace {args} {policy})) := rfl',
        f'example : {ns}.failure = (¬ {target}) := rfl'
    ]

    def run(point, m, *, removed=False):
        cap, seed, xs = _case(point)
        require(0 < cap and (removed or seed <= cap) and len(xs) >= 2, 'PROBE_LEGAL')
        inputs = f'{cap} {seed} {xs}'
        checks.append(f'example : {"¬ " if removed else ""}{ns}.legal {inputs} := '
                      f'by unfold {ns}.legal; decide')
        paths, outcomes = [], []
        for alt in (False, True):
            path = reference(world, point, alt)
            if not removed:
                require(all(s <= t <= min(cap, s+x) for s, x, t in zip(path, xs, path[1:])),
                        'PROBE_ILLEGAL_ACTION')
            trace = f'{ns}.trace {inputs} {str(alt).lower()}'
            checks.append(f'example : {trace} = {path} := by decide')
            bound = min(cap, seed + sum(xs))
            ok = max(path) == bound if m is None else bound <= max(path) + m
            constant = '' if m is None else f' {m}'
            checks.append(f'example : {"" if ok else "¬ "}{ns}.{name}{constant} {inputs} ({trace}) := '
                          f'by unfold {ns}.{name}; decide')
            paths.append(path)
            outcomes.append(ok)
        first = next((i for i, pair in enumerate(zip(*paths)) if pair[0] != pair[1]), None)
        return dict(case=point, original=paths[0], alternative=paths[1], first=first, holds=outcomes)

    def evaluate(m):
        data = [run(p, m) for p in cases + hidden]
        public = data[:len(cases)]
        rows = [(a, r['case'], True, r['holds'][a]) for r in data for a in range(n)]
        grid = finite_probe(rows[:len(cases)*n], goal, strategies=n)
        all_rows = finite_probe(rows, goal, strategies=n)
        if grid['status'] == 'pass' and all_rows['status'] != 'pass':
            grid['status'] = 'holdout-failed'
        excluded = {e['policy'] for e in all_rows['counterexamples']} if goal == 'PROVE' else set()
        coverage = sorted(h(r['case']) for r in public if r['first'] is not None and
                          r['holds'][0] != r['holds'][1] and any(
                              a not in excluded and r['holds'][a] == (goal == 'PROVE')
                              for a in range(n)))
        return dict(grid, coverage=coverage, intervention=public)

    result = evaluate(margin)
    cap, seed, xs = cases[0]
    checks.append(f'example : {ns}.admissible := by exact ⟨{cap}, {seed}, {xs}, '
                  f'by unfold {ns}.legal; decide⟩')
    extremes = [s + sum(x) - c for c, s, x in cases]
    distinct = {max(r['original']): h(r['case']) for r in result['intervention']}
    result.update(witnesses=list(distinct.values())[:2], strategy_count=n)
    if result['status'] == 'pass':
        if not (min(extremes) < 0 < max(extremes) and 0 in extremes and len(distinct) >= 2):
            result['status'] = 'degenerate'
        elif not result['coverage']:
            result['status'] = 'no-intervention'

    # The mechanism itself clips at capacity. Compare both sides under
    # identical arrivals, retaining this documented kink. Candidates cannot
    # name an author-selected constant as a protocol boundary.
    phase = [run([k, 0, [1, 3]], margin) for k in (3, 4, 5)]
    peaks = [max(r['original'] + r['alternative']) for r in phase]
    require(peaks == [3, 4, 4], 'PROBE_CAPACITY_BOUNDARY')
    tests = []
    if margin is not None:
        relative = (margin + 19) // 20  # 5% rounded up to a minimal unit
        for delta in sorted({-1, 1, -relative, relative}):
            varied = evaluate(margin + delta)
            stable = (varied['status'] == 'pass' and
                      set(varied['coverage']).issuperset(result['coverage']))
            tests.append(dict(delta=delta, stable=stable))
            if result['status'] == 'pass' and not stable:
                result['status'] = 'fragile-constant'

    ablation = None
    if n == 1 and margin is None and goal == 'PROVE':
        witness = run([2, 3, [1, 1]], margin, removed=True)
        require(not witness['holds'][0], 'PROBE_ABLATION')
        checks.append('example : 0 < (2 : Nat) ∧ [1, 1] ≠ ([] : List Nat) := by decide')
        derived = f'∀ {bind}, {ns}.good {args} ({ns}.trace {args} false) → seed ≤ cap'
        checks.append(f'''example : {derived} := by
  intro cap seed xs h
  have lower (zs : List Nat) (q : Nat) : q ≤ zs.foldl max q := by
    induction zs generalizing q with
    | nil => exact Nat.le_refl _
    | cons v tail ih =>
      change q ≤ tail.foldl max (max q v)
      exact Nat.le_trans (Nat.le_max_left q v) (ih (max q v))
  have starts : ∃ tail : List Nat, {ns}.trace cap seed xs false = seed :: tail := by
    cases xs <;> exact ⟨_, rfl⟩
  obtain ⟨tail, start⟩ := starts
  rw [start] at h
  unfold {ns}.good at h
  change tail.foldl max (max 0 seed) = min cap (seed + xs.sum) at h
  have bound := lower tail (max 0 seed)
  rw [h] at bound
  exact Nat.le_trans (Nat.le_max_right 0 seed) (Nat.le_trans bound (Nat.min_le_left _ _))''')
        ablation = dict(premise='seed ≤ cap', derived=derived,
                        case=witness['case'], trace=witness['original'])
    result.update(holdout=commitment, risks=[], ablation=ablation,
                  perturbations=dict(author=tests, capacity_peaks=peaks))
    return result, '\n'.join(dict.fromkeys(checks)) + '\n'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('model', type=Path)
    parser.add_argument('--target', help='fully qualified closed Prop to inspect')
    parser.add_argument('--goal', choices=['PROVE', 'REFUTE'], default='PROVE')
    parser.add_argument('--edition', type=Path, help='dependency selection from the controller lock')
    args = parser.parse_args()
    edition = load(args.edition) if args.edition else {}
    env = lean_deps.environment(edition.get('lean_profile'), edition.get('lean_imports'))
    source = args.model.read_text()
    if not args.target:
        print(json.dumps(dict(status='syntax-only', warnings=static_checks(source, env))))
        return 0
    report = native(source, args.target, env=env, goal=args.goal)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return int(report['status'] != 'pass')


if __name__ == '__main__':
    raise SystemExit(main())
