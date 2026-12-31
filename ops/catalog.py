"""Validate all research inputs first. Only a complete catalog may replace frozen files."""
import argparse
import json
import re
import sys
from pathlib import Path

P = Path(__file__).resolve().parents[1] / 'control'
sys.path.insert(0, str(P))
from common import check, h, load, require
from composition import build
from submission import no_holes
import lean_deps
if __package__:
    from . import formation, probes
else:
    import formation, probes

def encoded(obj):
    return (json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False) + '\n').encode()


def declarations(code):
    """Resolve explicit namespace blocks for static checks, without treating comments as code."""
    names, stack = set(), []
    for line in probes._strip(code).splitlines():
        match = re.match(r"^\s*(?:(?:private|protected|noncomputable|partial)\s+)*"
                         r"(namespace|section|end|def|abbrev|structure|inductive|theorem|lemma)\b"
                         r"(?:\s+([\w.']+))?", line)
        if not match:
            continue
        cmd, name = match.groups()
        if cmd in ('namespace', 'section'):
            stack.append(name if cmd == 'namespace' else '')
        elif cmd == 'end':
            if stack:
                stack.pop()
        elif name:
            names.add('.'.join([part for part in stack if part] + [name]))
    return names


def assumptions(ed, declared):
    d, links = ed['domain'], ed['assumption_links']
    result = []
    for cls, field, time in [('SCOPE', 'scope_conditions', 'INIT'),
                             ('EXTERNAL', 'external', 'EXOGENOUS')]:
        for n, line in enumerate(d[field], 1):
            key = cls[0] + str(n)
            link = links.get(key, {})
            ids = link.get('lean')
            require(isinstance(line, str) and line.strip() and set(link) == {'lean', 'note'}
                    and isinstance(ids, list) and all(k in declared for k in ids),
                    f'ASSUMPTION_BINDING {ed["id"]} {key}')
            formation.prose(link, 'note')
            formation.prose({'statement': line}, 'statement')
            require(not any(re.fullmatch(r'(?:SCOPE|EXTERNAL|S|E)[_ -]?\d+', t.strip(), re.I)
                            for t in (line, link['note'])), 'ASSUMPTION_PLACEHOLDER')
            require(ids or link['note'].strip() != line.strip(), 'SCOPE_WITHOUT_EXPLANATION')
            result.append(dict(id=key, statement=line, lean=ids, scope_note=link['note'],
                               class_id=cls, known_by=time, unit=d['units'], joint_branch='JOINT'))
    require(set(links) == {a['id'] for a in result}, 'ORPHAN_ASSUMPTION')
    return result


def model_path(ed):
    name = ed.get('model', ed.get('family', ed['id'].split('-')[0]))
    require(re.fullmatch('[A-Z][A-Z0-9_-]{0,47}', name), 'MODEL_NAME')
    return P/'models'/f'{name}.lean'


def materialize(ed, ob, anchors, policy, previous, formation_digest=None):
    key = ed['id']
    fam = ed.get('family', key.split('-')[0])
    d, goal = ed['domain'], ed['goal']
    prefix, root = d['name'] + '.', ed.get('root', 'ROOT-' + fam)
    code = model_path(ed).read_text()
    env = lean_deps.environment(ed.get('lean_profile'), ed.get('lean_imports'))
    lean_deps.model_imports(code, env)
    no_holes(code)
    declared = declarations(code)
    target, entry = prefix + ed['target'], ed.get('entry', prefix + 'admissible')
    neg = ed.get('negation', prefix + 'failure')
    missing = {target, entry, neg, prefix + 'step'} - declared
    require(not missing, f'UNBOUND {key} {missing}')
    final = 'Task.prove' if goal == 'PROVE' else 'Task.refute'
    require(goal in ('PROVE', 'REFUTE') and ob['admit'].get('Task.admit') == entry
            and ob['final'].get(final) == (target if goal == 'PROVE' else '¬ ' + target)
            and set(ob['admit']).isdisjoint(ob['final'])
            and not set(ob['admit'].values()).intersection(ob['final'].values())
            and all(re.fullmatch(r"Task\.[a-zA-Z_][a-zA-Z_0-9']*", n)
                    for n in (*ob['admit'], *ob['final']))
            and not {'Task.prove', 'Task.refute'}.intersection(ob['admit'])
            and {'Task.prove', 'Task.refute'}.intersection(ob['final']) == {final},
            'OBLIGATION_POLARITY ' + key)
    refs = [anchors[i] for i in d['anchors']]
    a = refs[0]
    primary = dict(source_id=a['id'], uri=a['url'], version=d['versions'], locator=a['locator'],
                   raw_sha256=a['raw_sha256'], kind=ed.get('anchor_kind', 'CODE'))
    model, source = h(code.encode()), h(refs)
    ass = assumptions(ed, declared)
    actor, asset, event, horizon, comparator, unit = d['endpoint']
    endpoint = dict(actor=actor, asset=asset, event=event, horizon=horizon, comparator=comparator,
                    unit=unit, usability=ed.get('usability', 'LEDGER_ONLY'),
                    minimum_effect=ed.get('minimum_effect', '1'))
    spec = dict(schema='claim/2', claim=key+'@'+str(ed.get('version', 1)), root=root,
                previous=previous, origin='REVISION' if previous else 'SOURCE',
                decision=ed['question'], economic_endpoint=endpoint,
                primary_anchor=primary, sources_digest=source, model_digest=model, domain_digest=h(d),
                typed_ir_digest=h([ob, d['observations']]), quantifier_digest=h(d['quantifiers']),
                visibility_digest=h([d['roles'], d['controls'], d.get('legal_actions')]),
                unit_clock_digest=h(d['units']), step=prefix+'step', entry=entry,
                target=target, negation=neg, kind=ed.get('kind', 'FORALL'), assumptions=ass,
                critical_branches=ed.get('critical_branches', ['JOINT', 'NORMAL', 'BOUNDARY', 'CONTROL']),
                joint_witnesses=['Task.admit'], observation_digest=h(d['observations']),
                transfer='UNRELATED', transfer_cert=None, deployment_attestation=None,
                cost_ledger_digest=h([d['risk'], endpoint]), payoff_bridge_digest=h([ed['summary'], ed['next']]),
                budget=dict(root=root, cap_tokens=120000, cap_cpu_s=21600, wall_s=32400,
                            deadline=ed.get('deadline', '2027-01-15T00:00:00Z'), policy_digest=h(policy)))
    if env['packages']:
        spec.update(lean_profile=env['profile'], lean_lock=h(env))
    if 'lean_imports' in ed:
        spec['lean_imports'] = ed['lean_imports']
    require(formation_digest and re.fullmatch('[a-f0-9]{64}', formation_digest), 'FORMATION_DIGEST')
    spec['formation_digest'] = formation_digest
    check('claim', spec)
    route = dict(schema='route/2', id='DIRECT-'+key, parent=spec['claim'], parent_digest=h(spec),
                 mode='DIRECT', edges=[], compose=None, coverage=None, obligation_digest=h(ob),
                 rank_before=[len(d['quantifiers']), 2, len(d['controls']), len(d['observations'])],
                 rank_worst_after=None, gain_artifact=None, scope_digest=h(d))
    plan = build(key, ob)
    if plan:
        require(plan['summary']['target'] == final, 'PLAN_DIRECTION')
        route.update(plan['updates'])
    check('route', route)
    row = dict(id=key, root=root, family=fam, live=True, title=ed['title'], question=ed['question'],
               anchor=d['versions'], scope=d['scope'], receiptScope='MODEL', goal=goal,
               priority=ed['priority'], keywords=ed['keywords'], spec_digest=h(encoded(spec)),
               semantic=h([model, target, goal, d, ass]), premises=h(ass),
               core=h([source, model, d, ob, policy, spec.get('lean_lock')]), source=source,
               tokens=120000, cpu=21600, summary=ed['summary'],
               digest=dict(name=ed['headline'], next=ed['next']), parent=ed.get('parent'),
               relation=ed.get('relation'), requires=ed.get('requires'), certificate=final)
    if plan:
        row.update(decomposition=plan['summary'], route_digest=h(route))
    if env['packages']:
        row['lean_lock'] = spec['lean_lock']
    for field in ('model', 'formalizes', 'lead_digest', 'engine', 'coverage'):
        if field in ed:
            row[field] = ed[field]
    row['formation_digest'] = formation_digest
    return row, {f'bindings/{key}.json': d, f'routes/{key}.json': route, f'spec/{key}.json': spec}


def catalog(*, preview=False):
    editions = {}
    for path in sorted((P/'editions').glob('*.json')):
        ed = load(path)
        require(ed['id'] == path.stem and re.fullmatch('[A-Z][A-Z0-9_-]{1,47}', path.stem), 'EDITION_ID')
        editions[path.stem] = ed
    ob, policy = load(P/'obligations.json'), load(P/'policy.json')
    sources = load(P/'sources.json')
    require(isinstance(sources, list), 'SOURCE_LIST')
    anchors = {s['id']: s for s in sources}
    require(len(anchors) == len(sources), 'DUPLICATE_ANCHOR')
    require({a for e in editions.values() for a in e['domain']['anchors']} == set(anchors), 'ANCHOR_SET')
    require(isinstance(ob, dict) and set(ob) == set(editions), 'OBLIGATION_SET')
    require({p.stem for p in (P/'plans').glob('*.json')} <= set(editions), 'ORPHAN_PLAN')
    require(set((P/'models').glob('*.lean')) == {model_path(e) for e in editions.values()}, 'MODEL_SET')
    cards = P.parent/'ops'/'research'/'cards'
    require({p.stem for p in cards.glob('*.md')} <= set(editions), 'ORPHAN_CARD')
    approvals = formation.validate_catalog(P, list(editions.values()))
    require(set(approvals) == set(editions) ==
            {p.stem for p in (cards.parent/'approvals').glob('*.json')}, 'FORMATION_APPROVAL_SET')
    rows, outputs = [], {}
    for key, ed in editions.items():
        previous = None
        if ed.get('parent'):
            parent = editions[ed['parent']]
            require(parent.get('root', 'ROOT-'+parent.get('family', parent['id'].split('-')[0]))
                    == ed.get('root', 'ROOT-'+ed.get('family', key.split('-')[0]))
                    and ed.get('requires') in ('PROVED','REFUTED') and ed.get('relation'), 'INVALID_PARENT')
            previous = parent['id'] + '@' + str(parent.get('version', 1))
        receipt = approvals[key]
        row, artifacts = materialize(ed, ob[key], anchors, policy, previous,
                                     receipt['payload']['formation_digest'])
        require(h(row) == receipt['payload']['row_digest'], 'FORMATION_ROW_DRIFT')
        row['approval'] = receipt
        outputs.update(artifacts)
        rows.append(row)
    values = load(P/'value.json')
    pins = {r['id']: r['spec_digest'] for r in rows}
    if preview:
        print(json.dumps(pins, indent=2))
        return {}
    require(isinstance(values, list) and len(values) == len(rows) and {v['claim']: v['spec_digest'] for v in values} == pins,
            'REVIEW_THIS_EDITION')
    require(all(v['grade'] == 'KEEP' and all(v[k].strip() for k in ('group','question','reason'))
                for v in values), 'INACTIVE_VALUE')
    outputs['index.json'] = dict(repo=policy['repository'], jobs=['BUILD'], claims=rows, assessments=values)
    check('index', outputs['index.json'])
    for folder in ('spec','bindings','routes'):
        require(all(str(f.relative_to(P)) in outputs for f in (P/folder).glob('*.json')), 'ORPHAN_'+folder)
    files = {P/name: encoded(data) for name, data in outputs.items()}
    for doc, title in (('FRONT', '活跃研究目录'), ('RELEVANCE', '独立研究价值')):
        lines = ['# ' + title, '']
        if not rows:
            lines.append('当前有 0 道活跃命题。目录已就绪，等待人类立项。')
        else:
            reasons = {v['claim']: v['reason'] for v in values}
            for r in rows:
                key = r['id']
                label = r['title'] + ' · ' + r['goal'] if doc == 'FRONT' else reasons[key]
                lines.append(f'- [{key}](cards/{key}.formation.json)　{label}')
        lines.extend(['', '新题须完成[命题形成与签收](../FORMATION.md)。'])
        files[cards.parent/(doc+'.md')] = ('\n'.join(lines)+'\n').encode()
    return files


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--check', action='store_true', help='fail on any difference, never write')
    ap.add_argument('--print-digests', action='store_true', help='preview validated spec pins without writing')
    args = ap.parse_args()
    outputs = catalog(preview=args.print_digests)
    for path, data in outputs.items():
        if not path.exists() or path.read_bytes() != data:
            require(not args.check, 'STALE_CATALOG ' + path.name)
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_name(path.name + '.tmp')
            tmp.write_bytes(data)
            tmp.replace(path)
    if outputs:
        print('catalog verified' if args.check else 'catalog frozen', len(load(P/'index.json')['claims']), 'nodes')


if __name__ == '__main__':
    main()
