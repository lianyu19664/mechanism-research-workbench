/** Exercise the deployed bundle locally with an in-memory D1 adapter and a mock Git tree. */
import assert from 'node:assert/strict'
import {createHash,generateKeyPairSync,sign,timingSafeEqual} from 'node:crypto'
import {readFileSync} from 'node:fs'
import {DatabaseSync} from 'node:sqlite'
import test from 'node:test'
import {bundleWorker} from './bundle-worker.mjs'

crypto.subtle.timingSafeEqual ??= timingSafeEqual
const code=bundleWorker(new URL('../',import.meta.url).pathname)
const {default:worker}=await import('data:text/javascript;base64,'+Buffer.from(code).toString('base64'))
const hash=text=>createHash('sha256').update(text).digest('hex')
const canonical=v=>v===null||typeof v!=='object'?JSON.stringify(v):
  Array.isArray(v)?'['+v.map(canonical).join(',')+']':
  '{'+Object.keys(v).sort().map(k=>JSON.stringify(k)+':'+canonical(v[k])).join(',')+'}'
const sha='a'.repeat(40), repo='lianyu19664/mechanism-research-workbench'

function fixture(t,rounds=[],editCard=()=>{}) {
  const sql=new DatabaseSync(':memory:')
  t.after(()=>sql.close())
  for(const name of ['schema','archives'])
    sql.exec(readFileSync(new URL('../registry/'+name+'.sql',import.meta.url),'utf8'))
  function prepare(q,...args) {
    return {
      bind:(...a)=>prepare(q,...a),
      first:()=>sql.prepare(q).get(...args),
      all:()=>({results:sql.prepare(q).all(...args)})
    }
  }
  const DB={prepare,batch:rows=>{
    sql.exec('BEGIN')
    try{const result=rows.map(row=>row.all()); sql.exec('COMMIT'); return result}
    catch(e){sql.exec('ROLLBACK');throw e}
  }}
  const env={DB,ORIGIN:'https://workbench.invalid',CONTROL:crypto.randomUUID()}
  const policy={repo,jobs:['BUILD'],claims:[],assessments:[]}
  const contents={'control/wb':'wb','lean-toolchain':'toolchain','.github/workflows/verify.yml':'workflow'}
  for(let i=0;i<30;i++)contents['fixture/'+i]='fixture '+i
  if(rounds.length){
    const {privateKey,publicKey}=generateKeyPairSync('ed25519')
    env.WB_REVIEW_PUBLIC_KEY=publicKey.export({type:'spki',format:'der'}).toString('base64')
    const sources=[{id:'source'}],obligations={goal:'example'}
    contents['control/sources.json']=JSON.stringify(sources)
    const impact={system:'Example system',decision:'Select a route',change:'Discard a failing route'}
    const ids=rounds.map((_,i)=>i?'DEMO'+i:'DEMO')
    contents['control/obligations.json']=JSON.stringify(Object.fromEntries(ids.map(id=>[id,obligations])))
    for(const [i,id] of ids.entries()){
      const round=rounds[i]
      const previous_round=round===1?null:hash(canonical(ids.filter((_,j)=>rounds[j]===round-1).map(hash).sort()))
      const card={id,impact,round,previous_round,mechanism:{output:'y'},evidence:{
        finite:{status:'pass',feasible:2,witness:{x:0,y:0},contrast:{x:1,y:1},
          original:{x:1,y:1},sensitivity:{x:1,y:2},
          boundaries:{below:{delta:-1},equal:{delta:0},above:{delta:1}}},
        lean:{slice:'OK',target:'UNKNOWN',premise:'UNKNOWN',inputs:hash(id),print:'def threshold'}}}
      editCard(card)
      const inputs={
        ['control/editions/'+id+'.json']:JSON.stringify({id,domain:{anchors:['source']}}),
        'control/models/DEMO.lean':'import Init','control/toolchain/lean-packages.json':'packages',
        'control/policy.json':'policy','control/toolchain/lakefile.toml':'lakefile','lean-toolchain':'toolchain',
        ['ops/research/cards/'+id+'.formation.json']:JSON.stringify(card)
      }
      Object.assign(contents,inputs)
      contents['control/spec/'+id+'.json']=JSON.stringify({formation_digest:hash(id)})
      const row={id,family:'DEMO',root:'ROOT-'+id,live:true,title:'Title',question:'Q',goal:'PROVE',
        spec_digest:hash(contents['control/spec/'+id+'.json']),semantic:hash('sem'+id),anchor:'source',scope:'here',
        source:hash(canonical(sources)),priority:10,tokens:120000,cpu:21600,formation_digest:hash(id)}
      const payload={schema:'formation/1',claim:row.id,decision:'KEEP',
        formation_digest:row.formation_digest,spec_digest:row.spec_digest,row_digest:hash(canonical(row)),
        obligations_digest:hash(canonical(obligations)),sources_digest:row.source,
        impact,
        files:Object.fromEntries(Object.entries(inputs).map(([path,value])=>[path,hash(value)]))}
      row.approval={payload,signature:sign(null,Buffer.from(canonical(payload)),privateKey).toString('base64')}
      contents['ops/research/approvals/'+id+'.json']=canonical(row.approval)+'\n'
      policy.claims.push(row)
      policy.assessments.push({claim:row.id,spec_digest:row.spec_digest,
        grade:'KEEP',reason:'R',question:'Q',group:'group'})
    }
  }
  const get=async path=>worker.fetch(new Request(env.ORIGIN+path),env)
  const post=(path,x)=>worker.fetch(new Request(env.ORIGIN+path,{method:'POST',body:JSON.stringify(x),
    headers:{'Content-Type':'application/json',Authorization:'Bearer '+env.CONTROL}}),env)
  const install=async (mutate=()=>{})=>{
    contents['control/index.json']=JSON.stringify(policy)
    const files=Object.entries(contents).map(([path,v])=>({path,mode:'100644',oid:hash(path).slice(0,40),digest:hash(v)}))
    const tree=files.map(({path,mode,oid})=>({path,mode,sha:oid,type:'blob'}))
    mutate(files)
    const github=t.mock.method(globalThis,'fetch',async url=>{
      if(url.endsWith('/commits/main'))return Response.json({sha,commit:{tree:{sha}}})
      if(url.endsWith('/git/trees/'+sha+'?recursive=1'))return Response.json({sha,tree,truncated:false})
      const blob=tree.find(f=>url.endsWith('/git/blobs/'+f.sha))
      assert.ok(blob)
      return Response.json({content:Buffer.from(contents[blob.path]).toString('base64')})
    })
    try{return await (await post('/api/install',{sha,files})).json()}
    finally{github.mock.restore()}
  }
  return {sql,env,policy,contents,install,get,post}
}

test('empty install, public archive, ranking and failed dispatch create no tasks',async t=>{
  const {install,get,post,sql}=fixture(t)
  const result=await install()
  assert.equal(result.sha,sha,JSON.stringify(result))
  assert.equal(result.paths,0)
  assert.equal((await get('/')).status,200)
  for(const path of ['/api/state','/api/state?archive=1']){
    const s=await (await get(path)).json()
    assert.equal(s.status,'COMPLETE',JSON.stringify(s))
    assert.deepEqual([s.baseline,s.alignedClaims,s.errors,s.missing],[sha,0,[],[]])
    assert.equal(s.archive.complete,true)
    for(const k of ['nodes','budgets','queue','tracking','catalog','assessments'])assert.deepEqual(s[k],[])
    assert.equal(s.counts.paths,0)
    assert.deepEqual(s.strategy,{cards:[],choices:[],leads:[]})
  }
  assert.deepEqual((await (await post('/api/rank',{})).json()).ranked,[])
  assert.equal((await (await post('/api/dispatch',{claim:'UNKNOWN'})).json()).error,'OUT_OF_SCOPE')
  assert.equal(sql.prepare('SELECT count(*) n FROM subjects').get().n,0)
  sql.exec("INSERT INTO budgets(root,token_limit,cpu_limit) VALUES('orphan',1,1)")
  const bad=await (await get('/api/state')).json()
  assert.equal(bad.status,'INVALID')
  assert.ok(bad.errors.includes('STALE_EMPTY_CATALOG'))
})

test('orphan budget blocks install atomically',async t=>{
  const {sql,install}=fixture(t)
  sql.exec("INSERT INTO budgets(root,token_limit,cpu_limit) VALUES('orphan',1,1)")
  assert.ok((await install()).error)
  assert.equal(sql.prepare('SELECT count(*) n FROM baselines').get().n,0)
})

test('signed edition installs with one pinned root and one ADMIT task',async t=>{
  const {install,get}=fixture(t,[1])
  const result=await install()
  assert.equal(result.sha,sha,JSON.stringify(result))
  const s=await (await get('/api/state?archive=1')).json()
  assert.equal(s.status,'COMPLETE',JSON.stringify(s))
  assert.equal(s.alignedClaims,1)
  assert.equal(s.counts.budgets,1)
  assert.equal(s.counts.nodes,1)
  assert.ok(s.counts.paths>27)
  assert.deepEqual(s.queue,[{claim:'DEMO',state:'QUEUED',rank:10,phase:'ADMIT'}])
})

test('installation rejects missing human sign-off, altered claims or Git blob drift',async t=>{
  const {install,env,policy,contents,sql}=fixture(t,[1])
  const row=policy.claims[0],saved=structuredClone(row),key=env.WB_REVIEW_PUBLIC_KEY
  delete env.WB_REVIEW_PUBLIC_KEY
  assert.equal((await install()).error,'REVIEW_KEY_REQUIRED')
  env.WB_REVIEW_PUBLIC_KEY=key
  delete row.approval
  assert.equal((await install()).error,'REVIEW_REQUIRED')
  row.approval=saved.approval
  row.priority++
  assert.equal((await install()).error,'REVIEW_REQUIRED')
  row.priority--
  row.approval.payload.impact.change='altered'
  assert.equal((await install()).error,'REVIEW_SIGNATURE')
  row.approval.payload.impact.change='Discard a failing route'
  const ob=contents['control/obligations.json'],src=contents['control/sources.json']
  contents['control/obligations.json']=JSON.stringify({DEMO:{goal:'different'}})
  assert.equal((await install()).error,'REVIEW_OBLIGATIONS')
  contents['control/obligations.json']=ob
  contents['control/sources.json']=JSON.stringify([{id:'edited'}])
  assert.equal((await install()).error,'REVIEW_SOURCES')
  contents['control/sources.json']=src
  const path='control/models/DEMO.lean'
  contents[path]='changed'
  assert.equal((await install()).error,'REVIEW_FILE_PIN')
  assert.equal((await install(files=>files.find(f=>f.path===path).digest=hash('import Init'))).error,'REVIEW_FILE_DRIFT')
  assert.equal(sql.prepare('SELECT count(*) n FROM baselines').get().n,0)
})

test('signed cards cannot bypass the global quota or skip a review round',async t=>{
  assert.equal((await fixture(t,[1,1,1]).install()).error,'REVIEW_QUOTA')
  assert.equal((await fixture(t,[1,3]).install()).error,'REVIEW_ROUND')
  assert.equal((await fixture(t,[1,1,2]).install()).claims,3)
})

test('a stored signed edition cannot dispatch after the reviewer key is removed',async t=>{
  const {env,install,post}=fixture(t,[1])
  assert.equal((await install()).claims,1)
  delete env.WB_REVIEW_PUBLIC_KEY
  const response=await post('/api/dispatch',{claim:'DEMO',phase:'ADMIT',branch:'submit/demo',head:'a'.repeat(40)})
  assert.equal((await response.json()).error,'REVIEW_KEY_REQUIRED')
})

test('even a signed card must include both probes and a one-output substitution',async t=>{
  for(const edit of [
    c=>delete c.evidence.lean,
    c=>delete c.evidence.finite,
    c=>delete c.evidence.finite.sensitivity,
    c=>c.evidence.finite.sensitivity.x++
  ])assert.equal((await fixture(t,[1],edit).install()).error,'REVIEW_EVIDENCE')
})
