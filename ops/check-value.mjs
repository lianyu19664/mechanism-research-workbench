/** Public catalog and synthetic in-memory metadata only. No Worker, jobs or network. */
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {DatabaseSync} from 'node:sqlite'
import test from 'node:test'
import {valueGate,VALUE_REPLAY_SQL} from '../registry/value.mjs'
import {interpretDirection,rankDirections,rankDirectionsD1} from '../registry/directions.mjs'

const read=path=>readFileSync(new URL(path,import.meta.url),'utf8')
const frozen=JSON.parse(read('../control/index.json'))
delete frozen.assessments
const live=frozen.claims.filter(c=>c.live)
const claim=id=>frozen.claims.find(c=>c.id===id)
const grade={ST:'DROP','ST-GUAR':'KEEP','ST-MULT':'REDESIGN','ST-CASH':'MERGE'}
const baseline='a'.repeat(40)
const wrong='b'.repeat(64)
function policy(){
  const assessments=live.map(c=>({
    claim:c.id,spec_digest:c.spec_digest,grade:grade[c.id]??'KEEP',
    reason:'仅用于检查展示字段。',question:'同一时间与计价单位下，能否收回投入？',group:c.root
  })).reverse()
  return {...structuredClone(frozen),assessments}
}
const ids=gate=>gate.ranking.claims.map(c=>c.id)

test('absent key preserves legacy editions and never promotes inactive or unsubmitted leads',()=>{
  const gate=valueGate(JSON.stringify(frozen))
  assert.equal(gate.mode,'LEGACY')
  assert.deepEqual(gate.assessments,[])
  assert.deepEqual(ids(gate),live.map(c=>c.id))
  for(const c of frozen.claims)assert.equal(gate.canStart(c.id,c.spec_digest),c.live)
  for(const id of ['ECP','RP-SWEEP','LRC','ROLL','NOT-SUBMITTED']){
    assert.equal(gate.canStart(id,wrong),false)
    assert.ok(!ids(gate).includes(id))
  }
})

test('one exact public row per live edition, stable order and immutable decisions per specification',()=>{
  const p=policy(),saved=structuredClone(p),gate=valueGate(p)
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
  assert.equal(gate.canStart('ST',claim('ST-GUAR').spec_digest),false)
  const st=p.assessments.find(r=>r.claim==='ST')
  st.grade='KEEP'
  st.reason='changed after validation'
  p.claims.find(c=>c.id==='ST-GUAR').spec_digest=wrong
  assert.equal(gate.canStart('ST',st.spec_digest),false)
  assert.deepEqual(gate.assessments,saved.assessments)
  assert.throws(()=>gate.assessments[0].grade='DROP',TypeError)
  assert.throws(()=>gate.ranking.claims.pop(),TypeError)
  assert.equal(saved.claims.find(c=>c.id==='ST').live,true)
})

test('invalid annotations block all new work, never publish an incomplete assessment list',()=>{
  const extra={...policy().assessments[0],claim:'UNSUBMITTED'}
  const invalid=[
    p=>p.assessments.pop(),
    p=>p.assessments.push(extra),
    p=>p.assessments[0]=extra,
    p=>p.assessments[1]=p.assessments[0],
    p=>Object.assign(p.assessments[0],{claim:'BA',spec_digest:claim('BA').spec_digest}),
    p=>Object.assign(p.assessments[0],{claim:'ECP',spec_digest:claim('ECP-PEN').lead_digest}),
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
    const gate=valueGate(p)
    assert.equal(gate.mode,'INVALID',String(change))
    assert.deepEqual(gate.assessments,[])
    assert.deepEqual(ids(gate),[])
    for(const c of live)assert.equal(gate.canStart(c.id,c.spec_digest),false)
  }
  for(const bad of [null,'{','null',false,{},[]])assert.equal(valueGate(bad).mode,'INVALID')
  assert.equal(valueGate({claims:frozen.claims.filter(c=>!c.live),assessments:[]}).mode,'ACTIVE')
})

test('a blocked historical parent can support a KEEP child but notes cannot re-enable the parent',()=>{
  const p=policy(),gate=valueGate(p)
  const eligible=live.map(c=>({claim:c.id,phase:c.goal,parent:c.parent??null,
    relation:c.relation,parent_outcome:c.requires,root:c.root,rank:c.priority}))
  const note=interpretDirection('优先 ST-GUAR',gate.ranking)
  assert.equal(note.weights['ROOT-ST'],12000)
  const rows=[{id:'d',ordinal:1,weight:JSON.stringify(note),status:'RECORDED',until_wave:2}]
  const ranked=rankDirections(eligible,rows,2,gate.ranking)
  assert.equal(ranked.find(r=>r.claim==='ST-GUAR').weight_bps,12000)
  for(const id of ['ST','ST-MULT','ST-CASH'])assert.ok(!ranked.some(x=>x.claim===id))
  assert.deepEqual(ranked.map(r=>r.claim).sort(),ids(gate).sort())
  const child=eligible.find(v=>v.claim==='ST-GUAR')
  assert.deepEqual(rankDirections([{...child,parent_outcome:'PROVED'}],rows,2,gate.ranking),[])
  assert.deepEqual(valueGate(p).assessments,p.assessments)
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
  const gate=valueGate(policy())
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
  const gate=valueGate(policy())
  for(const id of ['ST','ST-GUAR','ST-MULT','ST-CASH']){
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
  const {db,replay}=replayDB(t,'ST')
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
  const x=JSON.parse(read('../control/index.json'))
  const gate=valueGate(x)
  assert.equal(gate.mode,'ACTIVE')
  for(const r of x.assessments)assert.equal(gate.canStart(r.claim,r.spec_digest),r.grade==='KEEP')
})
