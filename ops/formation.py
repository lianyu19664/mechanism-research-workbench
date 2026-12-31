"""Build a research round in a separate workspace. Only the controller emits a catalog."""
import argparse
import json
import os
import re
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONTROL = ROOT / 'control'
sys.path.insert(0, str(CONTROL))
from common import canon, decode, h, load, registry, remote, require, save, stamp
import lean_deps
if __package__:
    from . import probes
else:
    import probes

ID = r'[A-Z][A-Z0-9_-]{1,47}'
SHA = r'[0-9a-f]{40}'
HASH = r'[0-9a-f]{64}'
PER_ROUND = 2
ROLES = ('model', 'candidates', 'adversary')
RESEARCH = Path('ops/research')


def prose(obj, *keys):
    for key in keys:
        text = obj.get(key)
        require(isinstance(text, str) and 4 <= len(text.strip()) <= 2000
                and not re.match(r'(?i)^(TODO|TBD|unknown|待填|待补|未填写|占位|<)', text.strip()),
                'FORMATION_TEXT_' + key)


def target(ed):
    return ed['domain']['name'] + '.' + ed['target']


def check_edge(card, ed, editions, obligations, plan):
    edge = card["edge"]
    parent = ed.get("parent")
    require(edge.get("parent") == parent, "FORMATION_PARENT")
    if plan:
        require(plan["claim"] == ed["id"] and plan["target"] ==
                ("Task.prove" if ed["goal"] == "PROVE" else "Task.refute"), "FORMATION_PLAN")
    if not parent:
        require(edge["kind"] == "ROOT", "FORMATION_ROOT")
        return
    require(ed.get("relation") == edge["kind"], "FORMATION_RELATION")
    seen = {ed["id"]}
    cur = parent
    while cur:
        require(cur in editions and cur not in seen, "FORMATION_PARENT_CYCLE_OR_MISSING")
        seen.add(cur)
        cur = editions[cur].get("parent")
    p, child = target(editions[parent]), target(ed)
    require(p != child, "FORMATION_ALIAS")
    # A failed route carries no implication. Logical claims need a real admission obligation.
    if edge["kind"] == "ROUTE_ONLY":
        require("bridge" not in edge, "FORMATION_ROUTE_ONLY")
        prose(edge, "limit")
        return
    forms = {"NECESSARY": f"{p} → {child}", "SUFFICIENT": f"{child} → {p}",
             "EQUIVALENT": f"{p} ↔ {child}"}
    require(edge["kind"] in forms and obligations["admit"].get(edge.get("bridge")) ==
            forms[edge["kind"]], "FORMATION_BRIDGE")


def dominates(a, b):
    """Set inclusion, with strict improvement on at least one measured axis."""
    if a['gap'] != b['gap']:
        return False
    pairs = [(set(a[k]), set(b[k])) for k in ('premises', 'risks')]
    pairs.extend((set(b[k]), set(a[k])) for k in ('coverage', 'contributions'))
    return all(x <= y for x, y in pairs) and any(x < y for x, y in pairs)


def rank(rows):
    """Only comparable, successful research candidates compete. Ties are reproducible."""
    eligible = [r for r in rows if r['status'] == 'ELIGIBLE']
    selected, seen = [], set()
    for row in sorted(eligible, key=lambda r: r['id']):
        if any(dominates(other, row) for other in eligible):
            row['status'] = 'DOMINATED'
        elif row['semantic'] in seen:
            row['status'] = 'DUPLICATE'
        elif len(selected) >= PER_ROUND:
            row['status'] = 'QUOTA'
        else:
            seen.add(row['semantic'])
            selected.append(row['id'])
            row['status'] = 'SELECTED'
    return selected


def history(control):
    folder = control.parent / RESEARCH / 'rounds'
    require(not folder.is_symlink(), 'ROUND_PATH')
    files = list(folder.glob('*'))
    require({p.name for p in files} == {f'{n+1}.json' for n in range(len(files))}
            and all(p.is_file() and not p.is_symlink() for p in files), 'ROUND_SEQUENCE')
    previous = None
    for n in range(1, len(files) + 1):
        batch = load(folder / f'{n}.json')
        first = batch['freeze']
        require(batch['schema'] == 'round/2' and batch['round'] == first['round'] == n
                and batch['previous'] == first['previous'] == previous
                and re.fullmatch(SHA, batch['baseline']) and batch['baseline'] == first['baseline']
                and h(first) == batch['world_digest'] and batch['mode'] == 'protected'
                and first['gap'] == gap_search(first['world'])
                and set(batch['commits']) == set(ROLES)
                and all(re.fullmatch(SHA, v) for v in batch['commits'].values()), 'ROUND_BINDING')
        candidates = batch['candidates']
        require(len({r['id'] for r in candidates}) == len(candidates), 'ROUND_DUPLICATE')
        rows = [dict(r, status='ELIGIBLE') if r['status'] in
                ('SELECTED', 'DOMINATED', 'QUOTA', 'DUPLICATE') else dict(r) for r in candidates]
        require(rank(rows) == batch['selected'] and rows == candidates, 'ROUND_SELECTION')
        yield batch
        previous = h(batch)


def research_digest(ed, model, ob, sources, card, plan):
    env = lean_deps.environment(ed.get('lean_profile'), ed.get('lean_imports'))
    return h([ed, h(model.encode()), ob, sources, card, plan, h(env)])


def machine_record(batch, row):
    evidence = row['evidence']
    native, replay = evidence['native'], evidence['replay']
    holdout = replay['holdout']
    path = row['contribution']
    require(h(evidence) == row['evidence_digest'], 'FORMATION_EVIDENCE')
    first = batch['freeze']
    inputs = [r['case'] for r in replay['intervention']]
    config = first['world']['replay']
    cutoff = len(config['cases'])
    require(inputs[:cutoff] == config['cases'] and 1 <= len(inputs) - cutoff <= 2
            and batch['adversary_digest'] == h(dict(batch=batch['commits']['candidates'], cases=inputs[cutoff:]))
            and replay['feasible'] == sorted(map(h, inputs)) and len(set(replay['witnesses'])) == 2
            and set(replay['witnesses']) <= set(replay['feasible']), 'FORMATION_WITNESSES')
    for r in replay['intervention']:
        a, b = (probes.reference(config, r['case'], alt) for alt in (False, True))
        diff = next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), None)
        require(a == r['original'] and b == r['alternative'] and diff == r['first'], 'FORMATION_TRAJECTORY')
    require(native['status'] == replay['status'] == 'pass' and native['heartbeats'] == 40000
            and not native['risks'] and not replay['risks']
            and native['search']['positive'] is False and native['search']['negative'] is False
            and replay['strategy_exhaustive'] is True and len(replay['feasible']) >= 2
            and replay['coverage'] and set(batch['freeze']['gap']['points']) <= set(replay['feasible'])
            and all(p['stable'] for p in replay['perturbations']['author'])
            and holdout['mode'] == 'protected' and holdout['count'] > 0
            and re.fullmatch(HASH, holdout['commitment'])
            and path in ('COVERAGE', 'DERIVATION') and path in row['contributions']
            and (bool(row['coverage']) if path == 'COVERAGE' else bool(replay['ablation']['derived'])),
            'FORMATION_EVIDENCE')
    return dict(schema='formation/2', claim=row['id'], round=batch['round'], baseline=batch['baseline'],
                world_digest=batch['world_digest'], input_digest=row['input_digest'],
                evidence_digest=h(evidence), round_digest=h(batch), holdout_commitment=holdout['commitment'],
                contribution=path)


def validate_catalog(control, editions):
    """Rebind frozen artifacts without acquiring a secret or rerunning proof acceptance."""
    root = control.parent / RESEARCH
    cards = {p.name.removesuffix('.formation.json'): p for p in (root / 'cards').glob('*.formation.json')}
    by_id = {e['id']: e for e in editions}
    require(set(cards) == set(by_id), 'FORMATION_CARD_SET')
    records = {}
    sources = {s['id']: s for s in load(control / 'sources.json')}
    obligations = load(control / 'obligations.json')
    for batch in history(control):
        for row in batch['candidates']:
            if row['status'] != 'SELECTED':
                continue
            key = row['id']
            require(key in cards and key not in records and re.fullmatch(ID, key), 'FORMATION_RECORD_SET')
            ed, card = by_id[key], load(cards[key])
            model_name = ed.get('model', ed.get('family', key.split('-')[0]))
            require(re.fullmatch(ID + '|[A-Z]', model_name), 'MODEL_NAME')
            model = (control / 'models' / (model_name + '.lean')).read_bytes().decode()
            plan = control / 'plans' / (key + '.json')
            refs = [sources[a] for a in ed['domain']['anchors']]
            require(card['id'] == key and card['world_digest'] == batch['world_digest']
                    and ed['domain'] == batch['freeze']['world']['domain'] and row['root'] == ed['root']
                    and row['contribution'] == card['path'] and card['probes']['target'] == target(ed)
                    and card['probes']['goal'] == ed['goal']
                    and h(refs) == batch['freeze']['sources_digest']
                    and research_digest(ed, model, obligations[key], refs, card,
                                        load(plan) if plan.is_file() else None) == row['input_digest'],
                    'FORMATION_INPUT_DRIFT')
            records[key] = machine_record(batch, row)
    require(set(records) == set(cards), 'FORMATION_RECORD_SET')
    return records


def verify_frozen(control, key, spec):
    editions = [load(p) for p in sorted((control / 'editions').glob('*.json'))]
    records = validate_catalog(control, editions)
    require(key in records and h(records[key]) == spec.get('formation_digest'), 'FORMATION_DIGEST')


def gap_search(world):
    """Derive witnesses from the frozen executor, never from candidate outcomes."""
    cfg, kind = world['replay'], world['gap']
    require(kind in ('INDISTINGUISHABLE', 'THEORY', 'BEHAVIOR'), 'GAP_KIND')
    cases = cfg['cases']
    require(2 <= len(cases) <= 30 and len(set(map(h, cases))) == len(cases), 'GAP_CASES')
    covered = set()
    for item in world['known']:
        require(set(item) == {'anchor', 'result', 'covered'} and
                item['anchor'] in world['domain']['anchors'] and
                set(item['covered']) <= set(map(h, cases)), 'KNOWLEDGE_ANCHOR')
        prose(item, 'result')
        covered.update(item['covered'])
    groups, records = defaultdict(list), []
    for case in cases:
        row = probes.gap_point(cfg, case, world['domain']['legal_actions'])
        groups[row['baseline']].append(row)
        records.append(row)
    if kind == 'INDISTINGUISHABLE':
        points = [r for group in groups.values()
                  if len({r['outcome'] for r in group}) > 1
                  and not set.intersection(*(set(r['actions']) for r in group)) for r in group]
    elif kind == 'THEORY':
        require(world['known'], 'KNOWLEDGE_REQUIRED')
        points = [r for r in records if r['point'] not in covered]
    else:
        points = [r for r in records if r['original'] != r['alternative']]
    require(points, 'NO_INDEPENDENT_GAP')
    return dict(kind=kind, points=sorted(r['point'] for r in points), witnesses=points,
                covered=sorted(covered))


def freeze_world(model, baseline, control=CONTROL):
    """A content-addressed snapshot, created before the candidate path exists."""
    world = decode(model['world.json'])
    cfg, domain = world['replay'], world['domain']
    keys = {'object', 'domain', 'assumption_links', 'baseline', 'known', 'gap', 'replay', 'sources'}
    require(keys <= set(world) <= keys | {'lean_profile', 'lean_imports'}
            and set(domain) == {'name', 'anchors', 'units', 'versions', 'scope', 'controls', 'roles',
                                'quantifiers', 'observations', 'legal_actions', 'risk', 'endpoint',
                                'scope_conditions', 'external'}
            and domain['name'] == cfg['namespace']
            and world['baseline'] == (domain['legal_actions'][1]
                                      if cfg['reference'] in (*probes.MARKETS, probes.INVERSE)
                                      else 'no-admission')
            and set(cfg) == {'cases', 'reference', 'namespace'}
            and len(domain['endpoint']) == 6 and len(set(domain['legal_actions'])) == 2
            and len(domain['legal_actions']) == 2 and domain['quantifiers'] and domain['units'],
            'WORLD_SCOPE')
    prose(world, 'object')
    sources = world['sources']
    ids = [s['id'] for s in sources]
    require(ids and ids == domain['anchors'] and len(set(ids)) == len(ids)
            and set(model) == {'world.json', 'World.lean', *(f'sources/{k}.raw' for k in ids)},
            'WORLD_SOURCES')
    for s in sources:
        raw = model['sources/' + s['id'] + '.raw']
        require(set(s) == {'id', 'url', 'version', 'locator', 'raw_sha256'}
                and re.fullmatch(ID, s['id']) and raw and h(raw) == s['raw_sha256']
                and re.fullmatch(r'https://[a-zA-Z0-9./_#?=&:%~-]+', s['url'])
                and s['version'].strip() and s['locator'].strip(), 'SOURCE_PIN')
    require(domain['versions'] == ', '.join(s['version'] for s in sources), 'SOURCE_VERSION')
    env = lean_deps.environment(world.get('lean_profile'), world.get('lean_imports'))
    code = model['World.lean'].decode()
    if cfg['reference'] in probes.MARKETS:
        require(code == probes.market_model(cfg['reference'], domain['name'])
                and all(p in cfg['cases'] for p in probes.boundaries(cfg['reference'], *cfg['cases'][0][:2])),
                'MARKET_WORLD')
    if cfg['reference'] == probes.INVERSE:
        require(domain['name'] == probes.INVERSE_NS and code == probes.INVERSE_MODEL
                and cfg['cases'] and all(p in cfg['cases'] for p in probes.inverse_bounds(cfg['cases'][0])),
                'INVERSE_WORLD')
    names = probes.validate_source(code, env)
    ns = domain['name'] + '.'
    require({ns + n for n in ('step', 'trace', 'legal', 'good')} <= names.keys()
            and all(k.startswith(ns) for k in names)
            and not re.search(r'(?<![\w.])(?:[2-9]|[0-9][0-9_a-zA-Z]+)\b', probes._strip(code)),
            'WORLD_PARAMETERIZATION')
    rounds = list(history(control))
    return dict(round=len(rounds) + 1, previous=h(rounds[-1]) if rounds else None, baseline=baseline,
                world=world, sources_digest=h(sources), model_digest=h(model['World.lean']),
                generator=h(Path(probes.__file__).read_bytes()), environment=h(env), gap=gap_search(world))


def git(cwd, *args, data=None, index=None):
    # Do not pass credentials, Actions command channels or the holdout salt to child processes.
    env = dict(PATH=os.environ['PATH'], LANG='C.UTF-8', GIT_CONFIG_NOSYSTEM='1',
               GIT_CONFIG_GLOBAL=os.devnull, GIT_TERMINAL_PROMPT='0', GIT_NO_REPLACE_OBJECTS='1')
    if index:
        env['GIT_INDEX_FILE'] = str(index)
    return subprocess.run(['git', '-c', 'core.hooksPath=' + os.devnull, *args], cwd=cwd, env=env,
                          input=data, capture_output=True, timeout=90, check=True).stdout


def rev(repo, ref='HEAD'):
    return git(repo, 'rev-parse', '--verify', ref).decode().strip()



# Source records contain facts, units and observations. The four implementations
# and every proof direction are determined here, outside the draft.
QUESTIONS = {
    'fee-cap': ('合并封顶比逐笔计费多收的金额，是否恰好等于未用额度总和与超限金额总和中的较小值？',
                '逐笔实收总额加上未用额度总和，等于笔数乘每笔名义费上限。',
                '逐笔实收总额加上超限金额总和，等于按权利金比例计算的总额。'),
    'immediate-fill': ('IOC 实际成交量是否总为订单量与可用深度的较小值？',
                       '深度不足时逐档累计部分成交。', '深度达到订单量后核对满额成交与剩余撤销。'),
    'call-spread': ('价差的封顶毛支付加上高执行价看涨支付，是否恒等于低执行价看涨支付？',
                    '全部到期价不高于较高执行价时核对两腿。', '存在越过上行封顶点的样本时核对空头抵扣。'),
    'maker-weight': ('线性权重与做市权重之差，是否等于份数乘成交价格刻度平方和？',
                     '平均价格不高于中点时核算价格平方项。', '平均价格超过中点时核算价格平方项。'),
}


def root_id(title, anchors):
    return 'ROOT-' + h([title, anchors])[:24]


def pool(direction='', source=None, control=CONTROL, unavailable=()):
    """Find a measured break before assigning work. A spent frontier may be empty."""
    sources = load(source or ROOT / RESEARCH / 'markets.json')
    used = {a['id'] for a in load(control / 'index.json')['claims']}
    frozen = {(ed['market'], ed['target']) for p in (control/'editions').glob('*.json')
              if (ed := load(p)).get('market')}
    pending = []
    for item in sources if isinstance(sources, list) else [sources]:
        ref, code = item['reference'], item['id']
        require(ref in probes.MARKETS and re.fullmatch('[A-Z][A-Z0-9_]{1,25}', code), 'MARKET_SOURCE')
        matches = [k for k in [code, ref, *item['keywords']] if k.casefold() in direction.casefold()]
        if (direction and not matches) or root_id(item['title'], [code]) in unavailable:
            continue
        # A difference invisible on the first fill motivates a prefix study.
        # Compare normalized gaps, since money and quantities have different units.
        same_start, change, signs = 0, 0, set()
        world, _, _ = market_world(item)
        for point in world['replay']['cases']:
            a, b = (probes.market_path(ref, point, alt) for alt in (False, True))
            signs.update(x < y for x, y in zip(a, b) if x != y)
            if a[-1] != b[-1]:
                same_start += a[1] == b[1]
                change = max(change, abs(a[-1]-b[-1]) / max(a[-1], b[-1]))
        if not change:
            continue
        published = item.get('published_fees')
        if published:
            a = probes.market_path(ref, item['examples'][0], False)
            require([y-x for x, y in zip(a, a[1:])] == published, 'SOURCE_EXAMPLE_MISMATCH')
        hypotheses = ['balance', 'equivalence']
        if len(signs) == 1:
            hypotheses.append('lower' if True in signs else 'upper')
        for name in hypotheses:
            key = code + '-' + name.upper()
            if key not in used and (ref, name) not in frozen:
                pending.append(dict(claim=key, source=item, target=name, gap=change,
                                    common_first=same_start, matches=len(matches)))
    return sorted(pending, key=lambda v: (-v['matches'], v['target'] != 'balance',
                                         v['target'] == 'equivalence',
                                         not v['source'].get('published_fees'),
                                         -v['common_first'], -v['gap'], v['claim']))


def market_world(item):
    ref, key = item['reference'], item['id']
    ns = ref.title().replace('-', '')
    cases = item['examples'].copy()
    for point in probes.boundaries(ref, *cases[0][:2]):
        if point not in cases:
            cases.append(point)
    raw = item['excerpt'].encode()
    source = {k: item[k] for k in ('id', 'url', 'version', 'locator')}
    source.update(raw_sha256=h(raw))
    domain = dict(name=ns, anchors=[key], units=item['units'], versions=item['version'],
                  scope=item['scope'], controls=item['actions'], roles=[item['endpoint'][0]],
                  quantifiers=['所有合法参数与非空有限序列'], observations=[item['inputs']],
                  legal_actions=item['actions'], risk='忽略逐笔边界导致累计值偏差',
                  endpoint=item['endpoint'], scope_conditions=[item['scope']], external=[item['inputs']])
    links = dict(S1=dict(lean=[ns+'.legal', ns+'.step'], note='经济解释仅限所列交易条件。'),
                 E1=dict(lean=[ns+'.trace'], note='两套规则逐步接收同一组外生输入。'))
    world = dict(object=item['title'], domain=domain, baseline=item['actions'][1],
                 known=[dict(anchor=key, result='规则原文给出单笔口径，跨笔恒等式另行核验。', covered=[])],
                 gap='BEHAVIOR', replay=dict(reference=ref, namespace=ns, cases=cases),
                 assumption_links=links, sources=[source])
    return world, raw, probes.market_model(ref, ns)


def market_plan(ed):
    """Only the controller constructs proofs of recombination, never the topic source."""
    if not ed.get('market') or ed['goal'] != 'PROVE':
        return None
    ns, ref = ed['domain']['name'], ed['market']
    labels = QUESTIONS[ref][1:]
    if ref == 'fee-cap' and ed['target'] == 'balance':
        body = f"""  intro cap rate xs h
  have a := Task.left cap rate xs h
  have b := Task.right cap rate xs h
  unfold {ns}.good
  omega"""
    else:
        if ed['target'] in ('lower', 'upper'):
            cut = {'fee-cap': '总比例费不超过名义费总上限', 'immediate-fill': '深度不足',
                   'call-spread': '全部到期价不超过上执行价', 'maker-weight': '均价不超过中点'}[ref]
            labels = [f'在“{cut}”成立时验证不等式。', f'在“{cut}”不成立时验证不等式。']
        body = """  intro cap rate xs h
  have a := Task.left cap rate xs h
  have b := Task.right cap rate xs h
  exact Classical.byCases a b"""
    return dict(claim=ed['id'], target='Task.prove', body=body,
                basis=[ed['basis']],
                branches=[dict(label=label, lemmas=['Task.'+k])
                          for k, label in zip(('left', 'right'), labels)])


def market_candidate(topic, first):
    item, name = topic['source'], topic['target']
    ref, key = item['reference'], topic['claim']
    ns = first['world']['domain']['name']
    law = name != 'equivalence'
    goal = 'PROVE' if law else 'REFUTE'
    a, b = item['actions']
    label, question = {
        'balance': ('计量恒等式', QUESTIONS[ref][0]),
        'lower': ('终值不增', f'对所有合法输入，{a}的终值是否始终不超过{b}的终值？'),
        'upper': ('终值不减', f'对所有合法输入，{a}的终值是否始终不低于{b}的终值？'),
        'equivalence': ('等价性反例', '两套规则在所有合法输入上是否产生相同终值？')
    }[name]
    card = dict(id=key, world_digest=h(first), path='COVERAGE', edge=dict(kind='ROOT', parent=None),
                probes=dict(target=ns+'.'+name, goal=goal))
    ed = dict(id=key, title=item['title'] + ' · ' + label,
              target=name, question=question, keywords=item['keywords'], headline=item['title'],
              summary=question, next='引入异质成交规模，重新检查计量条件。' if law else '定位最早出现差异的输入。')
    final = {'Task.prove': ns+'.'+name, 'Task.left': ns+'.left', 'Task.right': ns+'.right'} if law else {
        'Task.refute': '¬ '+ns+'.equivalence'}
    ob = dict(admit={'Task.admit': ns+'.admissible'}, final=final)
    return dict(card=card, edition=ed, obligations=ob), probes.market_claim(ref, ns, name)


def autodraft(work, direction='', source=None, unavailable=()):
    topics = pool(direction, source, unavailable=unavailable)
    if not topics:
        return None
    topic = topics[0]
    info = begin(work)
    model = work / 'discovery/model'
    world, raw, lean = market_world(topic['source'])
    save(model/'world.json', world)
    (model/'World.lean').write_text(lean)
    (model/'sources'/(world['domain']['anchors'][0]+'.raw')).write_bytes(raw)
    role_commit(work, 'model')
    data, addition = market_candidate(topic, load(model/'freeze.json'))
    path = work / 'discovery/candidates' / topic['claim']
    save(path.with_suffix('.json'), data)
    path.with_suffix('.lean').write_text(addition)
    batch = role_commit(work, 'candidates')
    # The adversary gets frozen inputs, not the reference verdict or holdout.
    grid = world['replay']['cases']
    c, r, xs = grid[0]
    stress = [[c, r, xs[::-1]], [c, r, xs+xs[:1]], [c, r, [0, *xs]], [c, r, [xs[-1], xs[-1]]]]
    cases = [p for i, p in enumerate(stress) if len(p[2]) <= 12 and p not in grid + stress[:i]]
    save(work/'discovery/adversary/cases.json', dict(batch=batch['commit'], cases=cases[:2]))
    draft = role_commit(work, 'adversary')['commit']
    read_draft(work, draft, info['baseline'])
    return dict(baseline=info['baseline'], round=info['round'], draft=draft, claim=topic['claim'])


def admission(claim, folder, control=CONTROL):
    """A real, concrete feasibility proof. No conjecture is assumed or solved here."""
    ed = load(control/'editions'/(claim+'.json'))
    ns = ed['domain']['name']
    row = next(c for c in load(control/'index.json')['claims'] if c['id'] == claim)
    batch = load(control.parent/RESEARCH/'rounds'/f"{row['formation']['record']['round']}.json")
    replay = batch['freeze']['world']['replay']
    c, r, xs = replay['cases'][0]
    values = (probes.inverse_values(replay['cases'][0])[:-1] if replay['reference'] == probes.INVERSE
              else [c, r, xs])
    witnesses = ', '.join(map(str, values))
    (folder/'Model.lean').write_bytes((control/'models'/(ed['model']+'.lean')).read_bytes())
    (folder/'Admission.lean').write_text(f"""theorem Task.admit : {ns}.admissible := by
  exact ⟨{witnesses}, by unfold {ns}.legal; decide⟩
""")


def begin(work):
    require(not work.exists() and not work.resolve().is_relative_to(ROOT), 'SEPARATE_WORKSPACE')
    require(git(ROOT, 'branch', '--show-current').strip() == b'main', 'TRUSTED_MAIN')
    git(ROOT, 'clone', '--no-local', '--depth=1', '--single-branch', '--branch=main', str(ROOT), str(work))
    git(work, 'remote', 'remove', 'origin')
    git(work, 'switch', '-c', 'discovery')
    (work / 'discovery/model/sources').mkdir(parents=True)
    return dict(baseline=rev(work), round=1 + len(list(history(CONTROL))), role=ROLES[0])


def role_files(repo, parent, tree, role):
    """Accept additions to exactly one namespace. No checkout of a draft in CI."""
    paths = git(repo, 'diff-tree', '--no-renames', '--raw', '--no-abbrev', '-r', '-z',
                '--no-commit-id', parent, tree).split(b'\0')[:-1]
    require(len(paths) <= 128 and len(paths) % 2 == 0, 'ROLE_LIMIT')
    allowed = dict(model=rf'(?:World\.lean|world\.json|sources/{ID}\.raw|freeze\.json)',
                   candidates=rf'{ID}\.(?:lean|json)', adversary=r'cases\.json')
    files = {}
    for meta, raw in zip(paths[::2], paths[1::2]):
        src, dst, _, oid, status = meta.decode().split()
        name = re.fullmatch(f'discovery/{role}/({allowed[role]})', raw.decode())
        require(src == ':000000' and dst == '100644' and status == 'A' and name, 'ROLE_BOUNDARY_' + role)
        require(0 < int(git(repo, 'cat-file', '-s', oid)) <= 262144, 'ROLE_FILE_SIZE')
        files[name[1]] = git(repo, 'cat-file', 'blob', oid)
    return files


def role_commit(work, role):
    """Local authoring helper. Protected replay independently repeats every boundary check."""
    require(work.resolve() != ROOT and git(work, 'branch', '--show-current').strip() == b'discovery',
            'SEPARATE_WORKSPACE')
    baseline, parent = rev(ROOT), rev(work)
    require(rev(work, 'HEAD~' + str(ROLES.index(role))) == baseline, 'ROLE_ORDER')
    git(work, 'add', '-A')
    files = role_files(work, parent, rev_tree(work), role)
    if role == 'model':
        require('freeze.json' not in files, 'RESERVED_FREEZE')
        first = freeze_world(files, baseline)
        save(work / 'discovery/model/freeze.json', first)
        git(work, 'add', 'discovery/model/freeze.json')
    elif role == 'candidates':
        first = load(work / 'discovery/model/freeze.json')
        list(candidate_files(files, first))
    else:
        require(set(files) == {'cases.json'} and decode(files['cases.json'])['batch'] == parent,
                'ADVERSARY_PIN')
    git(work, '-c', 'user.name=Formation ' + role, '-c', 'user.email=formation@localhost',
        'commit', '--allow-empty', '-m', 'Research inputs for ' + role)
    return dict(commit=rev(work), **({'world_digest': h(first)} if role == 'model' else {}))


def rev_tree(work):
    return git(work, 'write-tree').decode().strip()


def candidate_files(files, first):
    keys = sorted(p[:-5] for p in files if p.endswith('.json'))
    require(set(files) == {k + ext for k in keys for ext in ('.json', '.lean')}, 'CANDIDATE_SET')
    for key in keys:
        data = decode(files[key + '.json'])
        require(set(data) == {'card', 'edition', 'obligations'}, 'CANDIDATE_FIELDS')
        card, ed = data['card'], data['edition']
        require(set(card) == {'id', 'world_digest', 'edge', 'probes', 'path'}
                and card['world_digest'] == h(first) and key == card['id'] == ed['id']
                and card['path'] in ('COVERAGE', 'DERIVATION', 'EXPLORE')
                and set(card['edge']) <= {'parent', 'kind', 'limit', 'bridge'}, 'CANDIDATE_BINDING')
        allowed = {'id', 'target', 'title', 'question', 'keywords', 'headline', 'summary', 'next',
                   'parent', 'requires', 'relation', 'formalizes', 'lead_digest'}
        require(set(ed) <= allowed and re.fullmatch(ID, key), 'CANDIDATE_EDITION')
        prose(ed, 'title', 'question', 'headline', 'summary', 'next')
        yield data, files[key + '.lean'].decode()


def read_draft(repo, draft, baseline):
    require(re.fullmatch(SHA, draft) and re.fullmatch(SHA, baseline), 'DRAFT_SHA')
    commits, parts = {}, {}
    for role in reversed(ROLES):
        parents = git(repo, 'show', '-s', '--format=%P', draft).decode().split()
        require(len(parents) == 1, 'ROLE_ORDER')
        commits[role] = draft
        parts[role] = role_files(repo, parents[0], draft, role)
        draft = parents[0]
    require(draft == baseline, 'DRAFT_PREDECESSOR')
    model = parts['model']
    frozen = decode(model.pop('freeze.json'))
    first = freeze_world(model, baseline)
    require(h(frozen) == h(first), 'WORLD_DRIFT')
    attack = decode(parts['adversary']['cases.json'])
    require(set(attack) == {'batch', 'cases'} and attack['batch'] == commits['candidates']
            and isinstance(attack['cases'], list) and 1 <= len(attack['cases']) <= 2
            and len(set(map(h, attack['cases']))) == len(attack['cases']), 'ADVERSARY_PIN')
    cfg = first['world']['replay']
    for case in attack['cases']:
        probes.gap_point(cfg, case, first['world']['domain']['legal_actions'])
        require(case not in cfg['cases'], 'ADVERSARY_DUPLICATE')
    return first, commits, model['World.lean'].decode(), list(candidate_files(parts['candidates'], first)), attack


def prepare_candidate(first, model, data, addition, existing):
    world, domain = first['world'], first['world']['domain']
    card, declaration, ob = data['card'], data['edition'], data['obligations']
    key, cfg = card['id'], card['probes']
    require(key not in existing and cfg['goal'] in ('PROVE', 'REFUTE'), 'CANDIDATE_ID')
    root = root_id(world['object'], domain['anchors'])
    ed = dict(declaration, family=key.split('-')[0], model=key, root=root,
              kind='POLICY' if cfg.get('strategies', 1) > 1 else 'FORALL',
              domain=domain, assumption_links=world['assumption_links'], priority=1, goal=cfg['goal'])
    for k in ('lean_profile', 'lean_imports'):
        if k in world:
            ed[k] = world[k]
    ns = domain['name'] + '.'
    ref = world['replay']['reference']
    final = {'Task.prove': target(ed)} if ed['goal'] == 'PROVE' else {'Task.refute': '¬ ' + target(ed)}
    if ref == probes.INVERSE:
        require(cfg == dict(target=probes.INVERSE_NS+'.sharp', goal='PROVE')
                and addition == probes.INVERSE_CLAIM, 'INVERSE_FORMULA')
        ed.update(anchor_kind='RULE')
    if ref in probes.MARKETS:
        law = ed['goal'] == 'PROVE'
        require(ed['target'] in (('balance', 'lower', 'upper') if law else ('equivalence',))
                and addition == probes.market_claim(ref, domain['name'], ed['target']), 'MARKET_FORMULA')
        if law:
            final.update({'Task.left': ns+'left', 'Task.right': ns+'right'})
        source = world['sources'][0]
        point = world['replay']['cases'][0]
        values = [probes.market_path(ref, point, alt)[-1] for alt in (False, True)]
        a, b = domain['legal_actions']
        unit = domain['units']
        ed.update(market=ref, anchor_kind='RULE', run=os.getenv('GITHUB_RUN_ID'),
                  example=f'{a}为 {values[0]} {unit}，{b}为 {values[1]} {unit}，相差 {abs(values[0]-values[1])} {unit}。',
                  basis=dict(title=source['version'], url=source['url'], usage=source['locator']))
    require(target(ed) == cfg['target'] and cfg['target'] not in (ns + 'failure', ns + 'admissible')
            and set(ob) == {'admit', 'final'} and ob['admit'].get('Task.admit') == ns + 'admissible'
            and ob['final'] == final, 'FORMATION_TARGET')
    check_edge(card, ed, existing, ob, market_plan(ed))
    require(set(ob['admit']) == {'Task.admit'} | ({card['edge']['bridge']} if 'bridge' in card['edge'] else set()),
            'FORMATION_ADMIT')
    env = lean_deps.environment(ed.get('lean_profile'), ed.get('lean_imports'))
    require(model.endswith('\n') and addition.strip() and not re.search(r'\bimport\b', addition),
            'CANDIDATE_APPEND')
    source = model + addition
    if ref in probes.MARKETS:
        return ed, source, ob, card, env
    names = probes.validate_source(source, env)
    locked = probes.validate_source(model, env)
    require(all(names.get(k) == v for k, v in locked.items()) and names.keys() - locked.keys() ==
            {target(ed), ns + 'failure', ns + 'admissible'}, 'CANDIDATE_DECLARATIONS')
    return ed, source, ob, card, env


def assess(first, prepared, attack, protected):
    ed, source, ob, card, env = prepared
    world, gap, cfg = first['world'], first['gap'], card['probes']
    cases = world['replay']['cases'] + attack['cases']
    replay, checks = probes.replay(dict(world['replay'], cases=cases), cfg, protected=protected, scope=h(first))
    row = dict(id=ed['id'], root=ed['root'], status='REJECTED',
               input_digest=research_digest(ed, source, ob, world['sources'], card, market_plan(ed)))
    if replay['status'] != 'pass':
        return dict(row, reason=replay['status'])
    native = probes.native(source, target(ed), goal=ed['goal'], env=env, replay_checks=checks,
                           statements=[*ob['admit'].values(), *ob['final'].values()])
    if native['status'] != 'pass':
        return dict(row, status='LEMMA' if native['status'] == 'solved' else 'REJECTED',
                    reason=native['status'])
    ns = world['domain']['name'] + '.'
    decl = native['declarations'][target(ed)]
    require({ns + k for k in ('step', 'trace', 'legal')} <= set(decl['refs'])
            and any(b['kind'] == 'premise' and ns + 'legal' in b['refs'] for b in decl['binders']),
            'SEMANTIC_DEPENDENCY')
    require(set(gap['points']) <= set(replay['feasible']), 'GAP_EXCLUDED')
    gain = (set(replay['coverage']) & set(gap['points'])) - set(gap['covered'])
    contributions = []
    if gain:
        contributions.append('COVERAGE')
    if replay['ablation'] and replay['ablation']['derived']:
        contributions.append('DERIVATION')
    evidence = dict(native=native, replay=replay)
    risks = {a['op'] for k, d in native['declarations'].items() if k in [target(ed), *decl['refs']]
             for a in d['arithmetic'] if not a['guarded']}
    row.update(evidence_digest=h(evidence), gap=h(gap), contributions=contributions,
               coverage=sorted(gain), risks=sorted(risks),
               premises=sorted(h(b['refs']) for b in decl['binders'] if b['kind'] == 'premise'),
               semantic=h([first['model_digest'], ed.get('market') and ed['target'], ed['goal'],
                           {k:v for k,v in cfg.items() if k != 'target'}]))
    if card['path'] == 'EXPLORE':
        # Deliberately no work_queue, root allocation or fallback into the formal track.
        return dict(row, status='EXPLORE')
    if card['path'] not in contributions:
        return dict(row, reason='NO_CONTRIBUTION')
    return dict(row, status='ELIGIBLE', contribution=card['path'], evidence=evidence)


def screen(repo, draft, *, protected=False):
    baseline = rev(ROOT)
    first, commits, model, candidates, attack = read_draft(repo, draft, baseline)
    existing = {f.stem: load(f) for f in (CONTROL / 'editions').glob('*.json')}
    # Empty rounds are still protected. A missing secret must never yield a publication.
    if not candidates:
        probes._holdout(first['world']['replay'], protected, scope=h(first))
    prepared, rows = {}, []
    deadline = stamp(int(git(repo, 'show', '-s', '--format=%ct', draft)) + 15 * 86400)
    for data, addition in candidates:
        key = data['card']['id']
        prepared[key] = prepare_candidate(first, model, data, addition, existing)
        prepared[key][0]['deadline'] = deadline
        row = assess(first, prepared[key], attack, protected)
        rows.append(row)
    selected = rank(rows)
    for row in rows:
        if row['id'] not in selected:
            row.pop('evidence', None)
    batch = dict(schema='round/2', mode='protected' if protected else 'local-test',
                 baseline=baseline, round=first['round'], previous=first['previous'], commits=commits,
                 freeze=first, world_digest=h(first), adversary_digest=h(attack),
                 candidates=rows, selected=selected)
    return batch, {k: prepared[k] for k in selected}


def stage(tree, batch, chosen):
    """Second freeze. Write only selected inputs and a complete round ledger to a fresh tree."""
    if __package__:
        from . import catalog
    else:
        import catalog
    control = tree / 'control'
    require(batch['mode'] == 'protected' and list(chosen) == batch['selected'], 'UNPROTECTED_ROUND')
    records = tree / RESEARCH
    sources = {s['id']: s for s in load(control / 'sources.json')}
    obligations = load(control / 'obligations.json')
    for key, (ed, model, ob, card, _) in chosen.items():
        for ref in batch['freeze']['world']['sources']:
            require(sources.setdefault(ref['id'], ref) == ref, 'SOURCE_DRIFT')
        require(key not in obligations and not (control / 'models' / (key + '.lean')).exists(),
                'EDITION_EXISTS')
        obligations[key] = ob
        save(control / 'editions' / (key + '.json'), ed)
        if plan := market_plan(ed):
            save(control / 'plans' / (key + '.json'), plan)
        save(records / 'cards' / (key + '.formation.json'), card)
        (control / 'models').mkdir(exist_ok=True)
        (control / 'models' / (key + '.lean')).write_text(model)
    if chosen:
        save(control / 'sources.json', list(sources.values()))
        save(control / 'obligations.json', obligations)
    path = records / 'rounds' / f"{batch['round']}.json"
    require(not path.exists(), 'ROUND_EXISTS')
    save(path, batch)
    return catalog.freeze(control)


def materialize(batch, chosen, dest):
    """Build the exact future Git tree and a patch, without touching the trusted checkout."""
    require(not dest.exists() and not dest.resolve().is_relative_to(ROOT), 'SEPARATE_OUTPUT')
    tree, index = dest / 'tree', dest / 'git-index'
    tree.mkdir(parents=True)
    git(ROOT, 'read-tree', batch['baseline'], index=index)
    git(ROOT, 'checkout-index', '--all', '--prefix=' + str(tree) + '/', index=index)
    stage(tree, batch, chosen)
    git(ROOT, '--work-tree=' + str(tree), 'add', '--all', '--force', '--', '.', index=index)
    oid = git(ROOT, 'write-tree', index=index).decode().strip()
    patch = git(ROOT, 'diff', '--cached', '--binary', '--no-ext-diff', batch['baseline'], index=index)
    (dest / 'catalog.patch').write_bytes(patch)
    files = []
    for line in git(ROOT, 'ls-tree', '-rz', oid).split(b'\0')[:-1]:
        meta, path = line.decode().split('\t', 1)
        mode, kind, blob = meta.split()
        require(mode in ('100644', '100755') and kind == 'blob', 'TREE_MODE')
        files.append(dict(path=path, oid=blob, mode=mode, digest=h((tree / path).read_bytes())))
    files.sort(key=lambda f: f['path'].encode())
    proof = dict(baseline=batch['baseline'], tree=oid, manifest=h(files),
                 index=h((tree / 'control/index.json').read_bytes()))
    save(dest / 'publication.json', proof)
    index.unlink()
    return proof


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    commands = ap.add_subparsers(dest='command', required=True)
    for cmd in ('begin', 'freeze-world', 'nominate', 'challenge', 'trial'):
        commands.add_parser(cmd).add_argument('workspace', type=Path)
    for cmd in ('pool', 'draft'):
        a = commands.add_parser(cmd)
        if cmd == 'draft':
            a.add_argument('workspace', type=Path)
        a.add_argument('--direction', default='')
        a.add_argument('--source', type=Path)
    ci = commands.add_parser('recompute')
    ci.add_argument('draft')
    ci.add_argument('output', type=Path)
    commands.add_parser('publish')
    args = ap.parse_args()
    if args.command == 'pool':
        result = [dict(claim=t['claim'], title=t['source']['title'], gap=t['gap'],
                       common_first=t['common_first']) for t in pool(args.direction, args.source)]
    elif args.command == 'draft':
        result = autodraft(args.workspace.resolve(), args.direction, args.source)
    elif args.command == 'begin':
        result = begin(args.workspace.resolve())
    elif args.command == 'trial':
        batch, _ = screen(args.workspace, rev(args.workspace))
        result = dict(mode=batch['mode'], round=batch['round'], decisions=[
            dict(id=r['id'], status=r['status'], reason=r.get('reason')) for r in batch['candidates']])
    elif args.command in ('recompute', 'publish'):
        remote()
        require(rev(ROOT) == os.environ['GITHUB_SHA'] and
                not git(ROOT, 'status', '--porcelain', '--untracked-files=all'), 'TRUSTED_BASELINE')
        if args.command == 'recompute':
            require(not os.getenv('ACTIONS_ID_TOKEN_REQUEST_TOKEN') and not os.getenv('GITHUB_TOKEN'),
                    'CREDENTIAL_BOUNDARY')
            batch, chosen = screen(ROOT, args.draft, protected=True)
            result = materialize(batch, chosen, args.output.resolve())
            with open(os.environ['GITHUB_OUTPUT'], 'a') as out:
                for k, val in result.items():
                    print(f'{k}={val}', file=out)
        else:
            body = {k: os.environ['FORMATION_' + k.upper()] for k in ('tree', 'index', 'manifest')}
            require(re.fullmatch(SHA, body['tree']) and re.fullmatch(HASH, body['index'])
                    and re.fullmatch(HASH, body['manifest']) and not os.getenv('WB_HOLDOUT_SALT'),
                    'PUBLISH_BINDING')
            result = registry('formation', dict(body, baseline=rev(ROOT)))
            require(result.get('registered') and result.get('tree') == body['tree'], 'PUBLISH_FAILED')
    else:
        role = dict(zip(('freeze-world', 'nominate', 'challenge'), ROLES))[args.command]
        result = role_commit(args.workspace, role)
    print(json.dumps(result, ensure_ascii=False))


if __name__ == '__main__':
    main()
