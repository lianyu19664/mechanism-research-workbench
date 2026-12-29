import {valueGate, VALUE_REPLAY_SQL} from './value.mjs'
import {makeArchiveAPI} from './archive-ack.mjs'
import {synthesizeStrategy, STRATEGY_PROVENANCE_SQL} from './strategy.mjs'
import {interpretDirection, RECORD_DIRECTION_SQL, REVOKE_DIRECTION_SQL, PENDING_DIRECTIONS_SQL, previewDirections, directionLeaseStatements} from './directions.mjs'
// GitHub is the immutable object store. D1 owns admission, reservation and publication.
const REPO='lianyu19664/mechanism-research-workbench', RID='1517044711'
const GH='https://api.github.com/repos/'+REPO, OIDC='https://token.actions.githubusercontent.com'
const RUNNING="('QUEUED','RUNNING','PENDING')", FINAL=['PROVED','REFUTED']
const CHECKS={
 R_MAP:'SOURCE CLOSURE UNITS ASSUMPTIONS',
 R_TRACE:'JOINT COVER DIFF MUTATE',
 R_LOGIC:'QUANTIFIERS VISIBILITY TRANSFER NONVACUITY',
 D_CLOSE:'CONTEXT COMPOSE BACK CYCLE',
 D_GAIN:'ROOT_ATTACK REDUCTION DEDUP BUDGET',
 VALUE:'PAYER CASHFLOW BASELINE THRESHOLD',
 JUDGE:'IDENTITY COMPILER KERNEL AXIOMS REGRESSION DISPUTES'
}
const enc=new TextEncoder(),dec=new TextDecoder(),now=()=>Math.floor(Date.now()/1000)
const uuid=()=>crypto.randomUUID().replaceAll('-','')
const hex=b=>Array.from(new Uint8Array(b),n=>n.toString(16).padStart(2,'0')).join('')
const hash=async x=>hex(await crypto.subtle.digest('SHA-256',typeof x==='string'?enc.encode(x):x))
const b64u=a=>btoa(String.fromCharCode(...a)).replaceAll('+','-').replaceAll('/','_').replaceAll('=','')
const un64=x=>Uint8Array.from(atob(x.replaceAll('-','+').replaceAll('_','/')),c=>c.charCodeAt(0))
const J=JSON.stringify
function canonical(x){
 if(x===null||typeof x!=='object')return J(x)
 if(Array.isArray(x))return '['+x.map(canonical).join(',')+']'
 return '{'+Object.keys(x).sort().map(k=>J(k)+':'+canonical(x[k])).join(',')+'}'
}
const digest=x=>hash(canonical(x))
function ok(t,code,status=409){if(!t)throw Object.assign(new Error(code),{business:code,status})}
const json=(x,status=200,h={})=>new Response(J(x),{status,headers:{'Content-Type':'application/json; charset=utf-8','Cache-Control':'no-store','X-Content-Type-Options':'nosniff',...h}})
function sql(e,q,...a){const stmt=e.DB.prepare(q);return a.length?stmt.bind(...a):stmt}
function one(e,q,...a){return sql(e,q,...a).first()}
async function all(e,q,...a){return (await sql(e,q,...a).all()).results}
const guard=(e,expr,...args)=>sql(e,'INSERT INTO guards VALUES(?,CASE WHEN ('+expr+') THEN 1 ELSE 0 END)',uuid(),...args)
const event=(e,t,k,v)=>sql(e,'INSERT INTO events(task,kind,detail) VALUES(?,?,?)',t,k,typeof v==='string'?v:J(v))
async function gh(e,p,body){
 ok(p.startsWith('/')&&!p.includes('..'),'INTERNAL_PATH')
 const r=await fetch(GH+p,{method:body?'POST':'GET',headers:{Authorization:'Bearer '+e.GH_TOKEN,'User-Agent':'fmw-control/2','X-GitHub-Api-Version':'2022-11-28','Cache-Control':'no-cache',Accept:'application/vnd.github+json','Content-Type':'application/json'},...(body?{body:J(body)}:{}),redirect:'manual'})
 if(!r.ok){await r.body?.cancel();ok(false,'GITHUB_HTTP_'+r.status,r.status===404?404:502)}
 return r.status===204?{}:r.json()
}
function validateHex(x,n=64){return typeof x==='string'&&x.length===n&&/^[0-9a-f]+$/.test(x)}
async function controller(req,e){
 const a=req.headers.get('Authorization')||''
 const got=await crypto.subtle.digest('SHA-256',enc.encode(a)),want=await crypto.subtle.digest('SHA-256',enc.encode('Bearer '+e.CONTROL))
 ok(e.CONTROL&&crypto.subtle.timingSafeEqual(got,want),'ADMIN_REQUIRED',403)
}
async function oidc(req,e,c,role,workflow='verify'){
 const token=(req.headers.get('Authorization')||'').replace(/^Bearer /,'')
 ok(token.length<12000&&/^[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+$/.test(token),'INVALID_IDENTITY',403)
 const [h,d,s]=token.split('.'),header=JSON.parse(dec.decode(un64(h))),p=JSON.parse(dec.decode(un64(d)))
 ok(header.alg==='RS256'&&p.iss===OIDC&&p.aud===e.ORIGIN+'/'+role&&p.exp>now()&&p.nbf<=now()+10&&p.iat>=now()-420&&p.iat<=now()+30,'INVALID_IDENTITY',403)
 ok(p.repository===REPO&&p.repository_id===RID&&p.repository_visibility==='public'&&p.sha===c.current_sha&&p.ref==='refs/heads/main'&&p.workflow_sha===c.current_sha&&p.workflow_ref===REPO+'/.github/workflows/'+workflow+'.yml@refs/heads/main'&&p.event_name==='workflow_dispatch'&&String(p.run_attempt)==='1'&&p.actor_id===e.OWNER_ID&&p.jti&&/^\d+$/.test(p.run_id),'IDENTITY_SCOPE',403)
 const jwks=await (await fetch(OIDC+'/.well-known/jwks')).json()
 const jwk=jwks.keys.find(v=>v.kid===header.kid&&v.kty==='RSA')
 ok(jwk,'UNKNOWN_SIGNER',403)
 const alg={name:'RSASSA-PKCS1-v1_5',hash:'SHA-256'}
 const pub=await crypto.subtle.importKey('jwk',jwk,alg,false,['verify'])
 ok(await crypto.subtle.verify(alg,pub,un64(s),enc.encode(h+'.'+d)),'BAD_SIGNATURE',403)
 return p
}
async function sign(e,role,payload){
 const secret=e['SIGN_'+role];ok(secret&&secret.length>=48,'MISSING_ROLE')
 const k=await crypto.subtle.importKey('raw',enc.encode(secret),{name:'HMAC',hash:'SHA-256'},false,['sign','verify'])
 const h=b64u(enc.encode(J({alg:'HS256',kid:'fmw.'+role+'.1',typ:'JWT'}))),input=h+'.'+b64u(enc.encode(canonical(payload)))
 const sig=await crypto.subtle.sign('HMAC',k,enc.encode(input))
 return input+'.'+b64u(new Uint8Array(sig))
}
// An edition is a new DIRECT claim. The lead is provenance, never a proof premise.
const SEEDS=new Set(['BA','WQ','LP'])
function catalogOps(e,policy,indexed,sha,prior){
 const byId=new Map(policy.claims.map(a=>[a.id,a])),linked=new Set(),roots=new Map()
 ok(byId.size===policy.claims.length,'DUPLICATE_CLAIM')
 // Retain earlier subjects, admission references, dependencies and replay identities.
 const identity=['root','family','live','spec_digest','semantic','tokens','cpu','goal','parent','relation','requires','certificate','formalizes','lead_digest']
 for(const old of prior?.claims||[]){
  const a=byId.get(old.id)
  ok(a&&identity.every(k=>(old[k]??null)===(a[k]??null)),'CLAIM_DRIFT')
 }
 for(const a of policy.claims){
  ok(typeof a.id==='string'&&/^[A-Z][A-Z0-9_-]{1,47}$/.test(a.id)&&typeof a.live==='boolean'&&validateHex(a.spec_digest)&&
   indexed['control/spec/'+a.id+'.json']?.digest===a.spec_digest&&validateHex(a.semantic),'SPEC_DRIFT')
  ok(typeof a.root==='string'&&a.root.length>0&&Number.isSafeInteger(a.priority)&&
   Number.isSafeInteger(a.tokens)&&a.tokens>0&&Number.isSafeInteger(a.cpu)&&a.cpu>0,'INVALID_CATALOG_ROW')
  if(a.decomposition){
   const d=a.decomposition
   ok(a.live&&validateHex(a.route_digest)&&indexed['control/plans/'+a.id+'.json']&&
     d.claim===a.id&&d.mode==='COMPOSE'&&d.compose==='Task.compose'&&
     d.target===({REFUTE:'Task.refute',PROVE:'Task.prove'})[a.goal]&&
     d.branches.length>=2&&d.branches.length<=4&&d.branches.every(g=>g.back==='ROUTE_ONLY'&&g.lemmas.length),'MISSING_ROUTE')
  }
  const caps=J([a.tokens,a.cpu])
  ok(!roots.has(a.root)||roots.get(a.root)===caps,'ROOT_CAP_DRIFT')
  roots.set(a.root,caps)
  if(SEEDS.has(a.id))ok(!a.live&&!a.parent&&!a.formalizes,'LEAD_MUST_STAY_INACTIVE')
  if(a.parent!=null){
   const parent=byId.get(a.parent)
   ok(parent?.live&&parent.root===a.root&&a.relation&&a.relation!=='FORMALIZES'&&a.certificate&&FINAL.includes(a.requires),'BAD_PARENT')
  }
  if(a.formalizes==null){
   ok(a.lead_digest==null&&!(a.live&&a.parent==null&&[...SEEDS].some(id=>byId.get(id)?.root===a.root)),'UNBOUND_LEAD')
   continue
  }
  const id=a.formalizes,seed=SEEDS.has(id),lead=byId.get(id)
  ok(typeof id==='string'&&/^[A-Z][A-Z0-9_-]{1,12}$/.test(id)&&id!==a.id&&!linked.has(id),'INVALID_LEAD')
  linked.add(id)
  ok(a.live&&a.parent==null&&a.requires==null&&a.relation==null&&['PROVE','REFUTE'].includes(a.goal)&&
   typeof a.scope==='string'&&a.scope.trim()&&a.receiptScope&&validateHex(a.core)&&validateHex(a.source)&&
   validateHex(a.premises)&&['bindings','routes'].every(d=>indexed['control/'+d+'/'+a.id+'.json'])&&
   indexed['control/models/'+a.family+'.lean'],'INCOMPLETE_EDITION')
  // Catalog leads have a pinned spec. Proposals have no catalog file and bind
  // to the exact canonical proposal hash stored by finish().
  ok(seed?lead?.live===false&&(a.lead_digest==null||a.lead_digest===lead.spec_digest):
   !lead&&validateHex(a.lead_digest),'LEAD_PIN_REQUIRED')
 }
 // The baseline was inserted earlier in this transaction. Bind the catalog only
 // once, then read it by SHA. The name list is static and never comes from input.
 const fields='id root title question anchor scope spec_digest semantic priority tokens cpu live parent relation requires certificate formalizes lead_digest'.split(' ')
 const columns=fields.map(k=>"json_extract(value,'$."+k+"') AS "+k).join(',')
 const incoming=`WITH items AS (SELECT ${columns}
   FROM json_each((SELECT policy FROM baselines WHERE sha=?),'$.claims')),
  incoming AS (SELECT z.*,z.formalizes IN ('BA','WQ','LP') AS seed,
    coalesce(z.lead_digest,src.spec_digest) AS pin FROM items z LEFT JOIN claims src ON src.id=z.formalizes) `
 const batch=(query,...args)=>sql(e,incoming+query,sha,...args)
 const reject=query=>guard(e,'NOT EXISTS ('+incoming+query+')',sha)
 return [
  reject(`SELECT 1 FROM incoming i LEFT JOIN claims q ON q.id=i.id LEFT JOIN budgets b ON b.root=i.root
   WHERE (b.root IS NOT NULL AND (i.tokens<>b.token_limit OR i.cpu<>b.cpu_limit))
   OR (q.id IS NOT NULL AND (q.root<>i.root OR q.semantic<>i.semantic OR q.spec_digest<>i.spec_digest
    OR q.origin_task IS NOT NULL OR (i.formalizes IS NOT NULL AND NOT EXISTS
     (SELECT 1 FROM routes r WHERE r.child=i.id AND r.parent=i.formalizes AND r.relation='FORMALIZES'))))
   OR (i.live=1 AND i.formalizes IS NULL AND i.parent IS NULL AND EXISTS
    (SELECT 1 FROM claims src WHERE src.root=i.root AND (src.origin_task IS NOT NULL OR src.id IN ('BA','WQ','LP'))))`),
  // An edition never creates a budget. All counters and deadlines stay on the lead's root.
  batch(`INSERT INTO budgets(root,token_limit,cpu_limit)
   SELECT DISTINCT root,tokens,cpu FROM incoming WHERE formalizes IS NULL ON CONFLICT(root) DO NOTHING`),
  batch(`INSERT INTO claims(id,root,baseline,title,question,anchor,scope,spec_digest,semantic,priority)
   SELECT id,root,?,title,question,anchor,scope,spec_digest,semantic,priority FROM incoming
   WHERE formalizes IS NULL ON CONFLICT(id) DO NOTHING`,sha),
  batch(`INSERT INTO work_queue(claim,state,rank,phase)
   SELECT i.id,CASE WHEN i.parent IS NULL OR EXISTS(
    SELECT 1 FROM claims p JOIN results r ON r.id=p.result_id AND r.claim=p.id
    WHERE p.id=i.parent AND p.root=i.root AND p.stage=i.requires AND r.active=1
     AND r.semantic=p.semantic AND r.polarity=i.requires) THEN 'QUEUED' ELSE 'DEPENDENCY' END,
    i.priority,'ADMIT' FROM incoming i WHERE i.formalizes IS NULL
    ON CONFLICT(claim) DO UPDATE SET state=excluded.state
    WHERE work_queue.state IN ('DEPENDENCY','QUEUED') AND work_queue.state<>excluded.state
     AND work_queue.phase='ADMIT' AND work_queue.lease IS NULL AND work_queue.closed IS NULL
     AND EXISTS(SELECT 1 FROM claims q WHERE q.id=work_queue.claim AND q.stage='READY')`),
  // Require a clean, unattempted lead, or the exact previous link on reinstall.
  // Only the linked edition can report a formal result. Nothing is copied back.
  reject(`SELECT 1 FROM incoming i LEFT JOIN claims src ON src.id=i.formalizes
   LEFT JOIN work_queue w ON w.claim=src.id LEFT JOIN routes r ON r.parent=src.id AND r.relation='FORMALIZES'
   WHERE i.formalizes IS NOT NULL AND (
    src.id IS NULL OR src.root<>i.root OR src.spec_digest<>i.pin OR src.spec_digest=i.spec_digest
    OR src.semantic=i.semantic OR src.admitted IS NOT NULL OR src.result_id IS NOT NULL
    OR (i.seed=1 AND src.origin_task IS NOT NULL) OR (i.seed=0 AND src.origin_task IS NULL)
    OR w.claim IS NULL OR w.lease IS NOT NULL OR w.phase<>'ADMIT'
    OR EXISTS(SELECT 1 FROM subjects WHERE claim=src.id)
    OR EXISTS(SELECT 1 FROM claims q WHERE q.semantic=i.semantic AND q.id<>i.id)
    OR EXISTS(SELECT 1 FROM incoming j WHERE j.semantic=i.semantic AND j.id<>i.id)
    OR (r.child IS NULL AND (src.stage<>'READY' OR w.state<>'QUEUED' OR w.closed IS NOT NULL
      OR (i.seed=0 AND NOT EXISTS(SELECT 1 FROM results v JOIN subjects t ON t.id=v.task
       WHERE v.task=src.origin_task AND v.active=1 AND v.polarity IN ('PROVED','REFUTED')
       AND t.state='CERTIFIED' AND t.variant='NORMAL' AND t.baseline=src.baseline))))
    OR (r.child IS NOT NULL AND (r.child<>i.id OR r.back<>'ROUTE_ONLY'
      OR r.certificate<>'scope/'||i.pin||'/'||i.spec_digest
      OR src.stage<>'LINKED' OR w.state<>'DONE' OR w.closed IS NULL)))`),
  batch(`INSERT INTO claims(id,root,baseline,title,question,anchor,scope,spec_digest,semantic,priority)
   SELECT i.id,src.root,?,i.title,i.question,i.anchor,i.scope,i.spec_digest,i.semantic,i.priority
   FROM incoming i JOIN claims src ON src.id=i.formalizes WHERE i.formalizes IS NOT NULL
   ON CONFLICT(id) DO NOTHING`,sha),
  batch(`INSERT INTO work_queue(claim,state,rank,phase)
   SELECT id,'QUEUED',priority,'ADMIT' FROM incoming WHERE formalizes IS NOT NULL
   ON CONFLICT(claim) DO NOTHING`),
  batch(`INSERT INTO routes(parent,child,relation,back,certificate)
   SELECT parent,id,relation,'ROUTE_ONLY',certificate FROM incoming WHERE parent IS NOT NULL
   UNION ALL SELECT formalizes,id,'FORMALIZES','ROUTE_ONLY','scope/'||pin||'/'||spec_digest
    FROM incoming WHERE formalizes IS NOT NULL ON CONFLICT(parent,child) DO NOTHING`),
  batch(`UPDATE work_queue SET state='DONE',closed=unixepoch()
   WHERE claim IN (SELECT formalizes FROM incoming WHERE formalizes IS NOT NULL) AND state='QUEUED'`),
  batch(`UPDATE claims SET stage='LINKED',updated=unixepoch()
   WHERE id IN (SELECT formalizes FROM incoming WHERE formalizes IS NOT NULL) AND stage='READY'`),
  // Old proof and admission IDs stay addressable. A queued solve needs an
  // admission on this baseline. An unspent repair also needs fresh admission,
  // retaining its paid first solve attempt. Closed outcomes remain closed.
  sql(e,`UPDATE work_queue SET phase='ADMIT',state='QUEUED'
   WHERE (state='QUEUED' OR (state='REPAIR' AND EXISTS(
    SELECT 1 FROM subjects z WHERE z.claim=work_queue.claim AND z.phase=work_queue.phase
    AND z.variant='NORMAL' AND z.state IN ('FAILED','EXPIRED') AND z.attempt=1 AND z.finished IS NOT NULL)))
   AND phase IN ('PROVE','REFUTE')
   AND lease IS NULL AND closed IS NULL AND claim IN (
    SELECT q.id FROM claims q JOIN results r ON q.admitted=r.id AND q.id=r.claim
    JOIN subjects s ON r.task=s.id WHERE q.stage='ADMITTED' AND q.result_id IS NULL
    AND r.polarity='ADMITTED' AND r.active=1 AND s.baseline<>?)`,sha)
 ]
}
// Create only new leads, with no budget or queue side effects for a duplicate.
async function proposalOps(e,t,proposals){
 const rows=[],ids=new Set(),seen=new Set()
 for(const y of proposals){
  const sem=await digest([y.question,y.anchor]),fp=await digest(y)
  ok(/^[A-Z][A-Z0-9_-]{2,12}$/.test(y.id)&&/^https:\/\//.test(y.source)&&y.score.reduce((l,z)=>l+z,0)>=8,'PROPOSAL_FILTER')
  if(ids.has(y.id)||seen.has(sem))continue
  ids.add(y.id)
  seen.add(sem)
  rows.push({...y,sem,fp,rank:y.score.reduce((l,z)=>l+z,0)*7})
 }
 const leads=`WITH leads AS (SELECT json_extract(value,'$.id') AS id,json_extract(value,'$.title') AS title,
  json_extract(value,'$.question') AS question,json_extract(value,'$.anchor') AS anchor,
  json_extract(value,'$.sem') AS sem,json_extract(value,'$.fp') AS fp,json_extract(value,'$.rank') AS priority
  FROM json_each(?)) `
 const fresh=` NOT EXISTS(SELECT 1 FROM claims q WHERE q.id=l.id OR q.semantic=l.sem) `
 const data=J(rows)
 return [
  sql(e,leads+`INSERT INTO budgets(root,token_limit,cpu_limit)
   SELECT 'ROOT-'||id,120000,21600 FROM leads l WHERE `+fresh+' ON CONFLICT(root) DO NOTHING',data),
  sql(e,leads+`INSERT INTO claims(id,root,baseline,title,question,anchor,scope,spec_digest,semantic,priority,origin_task)
   SELECT id,'ROOT-'||id,?,title,question,anchor,'线索待独立准入',fp,sem,priority,?
   FROM leads l WHERE `+fresh,data,t.baseline,t.id),
  sql(e,leads+`INSERT INTO work_queue(claim,state,rank,phase) SELECT q.id,'QUEUED',q.priority,'ADMIT'
   FROM leads l JOIN claims q ON q.id=l.id AND q.semantic=l.sem WHERE q.origin_task=?
   ON CONFLICT(claim) DO NOTHING`,data,t.id)
 ]
}
async function install(e,x,prev){
 if(prev===undefined)prev=await control(e)
 ok(validateHex(x.sha,40)&&Array.isArray(x.files)&&x.files.length>27&&x.files.length<=1500,'INVALID_MANIFEST')
 if(prev&&prev.current_sha===x.sha)return json({sha:x.sha,alreadyPinned:true})
 ok((prev?.current_sha??null)===(x.previous??null),'PREDECESSOR')
 const head=await gh(e,'/commits/main')
 ok(head.sha===x.sha,'MAIN_DRIFT')
 if(prev)ok(head.parents.length===1&&head.parents[0].sha===prev.current_sha,'NONLINEAR_MAIN')
 const tree=await gh(e,'/git/trees/'+head.commit.tree.sha+'?recursive=1')
 const indexed=Object.fromEntries(x.files.map(f=>[f.path,f]))
 const blobs=tree.tree.filter(f=>f.type!=='tree')
 ok(!tree.truncated&&blobs.length===x.files.length&&Object.keys(indexed).length===blobs.length&&blobs.every(f=>f.type==='blob'&&['100644','100755'].includes(f.mode)&&indexed[f.path]?.oid===f.sha&&indexed[f.path].mode===f.mode&&validateHex(indexed[f.path].digest)),'TREE_MISMATCH')
 const ix=indexed['control/index.json'];ok(ix&&indexed['.github/workflows/verify.yml']&&indexed['control/wb']&&indexed['lean-toolchain'],'MISSING_CORE')
 const raw=un64((await gh(e,'/git/blobs/'+ix.oid)).content)
 ok(await hash(raw)===ix.digest,'INDEX_HASH')
 const policy=JSON.parse(dec.decode(raw))
 ok(policy.claims.length>=7&&policy.repo===REPO&&policy.jobs.join(',')==='PREPARE,DIFF,KERNEL,SEAL','INVALID_POLICY')
 const gate=valueGate(policy)
 ok(gate.mode==='ACTIVE','INVALID_ASSESSMENTS')
 const encodedPolicy=J(policy)
 // Leave ample room for the rest of the baseline row below D1's 2 MB limit.
 ok(enc.encode(encodedPolicy).byteLength<=1900000,'POLICY_LIMIT',413)
 // SQLite's ORDER BY path sorts UTF-8 bytes. Recreate exactly the four columns
 // returned by prepare(), even if the manifest was submitted out of order.
 const files=x.files.map(({path,oid,digest,mode})=>({path,oid,digest,mode}))
 const keys=new Map(files.map(f=>[f.path,enc.encode(f.path)]))
 files.sort((a,b)=>{
  const x=keys.get(a.path),y=keys.get(b.path)
  for(let i=0;i<Math.min(x.length,y.length);i++)if(x[i]!==y[i])return x[i]-y[i]
  return x.length-y.length
 })
 const manifest=await digest(files)
 const ops=[guard(e,"NOT EXISTS(SELECT 1 FROM subjects WHERE state IN "+RUNNING+")"),
 sql(e,'INSERT INTO baselines(sha,tree_oid,manifest,policy,predecessor) VALUES(?,?,?,?,?)',x.sha,tree.sha,manifest,encodedPolicy,x.previous??null),
 sql(e,"INSERT INTO pinned_paths SELECT ?,json_extract(value,'$.path'),json_extract(value,'$.oid'),json_extract(value,'$.digest'),json_extract(value,'$.mode') FROM json_each(?)",x.sha,J(files))]
 if(!prev)ops.push(sql(e,'INSERT INTO control(id,current_sha) VALUES(1,?)',x.sha))
 else ops.push(guard(e,'(SELECT current_sha FROM control WHERE id=1)=?',x.previous),sql(e,'UPDATE control SET current_sha=? WHERE id=1',x.sha))
 ops.push(...catalogOps(e,policy,indexed,x.sha,prev?JSON.parse(prev.policy):null))
 ops.push(event(e,null,'BASELINE',{sha:x.sha,count:x.files.length}))
 await e.DB.batch(ops)
 return json({sha:x.sha,paths:blobs.length,manifest,claims:policy.claims.length})
}
const control=e=>one(e,'SELECT c.*,b.manifest,b.policy FROM control c JOIN baselines b ON b.sha=c.current_sha WHERE c.id=1')
const getTask=(e,t)=>one(e,'SELECT * FROM subjects WHERE id=?',t)
const policyFor=(c,id)=>JSON.parse(c.policy).claims.find(v=>v.id===id)
async function checkRun(e,t,r){
 ok(r.head_sha===t.baseline&&r.head_branch==='main'&&r.event==='workflow_dispatch'&&r.run_attempt===1&&r.display_title==='verify/'+t.id&&String(r.actor.id)===e.OWNER_ID&&String(r.repository.id)===RID&&r.path==='.github/workflows/verify.yml'&&(!t.run||t.run===String(r.id)),'RUN_BINDING')
}

// Keep each admitted sibling's verification floor until that sibling reserves
// its own solve. This guard and the reservation execute in the same D1 batch.
// No schema migration is needed. Holds already cover leased solves.
function reserveFloor(e,root,claim,phase,variant,cost){
 return guard(e,`EXISTS(WITH protected(claim) AS (
   SELECT s.claim FROM subjects s WHERE s.root=? AND s.phase='ADMIT' AND s.variant='NORMAL'
    AND s.state IN ${RUNNING}
   UNION
   SELECT q.id FROM claims q JOIN work_queue w ON w.claim=q.id
    JOIN results r ON r.id=q.admitted AND r.claim=q.id JOIN subjects t ON t.id=r.task
    JOIN control c ON c.id=1 AND c.current_sha=t.baseline
    WHERE q.root=? AND q.stage='ADMITTED' AND r.polarity='ADMITTED' AND r.active=1
     AND w.state IN ('QUEUED','REPAIR') AND w.phase IN ('PROVE','REFUTE')
   ), floors(n) AS (SELECT count(*)+? FROM protected WHERE claim<>?)
   SELECT 1 FROM budgets b,floors f WHERE b.root=?
    AND b.token_limit>=b.tokens_spent+b.token_hold+?+4000*f.n
    AND b.cpu_limit>=b.cpu_spent+b.cpu_hold+3600*(1+f.n))`,
   root,root,phase==='ADMIT'?1:0,variant==='NORMAL'?claim:'',root,cost)
}
async function dispatch(e,c,x){
 const a=policyFor(c,x.claim),v=x.variant||'NORMAL',p=x.phase
 ok(a&&a.live&&['NORMAL','SORRY','TAMPER','STALE','DIFF'].includes(v),'OUT_OF_SCOPE')
 ok(c.phase===2?v==='NORMAL':x.claim==='ST','WAVE_LOCK')
 ok(['ADMIT','PROVE','REFUTE','REPLAY'].includes(p)&&/^submit\/[a-z0-9][a-z0-9-]{1,62}$/.test(x.branch)&&validateHex(x.head,40),'BAD_TASK')
 const q=await one(e,'SELECT * FROM claims WHERE id=?',x.claim)
 const gate=valueGate(c.policy)
 if(c.phase===2&&p!=='REPLAY')ok(gate.canStart(a.id,q.spec_digest),'VALUE_BLOCKED')
 const prev=await one(e,"SELECT s.*,r.active FROM results r JOIN subjects s ON s.id=r.task WHERE r.id=? AND r.polarity='ADMITTED'",q.admitted)
 if(p!=='ADMIT')ok(prev?.active===1&&prev.baseline===c.current_sha,'ADMISSION_REQUIRED')
 if(v==='NORMAL'){
  ok(!['CONFLICT','OPEN','LINKED'].includes(q.stage)&&(!FINAL.includes(q.stage)||p==='REPLAY'),'TERMINAL')
  ok(p!=='REPLAY'||q.result_id,'NO_REGRESSION')
  ok(p==='ADMIT'||p==='REPLAY'||p===a.goal,'UNDECLARED_DIRECTION')
 }else ok(q.result_id&&p==='REFUTE','CONTROL_NOT_CERTIFIED')
 const dependency=a.parent?await one(e,'SELECT r.id,r.polarity FROM claims q JOIN results r ON q.result_id=r.id WHERE r.active=1 AND q.id=?',a.parent):null
 if(a.parent)ok(dependency&&dependency.polarity===a.requires,'UNRESOLVED_PARENT')
 const [main,head]=await Promise.all([gh(e,'/commits/main'),gh(e,'/commits/'+x.branch)])
 ok(main.sha===c.current_sha&&head.sha===x.head&&head.parents.length===1&&head.parents[0].sha===c.current_sha,'BASE_MISMATCH')
 let lineage=await digest([q.id,c.current_sha,p,v,p==='REPLAY'?q.result_id:null])
 // Keep one pending repair in its original attempt lineage after a release.
 // Only its spent attempt follows it. No results, leases or nonce are transferred.
 let repair=null
 if(c.phase===2&&p!=='REPLAY'&&v==='NORMAL'){
  repair=await one(e,`SELECT t.id,t.baseline,t.lineage,t.attempt,t.parent_result,t.state,b.policy
   FROM work_queue w JOIN subjects t ON t.claim=w.claim AND t.phase=w.phase
   JOIN baselines b ON b.sha=t.baseline
   WHERE w.claim=? AND w.phase=? AND w.state='REPAIR' AND w.lease IS NULL AND w.closed IS NULL
     AND t.variant='NORMAL' AND t.root=? AND t.semantic=?
   ORDER BY t.rowid DESC LIMIT 1`,q.id,p,q.root,q.semantic)
  if(repair){
   const original=policyFor(repair,q.id)
   const ready=p==='ADMIT'?(q.stage==='READY'||(q.stage==='ADMITTED'&&prev?.baseline!==c.current_sha)):q.stage==='ADMITTED'
   ok(ready&&q.spec_digest===a.spec_digest&&original&&
      await digest(original)===await digest(a)&&repair.attempt===1&&
      repair.parent_result===(dependency?.id??null)&&['FAILED','EXPIRED'].includes(repair.state)&&
      repair.lineage===await digest([q.id,repair.baseline,p,v,null]),'REPAIR_IDENTITY')
   lineage=repair.lineage
  }
 }
 const prevs=await all(e,'SELECT state,code,attempt FROM subjects WHERE lineage=? ORDER BY attempt DESC',lineage)
 if(repair)ok(prevs.length===1,'RETRY_EXHAUSTED')
 if(prevs.length)ok(prevs.length<2&&['FAILED','EXPIRED'].includes(prevs[0].state),'RETRY_EXHAUSTED')
 if(x.direction_key!==undefined)ok(c.phase===2&&v==='NORMAL'&&p!=='REPLAY'&&!prevs.length,'FIRST_ATTEMPT_REQUIRED')
 const ticket='T'+uuid(),seed=uuid()+uuid(),expires=now()+4800,commit=await hash(ticket+':'+seed)
 const cost=x.token_ceiling
 ok(Number.isSafeInteger(cost)&&cost>=2000&&cost<=40000,'TOKEN_ENVELOPE')
 const args=[ticket,q.id,q.root,q.semantic,p,v,x.branch,x.head,c.current_sha,p==='ADMIT'?null:prev?.subject_hash||null,dependency?.id||null,prevs.length+1,lineage,'B'+uuid(),commit,seed,cost,3600,'QUEUED',expires]
 const ops=[
 reserveFloor(e,q.root,q.id,p,v,cost),
 guard(e,'(SELECT phase FROM control WHERE id=1)=? AND (SELECT coalesce(result_id,?) FROM claims WHERE id=?)=?',c.phase,'-',q.id,q.result_id||'-'),
 sql(e,'INSERT INTO subjects(id,claim,root,semantic,phase,variant,branch,head,baseline,prior,parent_result,attempt,lineage,budget_id,seed_commit,seed,charge,cap,state,expires) VALUES('+args.map(()=>'?').join(',')+')',...args),
 sql(e,'INSERT INTO nonces(nonce_hash,task,expires) VALUES(?,?,?)',await hash(ticket),ticket,expires),
 event(e,ticket,'RESERVE',{phase:p,cap:cost,branch:x.branch})]
 if(repair)ops.unshift(guard(e,`EXISTS(SELECT 1 FROM work_queue w JOIN subjects s ON s.claim=w.claim AND s.phase=w.phase
  WHERE w.claim=? AND w.phase=? AND w.state='REPAIR' AND w.closed IS NULL AND w.lease IS NULL
  AND s.id=? AND s.lineage=? AND s.attempt=1 AND s.finished IS NOT NULL AND s.state IN ('FAILED','EXPIRED'))`,q.id,p,repair.id,lineage))
 if(p==='REPLAY')ops.unshift(guard(e,VALUE_REPLAY_SQL,a.id,a.spec_digest,q.result_id))
 if(c.phase===2&&v==='NORMAL'&&p!=='REPLAY'&&!prevs.length){
  const preview=await previewDirections(e.DB,{...c,policy:valueGate(c.policy).ranking})
  if(!preview.active)preview.plan.key=await digest([preview.plan,preview.fence,preview.ranked])
  if(x.direction_key!==undefined)ok(validateHex(x.direction_key),'BAD_DIRECTION_KEY')
  ops.push(...directionLeaseStatements(e.DB,preview,ticket,x.direction_key))
 }
 if(v==='NORMAL')ops.push(sql(e,"UPDATE work_queue SET lease=?,state='LEASED',phase=? WHERE claim=?",ticket,p,q.id))
 await e.DB.batch(ops)
 let dispatched
 try{dispatched=await gh(e,'/actions/workflows/verify.yml/dispatches',{ref:'main',inputs:{ticket}})}
 catch(err){
  if(err.business&&/HTTP_4/.test(err.business)){await fail(e,await getTask(e,ticket),'DISPATCH_'+err.business,null,0)}
  return json({ticket,issue:err.business||'DISPATCH_UNCERTAIN'},202)
 }
 const run=dispatched.workflow_run_id||dispatched.id
 if(run)await sql(e,"UPDATE subjects SET run=? WHERE id=? AND run IS NULL AND state='QUEUED'",String(run),ticket).run()
 return json({ticket,run:run?String(run):null,phase:p,expires},202)
}
async function prepare(req,e,c,x){
 const jwt=await oidc(req,e,c,'prepare'),t=await getTask(e,x.ticket)
 ok(t&&t.state==='QUEUED'&&t.baseline===c.current_sha&&t.expires>now(),'STALE_TICKET')
 const r=await gh(e,'/actions/runs/'+jwt.run_id)
 await checkRun(e,t,r)
 const [paths,priorSeeds,regressions]=await Promise.all([
 all(e,'SELECT path,oid,digest,mode FROM pinned_paths WHERE sha=? ORDER BY path',t.baseline),
 all(e,"SELECT id,seed FROM subjects WHERE claim=? AND state IN ('CERTIFIED','FAILED','EXPIRED') AND pre_hash IS NOT NULL AND semantic=? AND root=? ORDER BY id",t.claim,t.semantic,t.root),
 all(e,'SELECT g.* FROM regressions g JOIN results r ON r.id=g.origin JOIN claims q ON q.id=g.claim WHERE q.root=? AND r.active=1 ORDER BY g.id',t.root)])
 const earlier=t.variant==='STALE'?await one(e,"SELECT r.task FROM results r WHERE claim=? AND polarity='REFUTED' AND active=1",t.claim):null
 const meta={ticket:t.id,claim:t.claim,phase:t.phase,promotion:earlier?.task||t.id,reservation:t.charge,head:t.head,branch:t.branch,baseline:t.baseline,lease:t.budget_id,attempt:t.attempt,prior:t.prior,parent:t.parent_result,run:jwt.run_id,expires:t.expires,root:t.root,commit:t.seed_commit,manifest:c.manifest,paths,priorSeeds,regressions,wave:c.phase}
 ok(await digest(paths)===c.manifest,'BROKEN_MANIFEST')
 const pre=await digest(meta)
 await e.DB.batch([
 sql(e,'INSERT INTO oidc_uses(jti,subject,purpose) VALUES(?,?,?)',jwt.jti,t.id,'prepare'),
 guard(e,"EXISTS(SELECT 1 FROM nonces WHERE nonce_hash=? AND task=? AND used_by IS NULL AND expires>unixepoch()) AND (SELECT state FROM subjects WHERE id=?)='QUEUED'",await hash(t.id),t.id,t.id),
 sql(e,'UPDATE nonces SET used_by=?,used_at=unixepoch() WHERE task=?',jwt.run_id,t.id),
 sql(e,"UPDATE subjects SET state='RUNNING',run=?,pre_hash=? WHERE id=?",jwt.run_id,pre,t.id),
 event(e,t.id,'BOUND',{run:jwt.run_id,pre})])
 return json({meta,pre,seed:t.seed})
}
function validateBundle(t,c,x){
 const a=policyFor(c,t.claim),b=x.bundle,d=b.diff,k=b.kernel
 ok(b.ticket===t.id&&b.pre===t.pre_hash&&b.baseline===t.baseline&&b.head===t.head&&b.run===t.run&&b.claim===t.claim&&b.phase===t.phase&&b.manifest===c.manifest&&b.pins>27&&validateHex(b.subject),'BINDING_ERROR')
 ok(d.mismatches===0&&d.cases>=128&&d.mutants>=6&&d.coverage.every(x=>x>=32)&&d.coverage.length>=4&&d.witnessMatch&&d.source===a.source&&d.core===a.core&&validateHex(d.report)&&validateHex(d.trace)&&validateHex(d.inputs),'DIFF_INCOMPLETE')
 ok(k.comparator===0&&k.check===0&&k.paranoid===true&&k.version==='4.37.0'&&k.sandbox===true&&k.axioms===true&&k.targets.includes(t.phase==='ADMIT'?'Task.admit':t.phase==='PROVE'?'Task.prove':t.phase==='REPLAY'?'Task.replay':'Task.refute')&&k.vectors===d.cases&&k.input_hash===d.inputs,'KERNEL_INCOMPLETE')
 if(a.decomposition){
  const d=a.decomposition
  ok(b.route_digest===a.route_digest&&k.targets.includes(d.compose)&&
     (t.phase==='ADMIT'||k.targets.includes('Task.assembled')&&k.targets.includes(d.target)&&
       d.branches.every(g=>g.lemmas.every(k0=>k.targets.includes(k0)))),'INCOMPLETE_COMPOSITION')
 }
 ok(b.roles.length===7&&new Set(b.roles.map(w=>w.role)).size===7&&new Set(b.roles.map(w=>w.principal)).size===7&&new Set(b.roles.map(w=>w.isolated_context)).size===7,'MISSING_ROLES')
 for(const w of b.roles){
  ok(w.schema==='receipt/2'&&w.aud==='fmw.registry'&&w.run_evidence===b.evidence&&w.decision==='PASS'&&w.scope===a.receiptScope&&w.subject_digest===b.subject&&!w.blocking.length&&validateHex(w.jti,32)&&Object.hasOwn(CHECKS,w.role),'BAD_RECEIPT')
  ok(w.checks.every(y=>y.status==='PASS'&&validateHex(y.evidence))&&w.checks.map(y=>y.id).sort().join(' ')===CHECKS[w.role].split(' ').sort().join(' '),'CHECK_FAILURE')
  ok(Date.parse(w.expires_at)>Date.now()&&Date.parse(w.issued_at)<=Date.now()+15000&&Date.parse(w.expires_at)-Date.parse(w.issued_at)<=1200000,'RECEIPT_TIMING')
 }
 ok(b.charge>0&&b.charge<=t.charge&&b.premises===a.premises&&b.spec===a.spec_digest,'CLAIM_MISMATCH')
}
async function seal(req,e,c,x){
 const jwt=await oidc(req,e,c,'seal'),t=await getTask(e,x.ticket)
 ok(t&&t.run===jwt.run_id&&t.baseline===c.current_sha&&t.expires>now()&&t.state==='RUNNING','STALE_TASK')
 const r=await gh(e,'/actions/runs/'+jwt.run_id)
 await checkRun(e,t,r)
 validateBundle(t,c,x)
 // A stale receipt is presented to the very same one-time promotion check, never a simulated failure.
 const signedNonce=await hash(x.promotion_ticket)
 const nonce=await one(e,'SELECT task,used_by,sealed_at,expires FROM nonces WHERE nonce_hash=?',signedNonce)
 if(!nonce||nonce.used_by!==jwt.run_id||nonce.task!==t.id||nonce.sealed_at||nonce.expires<=now()){
  await event(e,t.id,'SPENT_PROMOTION','nonce or subject mismatch').run()
  return json({error:'SPENT_PROMOTION'},409)
 }
 ok(t.variant==='NORMAL','NEGATIVE_CONTROL_ESCAPED')
 const b=x.bundle
 if(t.phase!=='ADMIT'){
  const prior=await one(e,"SELECT m.core_hash FROM subjects s JOIN manifests m ON m.task=s.id JOIN results r ON r.task=s.id AND r.active=1 WHERE s.subject_hash=? AND s.phase='ADMIT' AND s.baseline=? AND s.claim=?",t.prior,t.baseline,t.claim)
  ok(prior&&prior.core_hash===b.diff.manifestCore,'CHANGED_DIFF_RULES')
 }
 const ops=[guard(e,"EXISTS(SELECT 1 FROM nonces n JOIN subjects s ON s.id=n.task WHERE n.task=? AND n.nonce_hash=? AND n.used_by=? AND n.sealed_at IS NULL AND n.expires>unixepoch() AND s.state='RUNNING')",t.id,signedNonce,jwt.run_id),
 sql(e,'INSERT INTO oidc_uses(jti,subject,purpose) VALUES(?,?,?)',jwt.jti,t.id,'seal'),
 sql(e,"UPDATE subjects SET state='PENDING', subject_hash=?, reports=?,report_hash=? WHERE id=?",b.subject,J(b),await digest(b),t.id),
 sql(e,'UPDATE nonces SET sealed_at=unixepoch() WHERE task=?',t.id)]
 for(const w of b.roles){
  ops.push(sql(e,'INSERT INTO receipts(id,task,role,gate,reviewer,subject_hash,scope,evidence,payload,signature,verified,expires) VALUES(?,?,?,?,?,?,?,?,?,?,1,?)',w.jti,t.id,w.role,w.gate,w.principal,b.subject,w.scope,w.run_evidence,canonical(w),await sign(e,w.role,w),Math.floor(Date.parse(w.expires_at)/1000)))
 }
 const d=b.diff
 ops.push(sql(e,'INSERT INTO manifests(task,core_hash,run_hash,coverage,mutants,cases,mismatch,reference,witness,source,inputs) VALUES(?,?,?,?,?,?,?,?,?,?,?)',t.id,d.manifestCore,d.report,J(d.coverage),d.mutants,d.cases,0,d.reference,d.trace,d.source,d.inputs),
 event(e,t.id,'PENDING',{report:d.report,run:t.run}))
 await e.DB.batch(ops)
 return json({state:'PENDING',ticket:t.id},202)
}
const brief=t=>({ticket:t.id,claim:t.claim,phase:t.phase,variant:t.variant,state:t.state,run:t.run,code:t.code,jobs:t.job_state,expires:t.expires,summary:t.summary,attempt:t.attempt,head:t.head})
async function fail(e,t,code,jobs,elapsed){
 if(t.finished)return json(brief(t))
 const st=code==='TIMEOUT'?'EXPIRED':'FAILED',err=J(jobs||{}),spent=Math.min(t.cap,elapsed??t.cap)
 const ops=[guard(e,'(SELECT finished FROM subjects WHERE id=?) IS NULL',t.id),
 sql(e,'UPDATE subjects SET state=?,code=?,job_state=?,finished=unixepoch() WHERE id=?',st,code,err,t.id),
 sql(e,'UPDATE holds SET closed=unixepoch(),charged_cpu=? WHERE task=?',spent,t.id),event(e,t.id,code,{jobs})]
 if(t.variant==='NORMAL'){
  const bounded=t.attempt>=2
  ops.push(sql(e,'UPDATE work_queue SET lease=NULL,state=?,closed=? WHERE lease=?',bounded?'OPEN':'REPAIR',bounded?now():null,t.id))
  if(bounded)ops.push(sql(e,"UPDATE claims SET stage='OPEN',reason=?,updated=unixepoch() WHERE id=? AND result_id IS NULL",code,t.claim),
   sql(e,"UPDATE budgets SET no_gain=no_gain+1 WHERE root=?",t.root))
 }
 await e.DB.batch(ops)
 return json(brief(await getTask(e,t.id)))
}
function releaseChildren(e,baseline,parent,polarity){
 return sql(e,`UPDATE work_queue SET state='QUEUED' WHERE state='DEPENDENCY' AND phase='ADMIT'
    AND closed IS NULL AND lease IS NULL AND claim IN (
    SELECT r.child FROM routes r JOIN claims p ON p.id=r.parent
    JOIN claims q ON q.id=r.child AND q.root=p.root AND q.stage='READY'
    JOIN results v ON v.id=p.result_id AND v.claim=p.id AND v.semantic=p.semantic AND v.active=1
    JOIN control k ON k.id=1 JOIN baselines b ON b.sha=k.current_sha
    JOIN json_each(b.policy, '$.claims') j ON json_extract(j.value,'$.id')=r.child
    WHERE b.sha=? AND r.parent=? AND r.relation<>'FORMALIZES' AND json_extract(j.value,'$.parent')=r.parent
     AND json_extract(j.value,'$.requires')=v.polarity AND p.stage=v.polarity AND v.polarity=?)`,baseline,parent,polarity)
}
function recordReplays(e,task,replays){
 return sql(e,`INSERT INTO replays(task,regression,disposition,evidence)
   SELECT ?,json_extract(value,'$.id'),json_extract(value,'$.outcome'),json_extract(value,'$.evidence') FROM json_each(?)`,task,J(replays))
}
async function finish(e,c,t,elapsed){
 const b=JSON.parse(t.reports),a=policyFor(c,t.claim)
 validateBundle(t,c,{bundle:b})
 ok(t.variant==='NORMAL'&&t.state==='PENDING'&&await digest(b)===t.report_hash,'BAD_SEAL')
 const roles=await all(e,'SELECT role,payload,signature FROM receipts WHERE task=? AND expires>unixepoch() AND consumed IS NULL',t.id)
 ok(roles.length===7,'RECEIPT_EXPIRED')
 for(const r of roles)ok(r.signature===await sign(e,r.role,JSON.parse(r.payload))&&r.payload===canonical(b.roles.find(w=>w.role===r.role)),'RECEIPT_CORRUPT')
 const solved=['PROVE','REFUTE'].includes(t.phase),res={ADMIT:'ADMITTED',REFUTE:'REFUTED',PROVE:'PROVED',REPLAY:'REPLAYED'}[t.phase]
 const op=res==='PROVED'?'REFUTED':'PROVED'
 const opposed=solved?await one(e,'SELECT id FROM results WHERE semantic=? AND active=1 AND polarity=?',t.semantic,op):null
 const rid='R'+uuid(),summary=solved?a.summary:res==='REPLAYED'?'原有失败路径已重新核对':'准入、作用域和可达性检查通过'
 const ops=[guard(e,"EXISTS(SELECT 1 FROM subjects JOIN control ON control.id=1 WHERE subjects.id=? AND subjects.state='PENDING' AND subjects.finished IS NULL AND subjects.expires>unixepoch() AND subjects.baseline=control.current_sha AND subjects.report_hash=?)",t.id,t.report_hash)]
 if(t.parent_result)ops.push(guard(e,'EXISTS(SELECT 1 FROM results WHERE id=? AND active=1)',t.parent_result))
 if(t.prior)ops.push(guard(e,"EXISTS(SELECT 1 FROM results r JOIN subjects s ON r.task=s.id WHERE s.subject_hash=? AND r.active=1 AND r.polarity='ADMITTED')",t.prior))
 if(solved&&!opposed)ops.push(guard(e,'NOT EXISTS(SELECT 1 FROM results WHERE semantic=? AND active=1 AND polarity=?)',t.semantic,op))
 ops.push(sql(e,"UPDATE subjects SET job_state='ALL_GREEN' WHERE id=?",t.id),
  sql(e,'INSERT INTO results(id,task,claim,polarity,scope,semantic,kernel,reference,runner_sec) VALUES(?,?,?,?,?,?,?,?,?)',rid,t.id,t.claim,res,a.scope,t.semantic,J(b.kernel),b.diff.report,elapsed),
  sql(e,"UPDATE receipts SET consumed=unixepoch() WHERE task=?",t.id),
  sql(e,"UPDATE subjects SET state=?,code=?,summary=?,finished=unixepoch() WHERE id=?",opposed?'CONFLICT':'CERTIFIED',res,summary,t.id),
  sql(e,"UPDATE holds SET closed=unixepoch(),charged_cpu=? WHERE task=?",Math.min(t.cap,elapsed),t.id))
 if(opposed){
  const affected="WITH RECURSIVE affected(id) AS (SELECT id FROM claims WHERE semantic=? UNION SELECT child FROM routes JOIN affected ON parent=affected.id) "
  ops.push(sql(e,'INSERT INTO conflicts(semantic,old_id,new_id) VALUES(?,?,?)',t.semantic,opposed.id,rid),
   sql(e,affected+"UPDATE results SET active=0 WHERE claim IN affected",t.semantic),
   sql(e,affected+"UPDATE claims SET stage='CONFLICT',reason='contradiction' WHERE id IN affected",t.semantic),
   sql(e,affected+"UPDATE work_queue SET state='CONFLICT',lease=NULL WHERE claim IN affected",t.semantic),
   sql(e,'UPDATE digests SET live=0 WHERE result IN (SELECT id FROM results WHERE active=0)'),event(e,t.id,'CONFLICT',opposed.id))
 }else if(t.phase==='ADMIT'){
  ops.push(sql(e,"UPDATE claims SET stage='ADMITTED',admitted=?,reason=NULL,updated=unixepoch() WHERE id=?",rid,t.claim),
  sql(e,`UPDATE work_queue SET state=CASE WHEN EXISTS(
   SELECT 1 FROM subjects z WHERE z.claim=work_queue.claim AND z.phase=? AND z.variant='NORMAL'
   AND z.semantic=? AND z.root=? AND z.attempt=1 AND z.finished IS NOT NULL AND z.state IN ('FAILED','EXPIRED'))
   THEN 'REPAIR' ELSE 'QUEUED' END,phase=?,lease=NULL WHERE claim=?`,a.goal,t.semantic,t.root,a.goal,t.claim))
 }else{
  if(solved){
   ops.push(sql(e,'UPDATE claims SET stage=?,result_id=?,reason=NULL,updated=unixepoch() WHERE id=?',res,rid,t.claim),
   releaseChildren(e,t.baseline,t.claim,res),
   sql(e,'UPDATE budgets SET no_gain=0 WHERE root=?',t.root))
   if(res==='REFUTED')ops.push(sql(e,"INSERT INTO regressions(id,claim,origin,trace_hash,expected,github_blob,summary) VALUES(?,?,?,?,'STILL_BAD',?,?)",'C'+uuid(),t.claim,rid,b.diff.trace,t.head+':submission/vectors.json',a.summary))
   if(b.proposal?.length){
    ok(c.phase===2&&b.proposal.length<=4,'PROPOSAL_WAVE')
    ops.push(...await proposalOps(e,t,b.proposal))
   }
   if(a.digest)ops.push(sql(e,"INSERT INTO digests(id,result,kind,name,body,next_move) VALUES(?,?,?,?,?,?)",'D'+uuid(),rid,res,a.digest.name,a.summary,a.digest.next))
  }
  if(b.replays?.length)ops.push(recordReplays(e,t.id,b.replays))
  ops.push(sql(e,"UPDATE work_queue SET state='DONE',closed=unixepoch(),lease=NULL WHERE claim=?",t.claim))
 }
 ops.push(event(e,t.id,'FINAL',{result:rid,polarity:res,elapsed}))
 await e.DB.batch(ops)
 return json(brief(await getTask(e,t.id)))
}
async function sync(e,c,id){
 let t=await getTask(e,id)
 ok(t,'UNKNOWN_TICKET',404)
 if(t.finished)return json(brief(t))
 if(t.expires<=now())return fail(e,t,'TIMEOUT')
 if(!t.run){
  const list=await gh(e,'/actions/workflows/verify.yml/runs?branch=main&event=workflow_dispatch&per_page=50')
  const runs=list.workflow_runs.filter(r=>r.display_title==='verify/'+id)
  if(!runs.length)return json(brief(t))
  ok(runs.length===1,'RUN_COLLISION')
  await checkRun(e,t,runs[0])
  await sql(e,'UPDATE subjects SET run=? WHERE id=? AND run IS NULL AND finished IS NULL',String(runs[0].id),t.id).run()
  t=await getTask(e,id)
 }
 const r=await gh(e,'/actions/runs/'+t.run)
 await checkRun(e,t,r)
 if(r.status!=='completed')return json({...brief(t),remote:r.status})
 t=await getTask(e,id)
 if(t.finished)return json(brief(t))
 const jobs=(await gh(e,'/actions/runs/'+t.run+'/attempts/1/jobs?per_page=50')).jobs
 const by=Object.fromEntries(jobs.map(j=>[j.name,j.conclusion]))
 const elapsed=jobs.reduce((n,v)=>n+Math.max(0,Math.ceil((Date.parse(v.completed_at)-Date.parse(v.started_at))/1000)||0),0)
 const names=['PREPARE','DIFF','KERNEL','SEAL']
 const complete=r.conclusion==='success'&&jobs.length===4&&names.every(n=>by[n]==='success')&&jobs.every(j=>j.head_sha===t.baseline&&String(j.run_id)===t.run&&j.status==='completed')
 if(!complete){
  const failed=jobs.find(q=>q.conclusion==='failure'),step=failed?.steps?.find(z=>z.conclusion==='failure')?.name
  const stale=await one(e,"SELECT 1 AS hit FROM events WHERE kind='SPENT_PROMOTION' AND task=?",t.id)
  let why='RED_'+(failed?.name||String(r.conclusion).toUpperCase())
  if(r.conclusion==='failure'&&step==='Check immutable tree'&&failed.name==='PREPARE')why='PIN_MISMATCH'
  if(r.conclusion==='failure'&&step==='Check candidate grammar'&&failed.name==='KERNEL')why='UNAPPROVED_PROOF'
  if(stale&&r.conclusion==='failure'&&failed?.name==='SEAL'&&step==='Request one-time promotion')why='SPENT_PROMOTION'
  if(r.conclusion==='failure'&&step==='Replay independent references'&&failed.name==='DIFF')why='REFERENCE_REJECTED'
  return fail(e,t,why,{...by,failedStep:step||null},elapsed)
 }
 if(t.state!=='PENDING'||t.variant!=='NORMAL'||elapsed>t.cap)return fail(e,t,'MISSING_OR_INVALID_SEAL',by,elapsed)
 if(c.current_sha!==t.baseline||(await gh(e,'/commits/main')).sha!==t.baseline)return fail(e,t,'STALE_BASELINE',by,elapsed)
 return finish(e,c,t,elapsed)
}
async function gate(e,c,x){
 const v=await all(e,"SELECT s.variant,s.code,s.run,s.state,s.id,r.id AS result FROM subjects s LEFT JOIN results r ON s.id=r.task AND r.active=1 WHERE s.claim='ST' AND s.baseline=? AND s.finished IS NOT NULL",c.current_sha)
 const checks={SORRY:'UNAPPROVED_PROOF',TAMPER:'PIN_MISMATCH',STALE:'SPENT_PROMOTION'}
 const positive=v.find(y=>y.state==='CERTIFIED'&&y.code==='REFUTED'&&y.variant==='NORMAL'&&y.result)
 ok(c.phase===1&&positive&&v.some(y=>y.code==='ADMITTED'&&y.result)&&x.result===positive.result&&x.ui===await hash(positive.result+':'+policyFor(c,'ST').summary),'POSITIVE_OR_UI_MISSING')
 const evidence={positive:positive.run,ui:x.ui}
 for(const [k,z] of Object.entries(checks)){
  const neg=v.find(y=>y.variant===k&&y.code===z&&y.state==='FAILED'&&!y.result)
  ok(neg&&x.red?.[k]===neg.run,'MISSING_RED_'+k);evidence[k]=neg.run
 }
 await e.DB.batch([guard(e,"NOT EXISTS(SELECT 1 FROM subjects WHERE state IN "+RUNNING+") AND NOT EXISTS(SELECT 1 FROM conflicts WHERE active=1) AND NOT EXISTS(SELECT 1 FROM results r JOIN subjects s ON s.id=r.task WHERE s.variant!='NORMAL') AND (SELECT phase FROM control WHERE id=1)=1"),sql(e,"INSERT INTO observations VALUES(?,?,?,?,?,unixepoch())",uuid(),'PHASE1',positive.id,positive.result,J(evidence)),sql(e,'UPDATE control SET phase=2 WHERE id=1'),event(e,null,'GATE_OPEN',evidence)])
 return json({phase:2,evidence})
}

function cleanNote(a){
 ok(typeof a==='string'&&a.trim().length>0&&a.length<=280&&!/(?:gh[pousr]_|github_pat_|cfat_|PRIVATE KEY|[\u0000-\u0008\u000b-\u001f])/i.test(a),'INVALID_NOTE',422)
 return a.trim()
}
async function browserOwner(req,e){
 const token=(req.headers.get('Cookie')||'').match(/(?:^|;\s*)__Host-mw=([0-9a-f]{64})(?:;|$)/)?.[1]
 if(!token)return null
 return one(e,'SELECT approved,expires FROM sessions WHERE hash=? AND expires>unixepoch() AND approved IS NOT NULL',await hash(token))
}
async function note(req,e,c,x){
 ok(req.headers.get('origin')===e.ORIGIN&&await browserOwner(req,e),'OWNER_REQUIRED',403)
 if(x.revoke!==undefined){
  ok(validateHex(x.revoke,32),'INVALID_DIRECTION')
  await e.DB.batch([guard(e,"EXISTS(SELECT 1 FROM directives WHERE id=? AND status='RECORDED' AND until_wave=(SELECT wave+1 FROM control WHERE id=1))",x.revoke),
    sql(e,REVOKE_DIRECTION_SQL,x.revoke),event(e,null,'DIRECTION_REVOKED',x.revoke)])
  return json({revoked:x.revoke})
 }
 const s=cleanNote(x.body),limits=interpretDirection(s,valueGate(c.policy).ranking),id=uuid()
 await e.DB.batch([sql(e,RECORD_DIRECTION_SQL,id,s,J(limits),c.current_sha),
   event(e,null,'DIRECTION',{id,source:'OWNER',baseline:c.current_sha})])
 return json({id,limits},201)
}
const {archiveAck,archiveStatus}=makeArchiveAPI({gh,checkRun,sql,one,all,ok,json,hash,canonical,validateHex,RID,CHECKS})
// Read-only public projection. Never serialize a subject, report or receipt wholesale.
const publicResultSQL = `
 SELECT r.id,r.claim,r.polarity,r.scope,r.active,r.verified_at,r.runner_sec,
        ev.commit_sha AS archive_commit,s.run,s.head,s.baseline,s.phase,s.state,s.variant,s.job_state,s.attempt,s.summary,
        s.subject_hash,s.report_hash,s.prior,s.parent_result,c.spec_digest,
        m.core_hash,m.run_hash,m.cases,m.mutants,m.mismatch,m.coverage,m.reference,
        m.witness AS trace_hash,m.source,m.inputs,
        json_extract(r.kernel,'$.source') AS kernel_hash,
        json_extract(r.kernel,'$.reports.comparator') AS comparator_hash,
        json_extract(r.kernel,'$.reports.check') AS check_hash,
        json_extract(r.kernel,'$.version') AS lean_version,
        (SELECT json_group_array(json_object(
           'role',w.role,'gate',w.gate,'scope',w.scope,'verified',w.verified,
           'consumed',w.consumed,'evidence',w.evidence,'bound',w.subject_hash=s.subject_hash))
         FROM receipts w WHERE w.task=r.task) AS reviews
 FROM results r
 JOIN subjects s ON s.id=r.task AND s.claim=r.claim
 JOIN claims c ON c.id=r.claim
 LEFT JOIN manifests m ON m.task=s.id LEFT JOIN evidence_archives ev ON ev.task=s.id`
function publicResult(row){
 const v={...row,reviews:JSON.parse(row.reviews||'[]'),coverage:JSON.parse(row.coverage||'[]')}
 v.reviews.sort((a,b)=>a.role.localeCompare(b.role))
 v.roles=v.reviews.filter(w=>w.verified===1&&w.bound===1&&w.consumed&&w.evidence===v.run_hash).length
 const issues=[], G='https://github.com/'+REPO
 const goal={ADMIT:'ADMITTED',PROVE:'PROVED',REFUTE:'REFUTED',REPLAY:'REPLAYED'}
 if(v.variant!=='NORMAL'||v.job_state!=='ALL_GREEN'||goal[v.phase]!==v.polarity||
    !(v.state==='CERTIFIED'||(v.state==='CONFLICT'&&v.active===0)))issues.push('STATE')
 if(v.roles!==7||v.reviews.length!==7||new Set(v.reviews.map(w=>w.role)).size!==7||
    v.reviews.some(w=>!Object.hasOwn(CHECKS,w.role)))issues.push('RECEIPTS')
 if(v.mismatch!==0||!(v.cases>=128&&v.mutants>=6&&Array.isArray(v.coverage)&&
    v.coverage.length>=4&&v.coverage.every(n=>Number.isSafeInteger(n)&&n>=32)))issues.push('DIFF')
 for(const k of ['subject_hash','report_hash','spec_digest','core_hash','run_hash','reference',
    'trace_hash','source','inputs','kernel_hash','comparator_hash','check_hash']){
   if(!validateHex(v[k]))issues.push(k)
 }
 if(!/^R[0-9a-f]{32}$/.test(v.id)||!/^[A-Z][A-Z0-9_-]{1,40}$/.test(v.claim)||
    !validateHex(v.head,40)||!validateHex(v.baseline,40)||!/^\d+$/.test(v.run))issues.push('LINK')
 else{
   const candidate=G+'/blob/'+v.head+'/submission/',base=G+'/blob/'+v.baseline+'/control/'
   v.links={...(validateHex(v.archive_commit,40)?{archive:G+'/tree/'+v.archive_commit+'/evidence'}:{}),result:'/#result='+v.id,evidence:'/api/evidence/'+v.id,run:G+'/actions/runs/'+v.run,
     candidate:G+'/commit/'+v.head,baseline:G+'/commit/'+v.baseline,
     spec:base+'spec/'+v.claim+'.json',bindings:base+'bindings/'+v.claim+'.json',
     sources:base+'sources.json',obligations:base+'obligations.json',
     admission:candidate+'Admission.lean',model:candidate+'Model.lean',vectors:candidate+'vectors.json',
     ...(v.phase==='ADMIT'?{}:{proof:candidate+'Proof.lean'})}
 }
 v.issues=issues
 return v
}
async function publicEvidence(e,id){
 ok(/^R[0-9a-f]{32}$/.test(id),'NO_EVIDENCE',404)
 const item=await one(e,publicResultSQL+' WHERE r.id=?',id)
 ok(item,'NO_EVIDENCE',404)
 // Historical IDs remain addressable. active=0 means this result is no longer in force.
 return json({schema:'evidence/1',asof:now(),result:publicResult(item)})
}
const publicCountsSQL=`
 SELECT
 (SELECT count(*) FROM pinned_paths WHERE sha=(SELECT current_sha FROM control)) AS paths,
 (SELECT count(*) FROM evidence_archives) AS archived,
 (SELECT count(*) FROM conflicts WHERE active=1) AS conflicts,
 (SELECT count(*) FROM directives) AS notes,
 (SELECT count(*) FROM claims) AS nodes,
 (SELECT count(*) FROM routes) AS links,
 (SELECT count(*) FROM budgets) AS budgets,
 (SELECT count(*) FROM work_queue) AS queue,
 (SELECT count(*) FROM subjects) AS runs,
 (SELECT count(*) FROM subjects WHERE state IN ('QUEUED','RUNNING','PENDING')) AS busy,
 (SELECT count(*) FROM subjects WHERE state='PENDING') AS pending,
 (SELECT count(*) FROM subjects WHERE state='CERTIFIED') AS certified,
 (SELECT count(*) FROM results) AS results,
 (SELECT count(*) FROM results WHERE active=1) AS proofs,
 (SELECT count(*) FROM results WHERE active=0) AS withdrawn,
 (SELECT count(*) FROM results WHERE active=1 AND polarity='ADMITTED') AS admitted,
 (SELECT count(*) FROM results WHERE active=1 AND polarity='PROVED') AS proved,
 (SELECT count(*) FROM results WHERE active=1 AND polarity='REFUTED') AS refuted,
 (SELECT count(*) FROM results WHERE active=1 AND polarity='REPLAYED') AS replayed,
 (SELECT count(*) FROM receipts WHERE consumed IS NOT NULL) AS receipts,
 (SELECT count(*) FROM receipts w JOIN results r ON r.task=w.task WHERE r.active=1 AND w.consumed IS NOT NULL) AS activeReceipts,
 (SELECT count(*) FROM replays) AS replays,
 (SELECT count(*) FROM observations) AS controls,
 (SELECT count(*) FROM regressions g JOIN results r ON r.id=g.origin WHERE r.active=1) AS counterexamples,
 (SELECT count(*) FROM regressions g JOIN results r ON r.id=g.origin WHERE r.active=0) AS withdrawnCases,
 (SELECT count(*) FROM digests d JOIN results r ON r.id=d.result WHERE d.live=1 AND r.active=1) AS digests`
function publicArchive(data,full){
 const c=data.counts,issues=[],truncated=[]
 if(full&&(![1,2].includes(data.phase)||!validateHex(data.baseline,40)||!(c.paths>27)))issues.push('BASELINE')
 const keys=['nodes','links','runs','budgets','queue','digests','proofs','withdrawn',
   'controls','counterexamples','withdrawnCases','replays']
 for(const key of keys){
   if(data[key].length<c[key])truncated.push(key)
   if(data[key].length>c[key]||!Number.isSafeInteger(c[key]))issues.push('COUNT_'+key)
 }
 const allResults=[...data.proofs,...data.withdrawn]
 const byId=new Map(allResults.map(r=>[r.id,r]))
 const bySubject=new Map(allResults.map(r=>[r.subject_hash,r]))
 if(byId.size!==allResults.length)issues.push('DUPLICATE_RESULT')
 if(bySubject.size!==allResults.length)issues.push('DUPLICATE_SUBJECT')
 for(const r of allResults)if(r.issues.length)issues.push(r.id)
 if(c.results!==c.proofs+c.withdrawn||c.proofs!==c.admitted+c.proved+c.refuted+c.replayed||
    c.activeReceipts!==7*c.proofs||c.receipts!==7*c.results)issues.push('TOTALS')
 for(const kind of ['admitted','proved','refuted','replayed']){
   if(data.proofs.filter(r=>r.polarity===kind.toUpperCase()).length!==c[kind])issues.push('POLARITY_'+kind)
 }
 for(const n of data.nodes){
   if(FINAL.includes(n.stage)||n.stage==='ADMITTED'){
     const p=byId.get(n.stage==='ADMITTED'?n.admitted:n.result_id)
     if(!p?.active||p.claim!==n.id||p.polarity!==n.stage)issues.push('CLAIM_'+n.id)
   }
 }
 for(const g of [...data.counterexamples,...data.withdrawnCases]){
   const r=byId.get(g.origin)
   if(!r||r.claim!==g.claim||r.polarity!=='REFUTED'||r.trace_hash!==g.trace_hash)issues.push('REGRESSION_'+g.id)
 }
 const origins=new Set(data.counterexamples.map(g=>g.origin))
 if(origins.size!==c.refuted||data.counterexamples.length!==c.refuted||
    data.proofs.some(r=>r.polarity==='REFUTED'&&!origins.has(r.id)))issues.push('REFUTATION_COVERAGE')
 for(const d of data.digests){
   const r=byId.get(d.id)
   if(!r?.active||r.claim!==d.claim||r.polarity!==d.kind)issues.push('DIGEST_'+d.id)
 }
 if(full){
   const certified=data.runs.filter(t=>t.state==='CERTIFIED')
   if(certified.length!==c.certified||certified.some(t=>byId.get(t.result_id)?.run!==t.run))issues.push('CERTIFIED')
   if(allResults.length!==c.results)issues.push('RESULTS')
   const bound=new Map(data.runs.filter(t=>t.result_id).map(t=>[t.result_id,t]))
   if(bound.size!==allResults.length)issues.push('RUN_COVERAGE')
   for(const r of allResults){
     const t=bound.get(r.id)
     if(!t?.finished||t.run!==r.run||t.claim!==r.claim||t.code!==r.polarity||t.state!==r.state||
        t.active!==r.active||t.phase!==r.phase)issues.push('RUN_'+r.id)
     if(r.phase!=='ADMIT'){
       const prior=bySubject.get(r.prior)
       if(prior?.polarity!=='ADMITTED'||prior.claim!==r.claim||prior.baseline!==r.baseline||
          prior.core_hash!==r.core_hash||(r.active&&!prior.active))issues.push('PRIOR_'+r.id)
     }
     if(r.parent_result){
       const parent=byId.get(r.parent_result)
       if(!parent||(r.active&&!parent.active)||
          !data.links.some(l=>l.parent===parent.claim&&l.child===r.claim))issues.push('PARENT_'+r.id)
     }
   }
   const cases=new Map([...data.counterexamples,...data.withdrawnCases].map(g=>[g.id,g]))
   for(const x of data.replays){
     const g=cases.get(x.regression),r=byId.get(x.result)
     if(!g||!r||g.trace_hash!==x.evidence||r.trace_hash!==x.evidence||
        x.disposition!==(g.claim===r.claim?'STILL_BAD':'SOURCE_REPLAYED'))issues.push('REPLAY_'+x.result)
   }
 }
 return {schema:'archive/1',full,complete:full&&!truncated.length&&!issues.length,truncated,issues}
}
async function view(e,c,full=false){
 const limit=n=>full?'':' LIMIT '+n
 const regressionSQL='SELECT g.id,g.claim,g.origin,g.summary,g.trace_hash,g.created FROM regressions g JOIN results r ON r.id=g.origin WHERE r.active='
 const queries={
  meta:'SELECT phase,current_sha FROM control WHERE id=1',
  nodes:`SELECT q.id,q.root,q.title,q.question,q.anchor,q.scope,q.priority,q.stage,q.result_id,q.reason,q.updated,
    q.spec_digest,q.admitted,d.id AS formal_id,d.stage AS formal_stage,
    EXISTS(SELECT 1 FROM results v JOIN subjects t ON t.id=v.task JOIN control k ON k.id=1
     WHERE v.id=q.admitted AND v.claim=q.id AND v.active=1 AND v.polarity='ADMITTED' AND t.baseline=k.current_sha) AS admission_current
   FROM claims q LEFT JOIN routes r ON r.parent=q.id AND r.relation='FORMALIZES'
   LEFT JOIN claims d ON d.id=r.child ORDER BY q.priority DESC,q.id`,
  tracking:`SELECT s.claim,s.phase,s.variant,s.state,s.attempt,s.created,s.finished,s.baseline,s.expires,s.charge,s.cap
   FROM subjects s JOIN control c ON c.id=1
   WHERE (s.baseline=c.current_sha AND s.variant='NORMAL') OR s.state IN ${RUNNING}
   ORDER BY s.created DESC,s.id DESC`,
  // Read each archived policy once, regardless of how many admissions it pinned.
  historicalDecompositions:`WITH pins AS (
    SELECT r.id AS admission,r.claim,s.baseline
    FROM evidence_archives ev JOIN results r ON r.id=ev.result AND r.task=ev.task
    JOIN subjects s ON s.id=r.task AND s.claim=r.claim
    WHERE r.active=1 AND r.polarity='ADMITTED' AND s.baseline<>(SELECT current_sha FROM control WHERE id=1))
   SELECT p.admission,p.baseline,
    json_extract(i.value,'$.decomposition') AS plan,json_extract(i.value,'$.route_digest') AS route_digest,
    json_extract(i.value,'$.root') AS root,json_extract(i.value,'$.spec_digest') AS spec_digest,
    json_extract(i.value,'$.goal') AS goal,json_extract(i.value,'$.live') AS live
   FROM baselines b CROSS JOIN json_each(b.policy,'$.claims') i
   CROSS JOIN pins p ON p.baseline=b.sha AND p.claim=json_extract(i.value,'$.id')
   WHERE b.sha IN (SELECT baseline FROM pins) AND json_type(i.value,'$.decomposition')='object'`,
  provenance:STRATEGY_PROVENANCE_SQL,
  links:'SELECT parent,child,relation,back FROM routes ORDER BY parent,child',
  runs:`SELECT s.claim,s.phase,s.variant,s.run,s.baseline,s.state,s.code,s.created,s.finished,s.attempt,r.id AS result_id,r.active
        FROM subjects s LEFT JOIN results r ON r.task=s.id
        ORDER BY (s.state IN ('QUEUED','RUNNING','PENDING')) DESC,s.created DESC,s.id DESC`+limit(45),
  budgets:'SELECT root,token_limit,cpu_limit,tokens_spent,cpu_spent,token_hold,cpu_hold,no_gain,blocked,hard_end FROM budgets ORDER BY root',
  digests:'SELECT d.kind,d.name,d.body,d.next_move,d.created,r.claim,r.id FROM digests d JOIN results r ON r.id=d.result WHERE d.live=1 AND r.active=1 ORDER BY d.created DESC,d.id DESC',
  proofs:publicResultSQL+' WHERE r.active=1 ORDER BY r.verified_at DESC,r.id',
  withdrawn:publicResultSQL+' WHERE r.active=0 AND '+(full?'1':'0')+' ORDER BY r.verified_at DESC,r.id',
  controls:'SELECT kind,created FROM observations ORDER BY created DESC,id'+limit(4),
  counterexamples:regressionSQL+'1 ORDER BY g.created DESC,g.id',
  withdrawnCases:regressionSQL+'0 AND '+(full?'1':'0')+' ORDER BY g.created DESC,g.id',
  replays:'SELECT r.id AS result,g.regression,g.disposition,g.evidence FROM replays g JOIN results r ON r.task=g.task ORDER BY r.verified_at DESC,r.id,g.regression'+limit(20),
  queue:'SELECT claim,state,rank,phase FROM work_queue ORDER BY rank DESC,claim',
  counts:publicCountsSQL
 }
 // Re-read the control row alongside all sets. A prior routed request can straddle a new baseline.
 const batch=await e.DB.batch(Object.values(queries).map(q=>sql(e,q)))
 const parts=Object.fromEntries(Object.keys(queries).map((name,i)=>[name,batch[i].results]))
 const {meta,counts,proofs,withdrawn,provenance,...rows}=parts
 const state={phase:meta[0]?.phase||0,baseline:meta[0]?.current_sha||null,asof:now(),
   ...rows,counts:counts[0],proofs:proofs.map(publicResult),withdrawn:withdrawn.map(publicResult)}
 ok(state.baseline===c.current_sha,'SNAPSHOT_MOVED')
 const fields='id root live goal parent relation requires formalizes lead_digest spec_digest route_digest'.split(' ')
 const catalog=JSON.parse(c.policy).claims.map(a=>Object.fromEntries(fields.map(k=>[k,a[k]])))
 state.catalog=catalog
 const gate=valueGate(c.policy)
 state.assessments=gate.assessments
 state.assessment_mode=gate.mode
 state.decompositions=JSON.parse(c.policy).claims.filter(a=>a.decomposition).map(a=>({
   ...a.decomposition,route_digest:a.route_digest,baseline:c.current_sha
 }))
 state.historicalDecompositions=state.historicalDecompositions.map(({plan,...pin})=>({...JSON.parse(plan),...pin}))
 state.archive=publicArchive(state,full)
 const {cards,choices,leads}=synthesizeStrategy({...state,provenance},JSON.parse(c.policy),{baseline:c.current_sha})
 const eligible=new Set(gate.ranking.claims.map(i=>i.id))
 state.strategy={cards,choices:choices.filter(x=>eligible.has(x.claim)),leads}
 return state
}
const shell=/*HTML_BUNDLE*/''
function page(data){
 const nonce=uuid(),initial=J(data).replaceAll('<','\\u003c')
 return new Response(shell.replaceAll('@@NONCE@@',nonce).replace('@@DATA@@',()=>initial),{headers:{
 'Content-Type':'text/html; charset=utf-8','Content-Security-Policy':"default-src 'none'; connect-src 'self'; script-src 'nonce-"+nonce+"'; style-src 'nonce-"+nonce+"'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'; form-action 'none'",
 'Cache-Control':'no-store','X-Content-Type-Options':'nosniff','Referrer-Policy':'no-referrer','Permissions-Policy':'camera=(), geolocation=(), microphone=()'}})
}
async function route(req,e){
 const url=new URL(req.url),p=url.pathname
 ok(url.origin===e.ORIGIN,'BAD_ORIGIN',403)
 if(req.method==='GET'&&p==='/health')return json({ready:!!(await one(e,'SELECT 1 AS ok FROM sqlite_master WHERE name=?','subjects')),version:4})
 const c=await control(e)
 if(req.method==='GET'){
  if(p==='/')return page(await view(e,c))
  if(p==='/api/state')return json(await view(e,c,url.searchParams.get('archive')==='1'))
  if(p.startsWith('/api/evidence/'))return publicEvidence(e,p.slice('/api/evidence/'.length))
  if(p==='/api/directions'){
   ok(c&&await browserOwner(req,e),'OWNER_REQUIRED',403)
   const rows=await all(e,PENDING_DIRECTIONS_SQL,c.wave+1)
   return json({wave:c.wave+1,pending:rows.map(r=>({id:r.id,limits:JSON.parse(r.weight)}))})
  }
  if(p==='/api/me')return json({owner:!!await browserOwner(req,e)})
  if(p==='/favicon.ico')return new Response(null,{status:204})
  ok(false,'NO_PATH',404)
 }
 ok(req.method==='POST'&&req.headers.get('Content-Type')?.startsWith('application/json'),'JSON_POST',405)
 const raw=await req.text();ok(raw.length<=400000,'BODY_LIMIT',413)
 const x=JSON.parse(raw)
 if(p==='/api/preflight'){await controller(req,e);const z=await gh(e,'/git/ref/heads/main');return json({commit:z.object.sha})}
 if(p==='/api/install'){await controller(req,e);return install(e,x,c)}
 ok(c,'BASELINE_PENDING',503)
 if(p==='/api/prepare')return prepare(req,e,c,x)
 if(p==='/api/seal')return seal(req,e,c,x)
 if(p==='/api/direction')return note(req,e,c,x)
 if(p==='/api/pair'){
  ok(req.headers.get('origin')===e.ORIGIN,'BAD_ORIGIN',403)
  const key=uuid()+uuid(),code=uuid()
  await e.DB.batch([sql(e,'DELETE FROM sessions WHERE expires<=unixepoch()'),guard(e,'(SELECT count(*) FROM sessions WHERE approved IS NULL)<64'),sql(e,'INSERT INTO sessions(hash,code,expires) VALUES(?,?,?)',await hash(key),code,now()+600)])
  return json({code},200,{'Set-Cookie':'__Host-mw='+key+'; Max-Age=1209600; Path=/; HttpOnly; Secure; SameSite=Strict'})
 }
 if(p==='/api/authorize'){
  const jwt=await oidc(req,e,c,'owner','owner')
  ok(validateHex(x.code,32),'BAD_LINK')
  await e.DB.batch([guard(e,'EXISTS(SELECT 1 FROM sessions WHERE code=? AND approved IS NULL AND expires>unixepoch())',x.code),sql(e,'INSERT INTO oidc_uses(jti,subject,purpose) VALUES(?,?,?)',jwt.jti,jwt.run_id,'owner'),sql(e,'UPDATE sessions SET code=NULL,approved=unixepoch(),expires=unixepoch()+1209600 WHERE code=?',x.code)])
  return json({paired:true})
 }
 await controller(req,e)
 if(p==='/api/archive-ack')return archiveAck(e,x)
 if(p==='/api/archive-status')return archiveStatus(e,x)
 if(p==='/api/rank'){
  ok(c.phase===2,'WAVE_LOCK')
  const {plan,ranked,fence,active}=await previewDirections(e.DB,{...c,policy:valueGate(c.policy).ranking})
  return json({baseline:plan.baseline,wave:plan.wave,active,key:active?plan.key:await digest([plan,fence,ranked]),ranked})
 }
 if(p==='/api/dispatch')return dispatch(e,c,x)
 if(p==='/api/sync')return sync(e,c,x.ticket)
 if(p==='/api/gate')return gate(e,c,x)
 if(p==='/api/tasks')return json({tasks:await all(e,'SELECT id,claim,phase,variant,run,branch,head,created,expires,state,code,attempt FROM subjects ORDER BY created DESC LIMIT 100'),next_wave:c.wave+1,directives:await all(e,PENDING_DIRECTIONS_SQL,c.wave+1)})
 if(p==='/api/inspection')return json({events:await all(e,'SELECT kind,detail,ts FROM events WHERE task=? ORDER BY ts',x.ticket),roles:await all(e,'SELECT role,scope,subject_hash,consumed,verified FROM receipts WHERE task=?',x.ticket),results:await all(e,'SELECT id,polarity,scope,active FROM results WHERE task=?',x.ticket)})
 ok(false,'NO_PATH',404)
}
export default {async fetch(req,e){
 try{return await route(req,e)}
 catch(err){
  const known=['budget','cycle','spent lease','spent subject','receipt reused','invalid promotion','wave limit','stale dispatch','semantic locked','unresolved conflict','UNIQUE constraint','CHECK constraint'].find(k=>String(err.message).includes(k))
  const loc=[...String(err.stack||'').matchAll(/worker.mjs:(\d+):(\d+)/g)].map(m=>Number(m[1])).slice(0,4)
  const why=['Cannot read properties','undefined','not a function','Invalid character','cache','time limit','subrequests','JSON','binding','base64','too many','D1_TYPE_ERROR','D1_ERROR','Cannot convert','network','fetch','GET','redirect','method','HTTPS','Forbidden','argument','Request','body','permission','unavailable','unknown','URL','required','header','valid'].filter(v=>String(err.message).toLowerCase().includes(v.toLowerCase()))
  return json({error:err.business||known||'REGISTRY_REJECTED',type:err.name||'Error',loc,why},err.status||(known?409:500))
 }
}}

