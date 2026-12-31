"""Materialise the frozen research catalog. Never evaluates a Lean model or a reference."""
import json, hashlib, pathlib, copy
from jsonschema import Draft202012Validator,FormatChecker
P=pathlib.Path(__file__).resolve().parents[1]/'control'
import sys
sys.path.insert(0,str(P))
from composition import build
import lean_deps
def read(p):return json.loads((P/p).read_bytes())
def h(obj):return hashlib.sha256(obj if isinstance(obj,bytes) else json.dumps(obj,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()).hexdigest()
def dump(p,x):
 data=(json.dumps(x,ensure_ascii=False,indent=2)+'\n').encode(); (P/p).parent.mkdir(exist_ok=True,parents=True);(P/p).write_bytes(data);return h(data)
def check(t,x):Draft202012Validator(read('schemas/'+t+'.schema.json'),format_checker=FormatChecker()).validate(x)
specs=read('domains.json');ob=read('obligations.json');policy=read('policy.json')
anchors={a['id']:a for a in read('sources.json')}
items=[]
def add(id,title,q,short,summary,nxt,goal,target,priority,keywords,parent=None,edition=None):
 ext=edition or {}
 fam=ext.get('family',id.split('-')[0]);modelkey=ext.get('model',fam)
 d=copy.deepcopy(ext['domain'] if ext else specs[fam]);name=d['name']
 root=ext.get('root','ROOT-'+fam)
 if id=='ST-GUAR':
  d['quantifiers']=['forall order','forall first time','forall second time','both endpoints tight']
  d['scope_conditions'].append('both orders, third party can trigger either transaction')
 if id=='ST-MULT':
  d['quantifiers']=['conditional on proven bounds','forall legal paths and net cost d','forall executable quantities and prices']
  d['external']+=['initial capital 100; loss >= 2','whole reward tokens executed by deadline, price scaled by 10000']
  d['endpoint']=['LP-A','Settlement','NecessaryPrice','t4320s','Tenfold','oneTenThousandth']
 a=anchors[d['anchors'][0]]
 primary=dict(source_id=a['id'],uri=a['url'],version=d['versions'],locator=a['locator'],raw_sha256=a['raw_sha256'],kind=ext.get('anchor_kind','CODE'))
 source=h([anchors[i] for i in d['anchors']])
 model_bytes=(P/'models'/f'{modelkey}.lean').read_bytes()
 model=h(model_bytes)
 env=lean_deps.environment(ext.get('lean_profile'))
 lean_deps.model_imports(model_bytes.decode(),env)
 f=d['endpoint'];assumptions=[]
 for k,lines,when in [('SCOPE',d['scope_conditions'],'INIT'),('EXTERNAL',d['external'],'EXOGENOUS')]:
  for n,line in enumerate(lines):
   assumptions.append(dict(id=k[0]+str(n+1),predicate=name+'.'+k+str(n+1),class_id=k,known_by=when,unit=d['units'],joint_branch='JOINT'))
 cl=dict(schema='claim/2',claim=id+'@1',root=root,previous=parent+'@1' if parent else None,origin='REVISION' if parent else 'SOURCE',decision=q,
   economic_endpoint=dict(actor=f[0],asset=f[1],event=f[2],usability='LEDGER_ONLY',horizon=f[3],comparator=f[4],minimum_effect='1',unit=f[5]),
   primary_anchor=primary,sources_digest=source,model_digest=model,domain_digest=h(d),typed_ir_digest=h([ob[id],d['observations']]),quantifier_digest=h(d['quantifiers']),
   visibility_digest=h([d['roles'],d['controls']]),unit_clock_digest=h(d['units']),step=name+'.step',entry=ext.get('entry',name+'.admissible'),target=name+'.'+target,negation=ext.get('negation',name+'.failure' if goal=='REFUTE' else 'Task.negation'),kind=ext.get('kind','FORALL'),
   assumptions=assumptions,critical_branches=['JOINT','NORMAL','BOUNDARY','SEQUENCE','REVERT' if fam in ['ST','LQ','YRD','CT','VEST','RP','ROLL','CJX','VE','SR','DVS'] else 'CONTROL'],joint_witnesses=['Task.admit'],observation_digest=h(d['observations']),
   transfer='UNRELATED',transfer_cert=None,deployment_attestation=None,cost_ledger_digest=h([d['risk'],f]),payoff_bridge_digest=h([summary,nxt]),
   budget=dict(root=root,cap_tokens=120000,cap_cpu_s=21600,wall_s=32400,deadline='2027-01-15T00:00:00Z',policy_digest=h(policy)))
 if fam=='CJX':cl['economic_endpoint']['usability']='DISPOSABLE'
 if env['packages']:cl.update(lean_profile=env['profile'],lean_lock=h(env))
 check('claim',cl)
 core=h([source,model,d,ob[id],policy]+([cl['lean_lock']] if env['packages'] else []))
 semantic=h([model,cl['target'],d['quantifiers'],d['external'],d['scope_conditions'],d['endpoint']])
 route=dict(schema='route/2',id='DIRECT-'+id,parent=cl['claim'],parent_digest=h(cl),mode='DIRECT',edges=[],compose=None,coverage=None,obligation_digest=h(ob[id]),rank_before=[len(d['quantifiers']),2,len(d['controls']),len(d['observations'])],rank_worst_after=None,gain_artifact=None,scope_digest=h(d))
 plan=build(id,ob[id])
 if plan:route.update(plan['updates'])
 check('route',route)
 dump('routes/'+id+'.json',route)
 dump('bindings/'+id+'.json',d)
 s=dump('spec/'+id+'.json',cl)
 items.append(dict(id=id,root=root,family=fam,live=True,title=title,question=q,anchor=d['versions'],scope=d['scope'],receiptScope='REFERENCE',goal=goal,priority=priority,keywords=keywords,
  spec_digest=s,semantic=semantic,premises=h(assumptions),core=core,source=source,tokens=120000,cpu=21600,
  summary=summary,digest=dict(name=short,next=nxt),parent=parent,relation='REVISION' if id=='ST-GUAR' else 'CONDITIONAL' if parent else None,requires='PROVED' if id=='ST-MULT' else 'REFUTED' if parent else None,certificate='Task.prove' if parent else 'Task.failureIff'))
 if plan:items[-1].update(decomposition=plan['summary'],route_digest=h(route))
 if env['packages']:items[-1]['lean_lock']=cl['lean_lock']
 if edition:
  items[-1].update({k:ext[k] for k in ['model','formalizes','lead_digest','relation','requires','certificate','engine','coverage'] if k in ext})
  if goal=='PROVE':items[-1]['certificate']='Task.prove'
  elif parent:items[-1]['certificate']='Task.refute'
add('ST','奖励结算次序','固定流动性下，延期结算相对准点的差额能否同时出现严格正值和负值？','别人何时退出，会改变延期收益的方向','A 准点记账 24。B 分别在第 48 和 72 分钟先退出时，A 在第 72 分钟记账 21 或 28。到期后第三方也能触发解除。','求两种结算顺序在整个窗口内共同保证的奖励下限。','REFUTE','noFlip',100,['激励','退出','奖励','质押'])
add('ST-GUAR','两种顺序的奖励边界','双方在第 2880 至 4320 秒内依次解除，A 能否保证至少 21 且最多 28？','两种顺序共享的紧界','给定活跃量与时间窗，A 在两种顺序中的记账奖励都落在 21 至 28，两个边界均可达到。','把可售数量、延迟成本与目标倍数放进同一条件。','PROVE','bounds',97,['保底','结算'],'ST')
add('ST-MULT','十倍目标的必要价格','本金 100，其他净损失至少 2，在可售数不超过奖励的条件下，十倍终值要求什么执行价？','数量上限排除部分十倍情景','价格按万分之一计。达标要求 28p ≥ 9020000，可售数至多 21 时要求 21p ≥ 9020000。价格、深度与资本可达性仍是外部条件。','检查取得仓位的资本以及截止前可执行的退出深度。','PROVE','tenfold',96,['倍','价格'],'ST-GUAR')
add('LQ','清算损失的跳变','初始健康度相同，第一次最大清算、第二次最小整美元恢复时，罚金随本金单调不减吗？','最低剩余债务会逆转损失排序','本金 2800 与 3360 对应罚金 224 与 182.40。前者必须清债，后者可剩余 1080。结论限定为两次操作及指定精度。','缩窄剩余余额门槛附近的资本区间。','REFUTE','monotoneLoss',94,['清算','债务','抵押'])
add('PF','资金费路径依赖','价格路径与首尾费率都相同的两天，固定空头的资金费是否相同？','费率回零仍有净资金费','两天市场偏斜交换顺序，空头的资金费分量从收入 6.30 变为支出 6.30 sUSD，终点费率均为零。','从速度上限推导资金费准备金边界。','REFUTE','endpoints',93,['资金费','永续','套保'])
add('RT','固定成本与路由容量','两条腿都有成本，整笔强制成交多卖一个单位，最大净收款一定不下降吗？','多卖一个单位反而少收 4','强制成交量 350 与 351 的最优净额分别为 340 和 336。第二条腿报价、上限与启用费用是合成条件。','放宽整笔成交要求，验证旧分配何时重新可行。','REFUTE','monotone',92,['路由','成交','AMM'])
for id,title,question,anchor,priority in [('BA','批量竞价的分配差异','方向总分改善能否保证原订单不受损？','BA03',80),('WQ','可领额度与偿付期限','相同总份额和申请量能否保证限期足额到账？','WQ03',79),('LP','手续费的联合上界','两种手续费各自的最大值能否由同一条路径实现？','LP02',78)]:
 a=anchors[anchor];d={'id':id,'question':question,'source':a,'vectors':read('vectors.json')[id],'scope':'入池待准入','checks':['联合可达','协议执行','实际受益人','成本归属']}
 spec=dump('spec/'+id+'.json',d)
 items.append(dict(id=id,root='ROOT-'+id,family=id,live=False,title=title,question=question,priority=priority,scope='待形式化',anchor=a['locator'][:65],keywords=[],spec_digest=spec,semantic=h(d),tokens=120000,cpu=21600,parent=None))
for manifest in sorted((P/'editions').glob('*.json')):
 x=json.loads(manifest.read_bytes())
 assert x['id']==manifest.stem and not any(v['id']==x['id'] for v in items)
 add(x['id'],x['title'],x['question'],x['headline'],x['summary'],x['next'],x['goal'],x['target'],x['priority'],x['keywords'],x.get('parent'),x)
assessments=read('value.json')
live={a['id']:a['spec_digest'] for a in items if a['live']}
assert len(live)==len(assessments) and live=={a['claim']:a['spec_digest'] for a in assessments},'REVIEW_THIS_EDITION'
assert all(a['grade'] in ('KEEP','MERGE','REDESIGN','DROP') and all(a[k].strip() for k in ('group','question','reason')) for a in assessments)
dump('index.json',dict(repo=policy['repository'],jobs=['BUILD'],claims=items,assessments=assessments))
print('catalog frozen',len(items),'nodes')
