"""Build the compositional proof in a scope preceding every submitted theorem.

Each route uses original closed obligation types. Every group is sufficient
only together with the others. A failed leaf invalidates this route alone.
"""
import hashlib, json, re
from pathlib import Path
C=Path(__file__).resolve().parent

def digest(v):
    return hashlib.sha256(json.dumps(v,ensure_ascii=False,separators=(',',':'),sort_keys=True).encode()).hexdigest()

def plan(i, *, control=None):
    f=(control or C)/'plans'/(i+'.json')
    return json.loads(f.read_bytes()) if f.is_file() else None

def build(i, ob, *, control=None):
    s=plan(i, control=control)
    if not s:return None
    goals={**ob['admit'],**ob['final']}
    target=s['target']
    groups=s['branches']
    leaves=[k for b in groups for k in b['lemmas']]
    if not (s['claim']==i and target in ('Task.refute','Task.prove') and
            target in ob['final'] and 2<=len(groups)<=4 and
            len(leaves)==len(set(leaves)) and 2<=len(leaves)<=16 and
            all(k in goals and k not in (target,'Task.admit') and
                goals[k]!=goals[target] for k in leaves)):
        raise ValueError('INVALID_COMPOSITION')
    bindings={}; edges=[]; premise=[]; apply=[]; branches=[]
    for j,b in enumerate(groups,1):
        ks=b['lemmas']; name='g'+str(j)
        if not ks or not b['label'].strip():raise ValueError('EMPTY_BRANCH')
        key=f'{i}-G{j}@1'
        typed=[[k,goals[k]] for k in ks]
        edges.append(dict(child=key,child_digest=digest(typed),back='ROUTE_ONLY',certificate=None,uses=[],branch=name))
        branches.append(dict(id=key,label=b['label'],lemmas=ks,back='ROUTE_ONLY'))
        premise.append('('+' ∧ '.join('('+goals[k]+')' for k in ks)+')')
        apply.append(ks[0] if len(ks)==1 else '⟨'+', '.join(ks)+'⟩')
        for l,k in enumerate(ks,1):
            bindings[k]=name if len(ks)==1 else name+'.'+('2.'*(l-1))+('1' if l<len(ks) else '')
            bindings[k]=bindings[k].rstrip('.')
    body=s['body'].rstrip()
    refs=set(re.findall(r'\bTask\.[a-zA-Z_]\w*',body))
    if (refs!=set(leaves) or any(not line.startswith('  ') for line in body.splitlines())
        or re.search(r'(?:sorry|admit|axiom|native_decide|unsafe|theorem|set_option|import|--|/-|#)',body)):
        raise ValueError('INCOMPLETE_COMPOSITION')
    local=re.sub(r'\bTask\.[a-zA-Z_]\w*',lambda m:bindings[m.group(0)],body)
    ty=' → '.join(premise+['('+goals[target]+')'])
    intro='  intro '+' '.join('g'+str(j+1) for j in range(len(groups)))
    before='theorem Task.compose : '+ty+' := by\n'+intro+'\n'+local+'\n'
    after='theorem Task.assembled : '+goals[target]+' := by\n  exact Task.compose '+' '.join(apply)+'\n'
    shown=dict(claim=i,mode='COMPOSE',compose='Task.compose',target=target,branches=branches,basis=s['basis'])
    # First component counts obligations in the largest unresolved group.
    rank=[len(leaves),len(groups),0,0]; worst=[max(len(b['lemmas']) for b in groups),1,0,0]
    if not worst<rank:raise ValueError('NO_DECREASE')
    updates=dict(id='COMPOSE-'+i,mode='COMPOSE',edges=edges,compose='Task.compose',coverage=None,
                 obligation_digest=digest(ob),rank_before=rank,rank_worst_after=worst,gain_artifact=digest(s))
    return dict(summary=shown,updates=updates,before=before,after=after,ty=ty,result=goals[target])

def validate(i,ob,route,a,kernel,phase):
    p=build(i,ob)
    if not p:
        return (route['mode']=='DIRECT' and not route['edges'] and route['compose'] is None
                and route['obligation_digest']==digest(ob) and not a.get('decomposition'))
    expected={'Task.compose'}
    if phase!='ADMIT':
        expected.update(['Task.assembled',p['summary']['target']])
        expected.update(k for b in p['summary']['branches'] for k in b['lemmas'])
    return (all(route[k]==v for k,v in p['updates'].items()) and
            a.get('route_digest')==digest(route) and a['decomposition']==p['summary'] and
            expected<=set(kernel['targets']))
