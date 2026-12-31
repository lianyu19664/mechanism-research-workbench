/** Exercise the deployed bundle locally with SQLite, Git objects and a mock OIDC issuer. */
import assert from 'node:assert/strict'
import {createHash,generateKeyPairSync,sign,timingSafeEqual} from 'node:crypto'
import {readFileSync,readdirSync,statSync} from 'node:fs'
import {join} from 'node:path'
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
const digest=v=>hash(canonical(v)),sha='a'.repeat(40),repo='lianyu19664/mechanism-research-workbench'
const issuer='https://token.actions.githubusercontent.com',workflow='.github/workflows/formation.yml'
const index='control/index.json',roundFile=n=>'ops/research/rounds/'+n+'.json'
const {publicKey,privateKey}=generateKeyPairSync('rsa',{modulusLength:2048})
const jwk={kid:'fixture',...publicKey.export({format:'jwk'})}
const base64=x=>Buffer.from(JSON.stringify(x)).toString('base64url')
function identity(env,current,run,change={}){
  const ts=Math.floor(Date.now()/1000)
  const claims={iss:issuer,aud:env.ORIGIN+'/formation',exp:ts+60,iat:ts,nbf:ts,jti:crypto.randomUUID(),
    repository:repo,repository_id:'1517044711',repository_visibility:'public',sha:current,ref:'refs/heads/main',
    workflow_ref:repo+'/'+workflow+'@refs/heads/main',workflow_sha:current,event_name:'workflow_dispatch',
    run_attempt:'1',actor_id:env.OWNER_ID,environment:'formation',run_id:run,...change}
  const input=base64({alg:'RS256',kid:jwk.kid})+'.'+base64(claims)
  return input+'.'+sign('RSA-SHA256',Buffer.from(input),privateKey).toString('base64url')
}

// Compute real Git object IDs in memory, including the directory order used by git write-tree.
const cmp=(x,y)=>Buffer.compare(Buffer.from(x),Buffer.from(y))
const objectId=(kind,bytes)=>createHash('sha1').update(kind+' '+bytes.length+'\0').update(bytes).digest('hex')
function treeId(files){
  const rows=[],dirs=new Map()
  for(const file of files){
    const slash=file.path.indexOf('/')
    if(slash<0)rows.push(file)
    else {
      const name=file.path.slice(0,slash)
      if(!dirs.has(name))dirs.set(name,[])
      dirs.get(name).push({...file,path:file.path.slice(slash+1)})
    }
  }
  for(const [name,list] of dirs)rows.push({path:name+'/',mode:'40000',oid:treeId(list)})
  const parts=rows.sort((a,b)=>cmp(a.path,b.path)).flatMap(f=>[
    Buffer.from(f.mode+' '+f.path.replace(/\/$/,'')+'\0'),Buffer.from(f.oid,'hex')])
  return objectId('tree',Buffer.concat(parts))
}
function snapshot(contents,modes={}){
  const files=Object.keys(contents).sort(cmp).map(path=>{
    const value=Buffer.from(contents[path])
    return {path,mode:modes[path]||'100644',oid:objectId('blob',value),digest:hash(value)}
  })
  const tree=treeId(files)
  return {tree,files,contents,request:baseline=>({baseline,tree,manifest:digest(files),index:hash(contents[index])})}
}
function empty(){
  const contents={'control/wb':'wb','lean-toolchain':'toolchain','.github/workflows/verify.yml':'workflow',
    [workflow]:'formation',[index]:JSON.stringify({repo,jobs:['BUILD'],claims:[],assessments:[]}),
    'control/value.json':'[]','control/obligations.json':'{}','control/sources.json':'[]'}
  for(let i=0;i<30;i++)contents['fixture/'+i]='fixture '+i
  return contents
}
function draft(counts=[1],mutate=()=>{}){
  const contents=empty(),policy=JSON.parse(contents[index])
  const sources=[{id:'source'}],obligations={}
  let previous=null
  for(const [i,count] of counts.entries()){
    const selected=Array.from({length:count},(_,j)=>'DEMO'+(policy.claims.length+j))
    const freeze={round:i+1,previous,baseline:sha,world:'world'+i}
    const round={schema:'round/2',mode:'protected',round:i+1,previous,baseline:sha,freeze,world_digest:digest(freeze),selected,
      commits:{model:'1'.repeat(40),candidates:'2'.repeat(40),adversary:'3'.repeat(40)},
      candidates:selected.map(id=>{
        const evidence={native:{status:'pass',heartbeats:40000,search:{positive:false,negative:false}},
          replay:{status:'pass',strategy_exhaustive:true,holdout:{mode:'protected',count:8,commitment:hash('samples'+id)}}}
        mutate(evidence)
        return {id,status:'SELECTED',input_digest:hash('input'+id),contribution:'COVERAGE',
          evidence,evidence_digest:digest(evidence)}
      })}
    previous=digest(round)
    contents[roundFile(i+1)]=JSON.stringify(round)
    for(const id of selected){
      const record={schema:'formation/2',claim:id,round:i+1,baseline:sha,world_digest:round.world_digest,
        input_digest:hash('input'+id),evidence_digest:round.candidates.find(c=>c.id===id).evidence_digest,round_digest:previous,
        holdout_commitment:hash('samples'+id),contribution:'COVERAGE'}
      const spec={formation_digest:digest(record),payoff_bridge_digest:null,model_digest:hash('import Init'),
        sources_digest:digest(sources)}
      obligations[id]={goal:'example'}
      contents['control/models/DEMO.lean']='import Init'
      for(const folder of ['bindings','routes','editions'])contents['control/'+folder+'/'+id+'.json']=JSON.stringify({id})
      contents['ops/research/cards/'+id+'.formation.json']=JSON.stringify({id})
      contents['control/spec/'+id+'.json']=JSON.stringify(spec)
      const row={id,family:'DEMO',root:'ROOT-DEMO',live:true,title:'Title',question:'Q',summary:'Statement',goal:'PROVE',
        spec_digest:hash(JSON.stringify(spec)),semantic:hash('sem'+id),anchor:'source',scope:'here',
        source:spec.sources_digest,priority:10,tokens:120000,cpu:21600,formation_digest:digest(record)}
      row.formation={record,row_digest:digest(row)}
      policy.claims.push(row)
      policy.assessments.push({claim:id,spec_digest:row.spec_digest,grade:'KEEP',group:row.root,question:row.question,
        reason:'受保护的机器形成证据已通过核验（COVERAGE）。'})
    }
  }
  contents['control/sources.json']=JSON.stringify(sources)
  contents['control/obligations.json']=JSON.stringify(obligations)
  contents['control/value.json']=JSON.stringify(policy.assessments)
  contents[index]=JSON.stringify(policy)
  return contents
}

function fixture(t,base=sha){
  const sql=new DatabaseSync(':memory:')
  t.after(()=>sql.close())
  for(const name of ['schema','archives'])
    sql.exec(readFileSync(new URL('../registry/'+name+'.sql',import.meta.url),'utf8'))
  function prepare(q,...args){
    return {
      bind:(...a)=>prepare(q,...a),run:()=>sql.prepare(q).run(...args),
      first:()=>sql.prepare(q).get(...args),all:()=>({results:sql.prepare(q).all(...args)})
    }
  }
  const DB={prepare,batch:rows=>{
    sql.exec('BEGIN')
    try{const result=rows.map(row=>row.all()); sql.exec('COMMIT'); return result}
    catch(e){sql.exec('ROLLBACK');throw e}
  }}
  const env={DB,ORIGIN:'https://workbench.invalid',CONTROL:crypto.randomUUID(),OWNER_ID:'12345'}
  const get=async path=>worker.fetch(new Request(env.ORIGIN+path),env)
  const post=async (path,x,token=env.CONTROL)=>(await worker.fetch(new Request(env.ORIGIN+path,{
    method:'POST',body:JSON.stringify(x),headers:{'Content-Type':'application/json',Authorization:'Bearer '+token}}),env)).json()
  const trees=new Map(),blobs=new Map(),candidate='c'.repeat(40)
  const remote={main:null,run:'1',publishing:false,screen:'success',conclusion:'success',dispatches:0,build:1234}
  t.mock.method(globalThis,'fetch',async (url,options)=>{
    if(url===issuer+'/.well-known/jwks')return Response.json({keys:[jwk]})
    const prefix='https://api.github.com/repos/'+repo
    assert.ok(url.startsWith(prefix))
    const path=url.slice(prefix.length)
    if(path==='/commits/main')return Response.json(remote.main)
    if(path==='/commits/submit/demo')return Response.json({sha:candidate,parents:[{sha:remote.main.sha}],
      files:['Model.lean','Admission.lean'].map(n=>({status:'added',filename:'submission/'+n}))})
    if(path==='/commits/submit/solve')return Response.json({sha:'d'.repeat(40),parents:[{sha:remote.main.sha}],
      files:['Model.lean','Admission.lean','Proof.lean'].map(n=>({status:'added',filename:'submission/'+n}))})
    if(path==='/actions/workflows/verify.yml/dispatches'){
      remote.dispatches++
      remote.ticket=JSON.parse(options.body).inputs.ticket
      return Response.json({id:remote.build})
    }
    const run={id:Number(remote.run),head_sha:remote.authority,head_branch:'main',actor:{id:env.OWNER_ID},
      repository:{id:'1517044711'},path:workflow,event:'workflow_dispatch',run_attempt:1,
      status:remote.publishing?'in_progress':'completed',conclusion:remote.publishing?null:remote.conclusion}
    if(remote.ticket&&path==='/actions/runs/'+remote.build)
      return Response.json({...run,id:remote.build,path:'.github/workflows/verify.yml',head_sha:remote.main.sha,
        display_title:'verify/'+remote.ticket,status:remote.green?'completed':'in_progress',
        conclusion:remote.green?'success':null})
    if(remote.ticket&&path==='/actions/runs/'+remote.build+'/attempts/1/jobs?per_page=50')
      return Response.json({jobs:[{run_id:remote.build,head_sha:remote.main.sha,name:'BUILD',status:'completed',
        conclusion:'success',started_at:'2026-12-30T01:00:00Z',completed_at:'2026-12-30T01:00:25Z'}]})
    if(path==='/actions/runs/'+run.id)return Response.json(run)
    if(path==='/actions/runs/'+run.id+'/attempts/1/jobs?per_page=50'){
      const job={head_sha:run.head_sha,run_id:run.id}
      return Response.json({jobs:[
        {...job,name:'Recompute',status:'completed',conclusion:remote.screen},
        {...job,name:'Publish',status:run.status,conclusion:run.conclusion}]})
    }
    const oid=path.split('/').at(-1).split('?')[0]
    if(path.startsWith('/git/trees/')&&trees.has(oid))return Response.json({sha:oid,tree:trees.get(oid),truncated:false})
    if(path.startsWith('/git/blobs/')&&blobs.has(oid))
      return Response.json({sha:oid,content:Buffer.from(blobs.get(oid)).toString('base64')})
    throw new Error('Unexpected request')
  })
  let current=null,head=null
  function expose(s,id,previous){
    trees.set(s.tree,s.files.map(({path,mode,oid})=>({path,mode,sha:oid,type:'blob'})))
    for(const f of s.files)blobs.set(f.oid,s.contents[f.path])
    remote.main={sha:id,parents:previous?[{sha:previous}]:[],commit:{tree:{sha:s.tree}}}
  }
  async function install(s=snapshot(empty()),change=()=>{}){
    const id=current?hash(s.tree+current).slice(0,40):base
    const body={sha:id,previous:current,files:structuredClone(s.files)}
    expose(s,id,current)
    change(body,remote,blobs)
    const result=await post('/api/install',body)
    if(!result.error){current=id;head=remote.main;remote.run=String(Number(remote.run)+1)}
    return result
  }
  async function publish(s,claims={},body=s.request(current)){
    remote.main=head
    remote.authority=current
    remote.publishing=true
    const result=await post('/api/formation',body,identity(env,current,remote.run,claims))
    remote.publishing=false
    return result
  }
  const activate=(op,body={},changes={})=>post('/api/activate',{sha:remote.main.sha,op,...body},
    identity(env,remote.main.sha,'681',{aud:env.ORIGIN+'/activate',
      workflow_ref:repo+'/.github/workflows/activate.yml@refs/heads/main',...changes}))
  const dispatch=claim=>post('/api/dispatch',{claim,phase:'ADMIT',branch:'submit/demo',head:candidate,token_ceiling:4000})
  const verify=(role,body)=>post('/api/'+role,{ticket:remote.ticket,...body},identity(env,current,String(remote.build),{
    aud:env.ORIGIN+'/'+role,workflow_ref:repo+'/.github/workflows/verify.yml@refs/heads/main',environment:undefined}))
  return {sql,remote,install,get,post,publish,dispatch,verify,activate,current:()=>current}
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
  assert.deepEqual((await post('/api/rank',{})).ranked,[])
  assert.equal((await post('/api/dispatch',{claim:'UNKNOWN'})).error,'OUT_OF_SCOPE')
  assert.equal(sql.prepare('SELECT count(*) n FROM subjects').get().n,0)
  sql.exec("INSERT INTO budgets(root,token_limit,cpu_limit) VALUES('orphan',1,1)")
  const bad=await (await get('/api/state')).json()
  assert.equal(bad.status,'INVALID')
  assert.ok(bad.errors.includes('STALE_EMPTY_CATALOG'))
})

test('OIDC activation binds the owner, environment, workflow and main before writing D1',async t=>{
  const f=fixture(t)
  await f.install()
  const s=snapshot({...empty(),'README.md':'update'})
  const id=hash(s.tree+sha).slice(0,40)
  const body={previous:sha,files:s.files}
  assert.equal((await f.install(s,b=>b.previous=null)).error,'PREDECESSOR')
  for(const invalid of [{actor_id:'0'},{environment:'other'},{sha},{workflow_ref:repo+'/'+workflow+'@refs/heads/main'}])
   assert.match((await f.activate('install',body,invalid)).error,/IDENTITY/)
  assert.equal((await f.activate('dispatch',{claim:'X'})).error,'BASELINE_DRIFT')
  assert.equal((await f.activate('install',body)).sha,id)
  assert.equal((await f.activate('install',body)).alreadyPinned,true)
  assert.equal((await f.activate('seal')).error,'ACTIVATION_OPERATION')
  assert.equal((await f.activate('dispatch',{claim:'X'})).error,'OUT_OF_SCOPE')
  const log=f.sql.prepare("SELECT subject FROM oidc_uses WHERE purpose='install'").all()
  assert.deepEqual(log.map(r=>JSON.parse(r.subject)),[{sha:id,run:'681'}])
})

test('orphan budget blocks install atomically',async t=>{
  const {sql,install}=fixture(t)
  sql.exec("INSERT INTO budgets(root,token_limit,cpu_limit) VALUES('orphan',1,1)")
  assert.ok((await install()).error)
  assert.equal(sql.prepare('SELECT count(*) n FROM baselines').get().n,0)
})

test('only the current scoped OIDC job may register an authorized future tree',async t=>{
  const f=fixture(t),s=snapshot(draft())
  assert.equal((await f.install()).sha,sha)
  assert.equal((await f.post('/api/formation',s.request(sha))).error,'INVALID_IDENTITY')
  for(const claim of [{environment:'other'},{actor_id:'0'},{repository_id:'0'},{sha:'0'.repeat(40)},
    {workflow_ref:repo+'/.github/workflows/verify.yml@refs/heads/main'},{event_name:'pull_request'},
    {run_attempt:'2'},{aud:'other'},{exp:1},{ref:'refs/heads/submit/other'}])
    assert.match((await f.publish(s,claim)).error,/^(FORMATION_IDENTITY|IDENTITY_SCOPE|INVALID_IDENTITY)$/)
  f.remote.screen='failure'
  assert.equal((await f.publish(s)).error,'FORMATION_RUN')
  f.remote.screen='success'
  assert.equal((await f.publish(s,{}, {...s.request(sha),baseline:'0'.repeat(40)})).error,'FORMATION_REQUEST')
  assert.equal((await f.publish(s,{}, {...s.request(sha),grade:'KEEP'})).error,'FORMATION_REQUEST')
  assert.equal(f.sql.prepare('SELECT count(*) n FROM oidc_uses').get().n,0)
  assert.equal((await f.publish(s)).registered,true)
  assert.match((await f.publish(s)).error,/CHECK constraint/)
  assert.equal(f.sql.prepare('SELECT count(*) n FROM oidc_uses').get().n,1)
  f.remote.conclusion='failure'
  assert.equal((await f.install(s)).error,'FORMATION_RUN')
})

async function exercise(t,s,base=snapshot(empty()),baseline=sha,body=s.request(baseline)){
  const f=fixture(t,baseline),policy=JSON.parse(s.contents[index])
  const row=policy.claims.find(a=>!a.parent)
  assert.ok(row)
  assert.equal((await f.install(base)).sha,baseline)
  assert.equal((await f.install(s)).error,'FORMATION_REQUIRED')
  assert.deepEqual(body,s.request(baseline))
  const receipt=await f.publish(s,{},body)
  assert.equal(receipt.registered,true,JSON.stringify(receipt))
  const round=roundFile(row.formation.record.round)
  const tamper=JSON.parse(s.contents[round])
  tamper.world_digest=hash('modified')
  const changed=snapshot({...s.contents,[round]:JSON.stringify(tamper)},Object.fromEntries(s.files.map(f=>[f.path,f.mode])))
  assert.equal((await f.install(changed)).error,'FORMATION_REQUIRED')
  assert.equal(f.sql.prepare('SELECT count(*) n FROM claims').get().n,0)
  const result=await f.install(s)
  assert.equal(result.claims,policy.claims.length,JSON.stringify(result))
  const state=await (await f.get('/api/state')).json()
  assert.equal(state.status,'COMPLETE',JSON.stringify(state.errors))
  assert.deepEqual([state.errors,state.missing],[[],[]])
  const preview=await (await f.get('/api/state?archive=0')).json()
  assert.equal(preview.archive.full,false)
  assert.equal(preview.status,'INCOMPLETE')
  assert.equal(state.alignedClaims,policy.claims.length)
  assert.equal(state.counts.budgets,new Set(policy.claims.map(r=>r.root)).size)
  assert.equal(state.counts.nodes,policy.claims.length)
  assert.ok(state.counts.paths>27)
  assert.deepEqual(state.assessments,policy.assessments)
  assert.equal(state.catalog.find(c=>c.id===row.id).formation_digest,row.formation_digest)
  assert.deepEqual(state.queue.find(c=>c.claim===row.id),{claim:row.id,state:'QUEUED',rank:row.priority,phase:'ADMIT'})
  f.remote.main.parents[0].sha='0'.repeat(40)
  assert.equal((await f.dispatch(row.id)).error,'FORMATION_PREDECESSOR')
  f.remote.main.parents[0].sha=baseline
  const ticket=await f.activate('dispatch',{claim:row.id,branch:'submit/demo',head:'c'.repeat(40)})
  assert.match(ticket.ticket||'',/^T[0-9a-f]{32}$/,JSON.stringify(ticket))
  assert.equal(f.remote.dispatches,1)
  assert.equal(f.sql.prepare("SELECT count(*) n FROM subjects WHERE phase='ADMIT'").get().n,1)
  return f
}

test('OIDC solve requires current ADMIT and a second, separately bound green BUILD',async t=>{
  const f=await exercise(t,snapshot(draft()))
  const {pre,meta}=await f.verify('prepare')
  assert.equal(pre,digest(meta))
  const {ticket,run,claim,phase,baseline,head,manifest,reservation}=meta
  const solve={claim,branch:'submit/solve',head:'d'.repeat(40),phase:'PROVE',token_ceiling:16000}
  assert.equal((await f.activate('solve',solve)).error,'ADMISSION_REQUIRED')
  const kernel={mode:'lake-build',build:0,version:'4.37.0',no_sorry:true,targets:['Task.admit'],
    source:hash('source'),environment:hash('environment'),log:hash('log')}
  const bundle={ticket,run,claim,phase,baseline,head,manifest,pre,charge:reservation,kernel,
    spec:f.sql.prepare('SELECT spec_digest FROM claims WHERE id=?').get(claim).spec_digest,
    subject:digest([pre,kernel.source,kernel.environment])}
  assert.equal((await f.verify('seal',{bundle})).state,'PENDING')
  assert.equal((await f.post('/api/sync',{ticket})).state,'PENDING')
  assert.equal((await (await f.get('/api/state')).json()).counts.results,0)
  f.remote.green=true
  assert.equal((await f.activate('sync',{ticket})).state,'CERTIFIED')
  const state=await (await f.get('/api/state')).json()
  assert.deepEqual([state.status,state.errors,state.missing],['COMPLETE',[],[]])
  assert.deepEqual([state.counts.admitted,state.counts.proved,state.counts.busy],[1,0,0])
  const [result]=state.proofs
  assert.equal(result.polarity,'ADMITTED')
  assert.equal(result.links.proof,undefined)
  assert.equal(result.links.run,'https://github.com/'+repo+'/actions/runs/'+run)
  assert.deepEqual((await (await f.get(result.links.evidence)).json()).result,result)
  for(const phase of ['ADMIT','REFUTE','REPLAY'])
    assert.equal((await f.activate('solve',{...solve,phase})).error,'UNDECLARED_DIRECTION')
  assert.equal((await f.activate('solve',solve,{actor_id:'0'})).error,'IDENTITY_SCOPE')
  assert.equal((await f.activate('solve',{...solve,token_ceiling:40001})).error,'TOKEN_ENVELOPE')
  assert.equal((await f.activate('solve',{...solve,branch:'submit/demo',head})).error,'CANDIDATE_PATHS')
  assert.equal(f.remote.dispatches,1)
  f.remote.green=false
  f.remote.build++
  const issued=await f.activate('solve',solve)
  assert.equal(issued.phase,'PROVE',JSON.stringify(issued))
  assert.equal(f.remote.dispatches,2)
  const follow={ticket:issued.ticket}
  assert.equal((await f.activate('sync',follow,{run_id:'682'})).error,'SOLVE_BINDING')
  const proof=await f.verify('prepare')
  assert.equal(proof.meta.prior,bundle.subject)
  assert.equal(proof.meta.reservation,solve.token_ceiling)
  const final={...bundle,...follow,run:proof.meta.run,head:solve.head,phase:solve.phase,pre:proof.pre,
    charge:solve.token_ceiling,subject:digest([proof.pre,kernel.source,kernel.environment]),
    kernel:{...kernel,targets:['Task.admit','Task.prove']}}
  assert.equal((await f.verify('seal',{bundle:final})).state,'PENDING')
  assert.equal((await f.activate('sync',follow)).state,'PENDING')
  assert.equal((await (await f.get('/api/state')).json()).counts.proved,0)
  f.remote.green=true
  const accepted=await f.activate('sync',follow)
  assert.equal(accepted.code,'PROVED',JSON.stringify(accepted))
  const done=await (await f.get('/api/state')).json()
  assert.deepEqual([done.status,done.counts.proved,done.counts.busy,done.errors,done.missing],['COMPLETE',1,0,[],[]])
  assert.equal((await f.activate('solve',solve)).error,'TERMINAL')
})

test('Git objects, parent, file digests and the whole tree must match the protected run',async t=>{
  const f=fixture(t),s=snapshot(draft())
  await f.install()
  assert.equal((await f.publish(s)).registered,true)
  assert.equal((await f.install(s,x=>x.previous='b'.repeat(40))).error,'PREDECESSOR')
  assert.equal((await f.install(s,(_,r)=>r.main.parents=[])).error,'NONLINEAR_MAIN')
  assert.equal((await f.install(s,x=>x.files[0].mode='100755')).error,'TREE_MISMATCH')
  assert.equal((await f.install(s,x=>x.files[0].digest=hash('forged'))).error,'FORMATION_REQUIRED')
  const override=path=>(x,r,blobs)=>blobs.set(x.files.find(f=>f.path===path).oid,'modified')
  for(const key of [index,roundFile(1),'control/spec/DEMO0.json'])
    assert.equal((await f.install(s,override(key))).error,'BLOB_DRIFT')
  for(const key of ['control/obligations.json','control/sources.json','control/models/DEMO.lean',workflow,index]){
    const edited=snapshot({...s.contents,[key]:s.contents[key]+' '})
    assert.equal((await f.install(edited)).error,'FORMATION_REQUIRED')
  }
  assert.equal(f.sql.prepare('SELECT count(*) n FROM baselines').get().n,1)
  assert.equal(f.sql.prepare('SELECT count(*) n FROM budgets').get().n,0)
})

test('registration cannot authorize controller changes, malformed evidence, bad quotas or an injected KEEP',async t=>{
  const cases=[
    [d=>d[workflow]='changed','FORMATION_CODE_DRIFT'],
    [d=>d['control/wb']='changed','FORMATION_CODE_DRIFT'],
    [d=>d['registry/other.mjs']='changed','FORMATION_CODE_DRIFT'],
    [(_,p)=>p.claims[0].priority++,'FORMATION_EVIDENCE'],
    [(_,p)=>delete p.claims[0].formation,'FORMATION_EVIDENCE'],
    [(_,p)=>p.claims[0].formation.record.evidence_digest=hash('tamper'),'FORMATION_EVIDENCE'],
    [(_,p)=>p.assessments[0].reason='custom','INVALID_ASSESSMENTS'],
    [(_,p)=>p.assessments.push(p.assessments[0]),'INVALID_ASSESSMENTS'],
    [d=>delete d[roundFile(1)],'FORMATION_ROUND_CHAIN',[1,1]],
    [d=>{d[roundFile(1)]=d[roundFile(1)].replace('null','"wrong"')},'FORMATION_ROUND'],
    [()=>{},'FORMATION_ROUND',[3]]
  ]
  for(const [edit,error,counts] of cases){
    const d=draft(counts),p=JSON.parse(d[index])
    edit(d,p)
    d[index]=JSON.stringify(p)
    d['control/value.json']=JSON.stringify(p.assessments)
    const f=fixture(t),s=snapshot(d)
    await f.install()
    assert.equal((await f.publish(s)).registered,true)
    assert.equal((await f.install(s)).error,error,edit.toString())
    assert.equal(f.sql.prepare('SELECT count(*) n FROM claims').get().n,0)
  }
})

test('internally rehashed failed checks and local test holdouts are never publishable',async t=>{
  for(const mutate of [
    e=>e.native.status='solved',e=>e.native.heartbeats=0,e=>e.native.search.negative=true,
    e=>e.replay.status='refuted',e=>e.replay.strategy_exhaustive=false,
    e=>e.replay.holdout.mode='local-test',e=>e.replay.holdout.count=0,
    e=>e.replay.holdout.commitment=hash('another batch')
  ]){
    const f=fixture(t),s=snapshot(draft([1],mutate))
    await f.install()
    assert.equal((await f.publish(s)).registered,true)
    assert.equal((await f.install(s)).error,'FORMATION_EVIDENCE',mutate.toString())
    assert.equal(f.sql.prepare('SELECT count(*) n FROM work_queue').get().n,0)
  }
})

test('a zero-output round requires publication and can precede a nonempty round',async t=>{
  const f=fixture(t),first=snapshot(draft([0]))
  await f.install()
  assert.equal((await f.install(first)).error,'FORMATION_REQUIRED')
  assert.equal((await f.publish(first)).registered,true)
  const result=await f.install(first)
  assert.equal(result.claims,0)
  assert.equal(result.paths,0)
  assert.equal((await f.install(snapshot(empty()))).error,'FORMATION_ROUND_CHAIN')
  const second=draft([0,2])
  const round=JSON.parse(second[roundFile(2)])
  round.baseline=round.freeze.baseline=f.current()
  round.world_digest=digest(round.freeze)
  second[roundFile(2)]=JSON.stringify(round)
  const p=JSON.parse(second[index])
  for(const row of p.claims){
    const {record}=row.formation
    record.baseline=round.baseline
    record.world_digest=round.world_digest
    record.round_digest=digest(round)
    row.formation_digest=digest(record)
    const path='control/spec/'+row.id+'.json'
    second[path]=JSON.stringify({...JSON.parse(second[path]),formation_digest:row.formation_digest})
    row.spec_digest=hash(second[path])
    p.assessments.find(r=>r.claim===row.id).spec_digest=row.spec_digest
    const {formation,...fields}=row
    formation.row_digest=digest(fields)
  }
  second[index]=JSON.stringify(p)
  second['control/value.json']=JSON.stringify(p.assessments)
  const s=snapshot(second)
  assert.equal((await f.publish(s)).registered,true)
  assert.equal((await f.install(s)).claims,2)
  assert.equal(f.sql.prepare('SELECT count(*) n FROM budgets').get().n,1)
  assert.equal(f.sql.prepare('SELECT count(*) n FROM subjects').get().n,0)
})

test('losing the protected binding blocks ranks and dispatch before any reservation',async t=>{
  const f=fixture(t),s=snapshot(draft([2,0,1]))
  await f.install()
  assert.equal((await f.publish(s)).registered,true)
  assert.equal((await f.install(s)).claims,3)
  f.sql.exec("DELETE FROM oidc_uses WHERE purpose='formation'")
  assert.equal((await f.dispatch('DEMO0')).error,'FORMATION_REQUIRED')
  const state=await (await f.get('/api/state?archive=1')).json()
  assert.equal(state.status,'INVALID')
  assert.deepEqual(state.assessments,[])
  assert.deepEqual((await f.post('/api/rank',{})).ranked,[])
  assert.equal(f.remote.dispatches,0)
  assert.equal(f.sql.prepare('SELECT count(*) n FROM holds').get().n,0)
})

// Optional integration with the Python temporary catalog. No D1 or GitHub connection.
if(process.argv[2]==='--catalog')test('temporary Lean catalog and protected publication',async t=>{
  const [, , ,root,flag,file]=process.argv
  const modes={},contents={}
  function collect(prefix){
    for(const entry of readdirSync(join(root,prefix),{withFileTypes:true})){
      if(['.git','.venv','__pycache__','node_modules','.lake'].includes(entry.name))continue
      const path=prefix+entry.name
      if(entry.isDirectory())collect(path+'/')
      else{
        assert.ok(entry.isFile())
        contents[path]=readFileSync(join(root,path))
        modes[path]=statSync(join(root,path)).mode&0o111?'100755':'100644'
      }
    }
  }
  collect('')
  const s=snapshot(contents,modes)
  const p=JSON.parse(contents[index])
  const baseline=p.claims[0].formation.record.baseline
  const base={...contents,[index]:empty()[index],'control/sources.json':'[]','control/value.json':'[]','control/obligations.json':'{}'}
  for(const key of Object.keys(base))
    if(/^(?:ops\/research\/(?:rounds|cards)|control\/(?:bindings|routes|editions|models|spec|plans))\//.test(key))delete base[key]
  await exercise(t,s,snapshot(base,modes),baseline,flag==='--publication'?JSON.parse(readFileSync(file)):undefined)
})
