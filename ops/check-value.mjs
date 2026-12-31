/** Public catalog and synthetic in-memory metadata only. No Worker, jobs or network. */
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {synthesizeStrategy} from '../registry/strategy.mjs'
import {DatabaseSync} from 'node:sqlite'
import test from 'node:test'
import {valueGate,VALUE_REPLAY_SQL} from '../registry/value.mjs'
import {interpretDirection,rankDirections,rankDirectionsD1} from '../registry/directions.mjs'

const read=path=>readFileSync(new URL(path,import.meta.url),'utf8')
const catalog=JSON.parse(read('../control/index.json'))
// Synthetic cases exercise all four grades without reintroducing retired
// editions or relying on a particular order of the production catalog.
const frozen={claims:['DEMO','DEMO-A','DEMO-B','DEMO-C','INACTIVE'].map((id,i)=>({
  id,root:'ROOT-DEMO',family:'DEMO',live:i!==4,priority:100-i,
  spec_digest:String(i).repeat(64),semantic:String(i+1).repeat(64),
  parent:i===1?'DEMO':null,requires:i===1?'REFUTED':null,relation:i===1?'REVISION':null,
  goal:i===1?'PROVE':'REFUTE',scope:'synthetic',question:'同一时间与计价单位下，能否收回投入？',
  formation_digest:String(5+i).repeat(64),formation:{record:{schema:'formation/2',claim:id,contribution:'COVERAGE'}}
}))}
const live=frozen.claims.filter(c=>c.live)
const claim=id=>frozen.claims.find(c=>c.id===id)
const grade={DEMO:'DROP','DEMO-A':'KEEP','DEMO-B':'REDESIGN','DEMO-C':'MERGE'}
const baseline='a'.repeat(40)
const wrong='b'.repeat(64)
// The Worker looks up these bindings independently in D1.
const trusted=new Map(live.filter(c=>grade[c.id]==='KEEP').map(c=>[c.id,
  {spec_digest:c.spec_digest,formation_digest:c.formation_digest}]))
const gated=p=>valueGate(p,trusted)
function policy(){
  const assessments=live.map(c=>({
    claim:c.id,spec_digest:c.spec_digest,grade:grade[c.id]??'KEEP',
    reason:grade[c.id]==='KEEP'?'受保护的机器形成证据已通过核验（COVERAGE）。':'仅用于检查展示字段。',
    question:c.question,group:c.root
  })).reverse()
  return {...structuredClone(frozen),assessments}
}
const ids=gate=>gate.ranking.claims.map(c=>c.id)

test('missing assessments fail closed, including an empty catalog or a legacy edition',()=>{
  const gate=valueGate(JSON.stringify(frozen))
  assert.equal(gate.mode,'INVALID')
  assert.equal(valueGate({claims:[]}).mode,'INVALID')
  assert.deepEqual(gate.assessments,[])
  assert.deepEqual(ids(gate),[])
  for(const c of frozen.claims)assert.equal(gate.canStart(c.id,c.spec_digest),false)
  for(const id of ['INACTIVE','NOT-SUBMITTED']){
    assert.equal(gate.canStart(id,wrong),false)
    assert.ok(!ids(gate).includes(id))
  }
})

test('only the independently bound specification and evidence can yield KEEP',()=>{
  const p=policy(),kept=()=>p.assessments.find(r=>r.grade==='KEEP')
  assert.equal(valueGate(p).mode,'INVALID')
  const [id,binding]=trusted.entries().next().value
  for(const k of ['spec_digest','formation_digest']){
    assert.equal(valueGate(p,new Map([[id,{...binding,[k]:wrong}]])).mode,'INVALID')
  }
  for(const k of ['group','reason','question','grade']){
    const original=kept()
    const saved=original[k]
    original[k]=k==='grade'?'DROP':'candidate override'
    assert.equal(gated(p).mode,'INVALID')
    original[k]=saved
  }
  p.assessments.find(r=>r.grade==='DROP').grade='KEEP'
  assert.equal(gated(p).mode,'INVALID')
})

test('one exact public row per live edition, stable order and immutable decisions per specification',()=>{
  const p=policy(),saved=structuredClone(p),gate=gated(p)
  assert.equal(gate.mode,'ACTIVE')
  assert.deepEqual(gate.assessments,p.assessments)
  assert.deepEqual(p,saved)
  assert.deepEqual(Object.keys(gate.assessments[0]),['claim','spec_digest','grade','reason','question','group'])
  for(const c of live){
    const kept=(grade[c.id]??'KEEP')==='KEEP'
    assert.equal(gate.canStart(c.id,c.spec_digest),kept)
    assert.equal(gate.canStart(c.id,wrong),false)
    assert.equal(ids(gate).includes(c.id),kept)
  }
  assert.equal(gate.canStart('DEMO',claim('DEMO-A').spec_digest),false)
  const st=p.assessments.find(r=>r.claim==='DEMO')
  st.grade='KEEP'
  st.reason='changed after validation'
  p.claims.find(c=>c.id==='DEMO-A').spec_digest=wrong
  assert.equal(gate.canStart('DEMO',st.spec_digest),false)
  assert.deepEqual(gate.assessments,saved.assessments)
  assert.throws(()=>gate.assessments[0].grade='DROP',TypeError)
  assert.throws(()=>gate.ranking.claims.pop(),TypeError)
  assert.equal(saved.claims.find(c=>c.id==='DEMO').live,true)
})

test('invalid annotations block all new work, never publish an incomplete assessment list',()=>{
  const extra={...policy().assessments[0],claim:'UNSUBMITTED'}
  const invalid=[
    p=>p.assessments.pop(),
    p=>p.assessments.push(extra),
    p=>p.assessments[0]=extra,
    p=>p.assessments[1]=p.assessments[0],
    p=>Object.assign(p.assessments[0],{claim:'INACTIVE',spec_digest:claim('INACTIVE').spec_digest}),
    p=>Object.assign(p.assessments[0],{claim:'NOT-SUBMITTED',spec_digest:wrong}),
    p=>p.assessments[0].spec_digest=wrong,
    p=>p.assessments[0].grade='keep',
    p=>p.assessments[0].grade='ALLOW',
    p=>p.assessments[0].reason='  ',
    p=>p.assessments[0].question=null,
    p=>p.assessments[0].group=[],
    p=>delete p.assessments[0].group,
    p=>p.assessments[0].private_note='do not publish',
    p=>p.assessments[0]=null,
    p=>p.claims.push(p.claims[0]),
    p=>p.claims[0].live=1,
    p=>p.claims[0].spec_digest=p.assessments.at(-1).spec_digest='invalid',
    ...[undefined,null,[],false,{},''].map(x=>p=>p.assessments=x)
  ]
  for(const change of invalid){
    const p=policy()
    change(p)
    const gate=gated(p)
    assert.equal(gate.mode,'INVALID',String(change))
    assert.deepEqual(gate.assessments,[])
    assert.deepEqual(ids(gate),[])
    for(const c of live)assert.equal(gate.canStart(c.id,c.spec_digest),false)
  }
  for(const bad of [null,'{','null',false,{},[]])assert.equal(valueGate(bad).mode,'INVALID')
  assert.equal(valueGate({claims:frozen.claims.filter(c=>!c.live),assessments:[]}).mode,'ACTIVE')
})

test('a blocked historical parent can support a KEEP child but notes cannot re-enable the parent',()=>{
  const p=policy(),gate=gated(p)
  const eligible=live.map(c=>({claim:c.id,phase:c.goal,parent:c.parent??null,
    relation:c.relation,parent_outcome:c.requires,root:c.root,rank:c.priority}))
  const note=interpretDirection('优先 DEMO-A',gate.ranking)
  assert.equal(note.weights['ROOT-DEMO'],12000)
  const rows=[{id:'d',ordinal:1,weight:JSON.stringify(note),status:'RECORDED',until_wave:2}]
  const ranked=rankDirections(eligible,rows,2,gate.ranking)
  assert.equal(ranked.find(r=>r.claim==='DEMO-A').weight_bps,12000)
  for(const id of ['DEMO','DEMO-B','DEMO-C'])assert.ok(!ranked.some(x=>x.claim===id))
  assert.deepEqual(ranked.map(r=>r.claim).sort(),ids(gate).sort())
  const child=eligible.find(v=>v.claim==='DEMO-A')
  assert.deepEqual(rankDirections([{...child,parent_outcome:'PROVED'}],rows,2,gate.ranking),[])
  assert.deepEqual(gated(p).assessments,p.assessments)
})

test('direction previews and an already active interval both use the filtered projection',async t=>{
  const sql=new DatabaseSync(':memory:')
  t.after(()=>sql.close())
  sql.exec(`
    CREATE TABLE control(id INTEGER PRIMARY KEY,current_sha TEXT,phase INTEGER,wave INTEGER);
    CREATE TABLE subjects(id TEXT,state TEXT,variant TEXT,phase TEXT,attempt INTEGER,baseline TEXT);
    CREATE TABLE directives(id TEXT,status TEXT,until_wave INTEGER,weight TEXT);
    CREATE TABLE direction_waves(task TEXT,kind TEXT,detail TEXT);
  `)
  sql.prepare('INSERT INTO control VALUES(1,?,2,1)').run(baseline)
  const db={prepare:q=>({bind:(...args)=>({all:async()=>({results:sql.prepare(q).all(...args)})})})}
  const gate=gated(policy())
  const candidates=live.map(c=>({claim:c.id,root:c.root,phase:'ADMIT',rank:c.priority}))
  const preview=()=>rankDirectionsD1(db,{...sql.prepare('SELECT * FROM control').get(),policy:gate.ranking},candidates)
  const first=await preview()
  assert.deepEqual(first.ranked.map(x=>x.claim).sort(),ids(gate).sort())
  sql.exec('UPDATE control SET wave=2')
  sql.prepare("INSERT INTO subjects VALUES('task','RUNNING','NORMAL','ADMIT',1,?)").run(baseline)
  sql.prepare("INSERT INTO direction_waves VALUES('task','DIRECTION_WAVE',?)").run(JSON.stringify({...first.plan,key:wrong}))
  const active=await preview()
  assert.equal(active.active,true)
  assert.deepEqual(active.ranked,first.ranked)
  assert.deepEqual(active.plan.members,first.plan.members)
})

function replayDB(t,id) {
  const db=new DatabaseSync(':memory:')
  t.after(()=>db.close())
  db.exec(`
    CREATE TABLE baselines(sha TEXT PRIMARY KEY,policy TEXT);
    CREATE TABLE claims(id TEXT PRIMARY KEY,spec_digest TEXT,root TEXT,semantic TEXT,stage TEXT,result_id TEXT);
    CREATE TABLE subjects(id TEXT PRIMARY KEY,claim TEXT,root TEXT,semantic TEXT,baseline TEXT,
      state TEXT,job_state TEXT,variant TEXT,code TEXT,phase TEXT);
    CREATE TABLE results(id TEXT PRIMARY KEY,claim TEXT,semantic TEXT,task TEXT,scope TEXT,active INTEGER,polarity TEXT);
    CREATE TABLE guards(id TEXT PRIMARY KEY,ok INTEGER NOT NULL CHECK(ok=1));
  `)
  const c=claim(id),kind=c.goal==='PROVE'?'PROVED':'REFUTED'
  db.prepare('INSERT INTO baselines VALUES (?,?)').run(baseline,JSON.stringify(frozen))
  db.prepare("INSERT INTO claims VALUES(?,?,?,?,?,'result')").run(id,c.spec_digest,c.root,c.semantic,kind)
  db.prepare("INSERT INTO subjects VALUES('task',?,?,?,?,'CERTIFIED','ALL_GREEN','NORMAL',?,?)")
    .run(id,c.root,c.semantic,baseline,kind,c.goal)
  db.prepare("INSERT INTO results VALUES('result',?,?,'task',?,1,?)").run(id,c.semantic,c.scope,kind)
  const check=db.prepare('SELECT '+VALUE_REPLAY_SQL+' AS allowed')
  const replay=(edition=id,digest=c.spec_digest,result='result')=>check.get(edition,digest,result).allowed===1
  const guard=db.prepare("INSERT INTO guards VALUES(?,CASE WHEN ("+VALUE_REPLAY_SQL+") THEN 1 ELSE 0 END)")
  return {db,c,replay,guard}
}

test('a pinned active certificate retains replay access at every grade and routine work remains KEEP-only',t=>{
  const gate=gated(policy())
  for(const id of ['DEMO','DEMO-A','DEMO-B','DEMO-C']){
    const {db,c,replay,guard}=replayDB(t,id)
    assert.equal(gate.canStart(c.id,c.spec_digest),grade[id]==='KEEP')
    assert.equal(replay(),true)
    assert.equal(replay(c.id,wrong),false)
    assert.equal(replay('OTHER'),false)
    assert.equal(replay(c.id,c.spec_digest,'other-result'),false)
    guard.run('allowed',c.id,c.spec_digest,'result')
    db.exec('UPDATE results SET active=0')
    assert.throws(()=>guard.run('stale',c.id,c.spec_digest,'result'),/CHECK constraint/)
    assert.equal(db.prepare('SELECT count(*) n FROM guards').get().n,1)
  }
})

test('admission, replay, conflict, stale policy and unrelated results cannot supply a replay exception',t=>{
  const {db,replay}=replayDB(t,'DEMO')
  for(const mutation of [
    "UPDATE results SET active=0",
    "UPDATE results SET polarity='ADMITTED'",
    "UPDATE results SET polarity='REPLAYED'",
    "UPDATE claims SET stage='CONFLICT'",
    "UPDATE claims SET result_id='other'",
    "UPDATE claims SET spec_digest='other'",
    "UPDATE claims SET semantic='other'",
    "UPDATE subjects SET phase='REPLAY'",
    "UPDATE subjects SET code='PROVED'",
    "UPDATE subjects SET variant='TAMPER'",
    "UPDATE subjects SET job_state='FAILED'",
    "UPDATE subjects SET state='PENDING'",
    "UPDATE subjects SET baseline='other'",
    "UPDATE subjects SET root='other'",
    "UPDATE results SET claim='other'",
    "UPDATE results SET scope='other'",
    "UPDATE baselines SET policy=json_set(policy,'$.claims[0].spec_digest','other')",
    "UPDATE baselines SET policy=json_set(policy,'$.claims[0].live',0)",
    'DELETE FROM baselines'
  ]){
    db.exec('BEGIN;'+mutation)
    assert.equal(replay(),false,mutation)
    db.exec('ROLLBACK')
    assert.equal(replay(),true,mutation)
  }
})

test('the current edition covers all live subjects',()=>{
  const x=catalog
  const gate=valueGate(x,new Map(x.claims.map(c=>[c.id,
    {spec_digest:c.spec_digest,formation_digest:c.formation_digest}])))
  assert.equal(gate.mode,'ACTIVE')
  for(const r of x.assessments)assert.equal(gate.canStart(r.claim,r.spec_digest),r.grade==='KEEP')
})

const synthetic={...claim('DEMO'),title:'Example',question:'Q',anchor:'A',source:wrong,
  summary:'result',digest:{name:'sample',next:'next'}}

test('an empty active catalog has no ranks, strategy choices or stale leads',()=>{
  const empty={claims:[],assessments:[]}
  const gate=valueGate(empty)
  assert.equal(gate.mode,'ACTIVE')
  assert.deepEqual(ids(gate),[])
  assert.deepEqual(rankDirections([],[],1,gate.ranking),[])
  const s={phase:2,baseline,asof:1,counts:{conflicts:0},nodes:[],queue:[],budgets:[]}
  const {choices,cards,held,leads}=synthesizeStrategy(s,empty,{baseline})
  assert.deepEqual([choices,cards,held,leads],[[],[],[],[]])
})

test('a newly frozen independent catalog suggests ADMIT only and publishes no conclusions',()=>{
  const roots=[synthetic]
  const s={phase:2,asof:1,baseline,counts:{conflicts:0},
    nodes:roots.map(c=>({...c,stage:'READY',admitted:null,result_id:null})),
    queue:roots.map(c=>({claim:c.id,phase:'ADMIT',state:'QUEUED',rank:c.priority})),
    budgets:[...new Set(roots.map(c=>c.root))].map(root=>({root,no_gain:0,
      token_limit:120000,cpu_limit:21600,tokens_spent:0,token_hold:0,cpu_spent:0,cpu_hold:0}))}
  const current={claims:roots}
  const {choices,cards,held}=synthesizeStrategy(s,current,{baseline})
  assert.deepEqual(choices.map(c=>c.claim).sort(),roots.map(c=>c.id).sort())
  assert.ok(choices.every(c=>c.phase==='ADMIT'))
  assert.deepEqual(cards,[])
  assert.deepEqual(held,[])
  s.nodes[0].spec_digest=wrong
  assert.deepEqual(synthesizeStrategy(s,current,{baseline}).held,[roots[0].id])
})

test('strategy text must match certified evidence and provenance for this edition',()=>{
  const c=synthetic
  const polarity=c.goal==='PROVE'?'PROVED':'REFUTED'
  const id='R'+'1'.repeat(32),admitted='R'+'2'.repeat(32)
  const p={claim:c.id,scope:c.scope,active:1,verified_at:1,spec_digest:c.spec_digest,
    mode:'lake-build',issues:[],variant:'NORMAL',job_state:'ALL_GREEN',log:'4'.repeat(64),
    environment:'2'.repeat(64),state:'CERTIFIED',baseline,parent_result:null}
  const s={phase:2,baseline,counts:{conflicts:0},asof:2,
    nodes:[{...c,stage:polarity,result_id:id,admitted}],
    proofs:[{...p,id:admitted,run:'1',phase:'ADMIT',polarity:'ADMITTED',subject_hash:wrong},
      {...p,id,run:'2',phase:c.goal,prior:wrong,polarity,summary:c.summary}],
    digests:[{id,claim:c.id,kind:polarity,name:c.digest.name,body:c.summary,next_move:c.digest.next}],
    provenance:[{...p,id,run:'2',phase:c.goal,semantic:c.semantic,source:c.source,
      parent:null,relation:null,requires:null,formalizes:null,lead_digest:null}]}
  const synth=()=>synthesizeStrategy(s,{claims:[c]},{baseline})
  assert.equal(synth().cards[0].facts[0].text,c.summary)
  s.digests[0].body='unverified'
  assert.deepEqual(synth().cards,[])
  s.digests[0].body=c.summary
  delete s.provenance
  assert.deepEqual(synth().cards,[])
})
