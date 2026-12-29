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
 ok(p.repository===REPO&&p.repository_id===RID&&p.repository_visibility==='private'&&p.sha===c.current_sha&&p.ref==='refs/heads/main'&&p.workflow_sha===c.current_sha&&p.workflow_ref===REPO+'/.github/workflows/'+workflow+'.yml@refs/heads/main'&&p.event_name==='workflow_dispatch'&&String(p.run_attempt)==='1'&&p.actor_id===e.OWNER_ID&&p.jti&&/^\d+$/.test(p.run_id),'IDENTITY_SCOPE',403)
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
async function install(e,x){
 const prev=await one(e,'SELECT * FROM control WHERE id=1')
 ok(validateHex(x.sha,40)&&Array.isArray(x.files)&&x.files.length>27&&x.files.length<500,'INVALID_MANIFEST')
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
 const manifest=await digest(x.files)
 const ops=[guard(e,"NOT EXISTS(SELECT 1 FROM subjects WHERE state IN "+RUNNING+")"),
 sql(e,'INSERT INTO baselines(sha,tree_oid,manifest,policy,predecessor) VALUES(?,?,?,?,?)',x.sha,tree.sha,manifest,J(policy),x.previous??null),
 sql(e,"INSERT INTO pinned_paths SELECT ?,json_extract(value,'$.path'),json_extract(value,'$.oid'),json_extract(value,'$.digest'),json_extract(value,'$.mode') FROM json_each(?)",x.sha,J(x.files))]
 if(!prev)ops.push(sql(e,'INSERT INTO control(id,current_sha) VALUES(1,?)',x.sha))
 else ops.push(guard(e,'(SELECT current_sha FROM control WHERE id=1)=?',x.previous),sql(e,'UPDATE control SET current_sha=? WHERE id=1',x.sha))
 const roots=new Set()
 for(const a of policy.claims){
  ok(indexed['control/spec/'+a.id+'.json']?.digest===a.spec_digest&&validateHex(a.semantic),'SPEC_DRIFT')
  if(!roots.has(a.root)){roots.add(a.root);ops.push(sql(e,'INSERT OR IGNORE INTO budgets(root,token_limit,cpu_limit) VALUES(?,?,?)',a.root,a.tokens,a.cpu))}
  if(prev)ops.push(guard(e,'NOT EXISTS(SELECT 1 FROM claims WHERE id=? AND (semantic!=? OR spec_digest!=?))',a.id,a.semantic,a.spec_digest))
  ops.push(sql(e,'INSERT OR IGNORE INTO claims(id,root,baseline,title,question,anchor,scope,spec_digest,semantic,priority) VALUES(?,?,?,?,?,?,?,?,?,?)',a.id,a.root,x.sha,a.title,a.question,a.anchor,a.scope,a.spec_digest,a.semantic,a.priority),
   sql(e,"INSERT OR IGNORE INTO work_queue(claim,state,rank,phase) VALUES(?,?,?,'ADMIT')",a.id,a.parent?'DEPENDENCY':'QUEUED',a.priority))
 }
 for(const a of policy.claims.filter(a=>a.parent))ops.push(sql(e,'INSERT OR IGNORE INTO routes(parent,child,relation,back,certificate) VALUES(?,?,?,?,?)',a.parent,a.id,a.relation,'ROUTE_ONLY',a.certificate))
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

async function dispatch(e,c,x){
 const a=policyFor(c,x.claim),v=x.variant||'NORMAL',p=x.phase
 ok(a&&a.live&&['NORMAL','SORRY','TAMPER','STALE','DIFF'].includes(v),'OUT_OF_SCOPE')
 ok(c.phase===2?v==='NORMAL':x.claim==='ST','WAVE_LOCK')
 ok(['ADMIT','PROVE','REFUTE','REPLAY'].includes(p)&&/^submit\/[a-z0-9][a-z0-9-]{1,62}$/.test(x.branch)&&validateHex(x.head,40),'BAD_TASK')
 const q=await one(e,'SELECT * FROM claims WHERE id=?',x.claim)
 const prev=await one(e,"SELECT s.*,r.active FROM results r JOIN subjects s ON s.id=r.task WHERE r.id=? AND r.polarity='ADMITTED'",q.admitted)
 if(p!=='ADMIT')ok(prev?.active===1&&prev.baseline===c.current_sha,'ADMISSION_REQUIRED')
 if(v==='NORMAL'){
  ok(!['CONFLICT','OPEN'].includes(q.stage)&&(!FINAL.includes(q.stage)||p==='REPLAY'),'TERMINAL')
  ok(p!=='REPLAY'||q.result_id,'NO_REGRESSION')
  ok(p==='ADMIT'||p==='REPLAY'||p===a.goal,'UNDECLARED_DIRECTION')
 }else ok(q.result_id&&p==='REFUTE','CONTROL_NOT_CERTIFIED')
 const dependency=a.parent?await one(e,'SELECT r.id,r.polarity FROM claims q JOIN results r ON q.result_id=r.id WHERE r.active=1 AND q.id=?',a.parent):null
 if(a.parent)ok(dependency&&dependency.polarity===a.requires,'UNRESOLVED_PARENT')
 const [main,head]=await Promise.all([gh(e,'/commits/main'),gh(e,'/commits/'+x.branch)])
 ok(main.sha===c.current_sha&&head.sha===x.head&&head.parents.length===1&&head.parents[0].sha===c.current_sha,'BASE_MISMATCH')
 const lineage=await digest([q.id,c.current_sha,p,v,p==='REPLAY'?q.result_id:null])
 const prevs=await all(e,'SELECT state,code,attempt FROM subjects WHERE lineage=? ORDER BY attempt DESC',lineage)
 if(prevs.length)ok(prevs.length<2&&['FAILED','EXPIRED'].includes(prevs[0].state),'RETRY_EXHAUSTED')
 const ticket='T'+uuid(),seed=uuid()+uuid(),expires=now()+4800,commit=await hash(ticket+':'+seed)
 const cost=x.token_ceiling
 ok(Number.isSafeInteger(cost)&&cost>=2000&&cost<=40000,'TOKEN_ENVELOPE')
 const args=[ticket,q.id,q.root,q.semantic,p,v,x.branch,x.head,c.current_sha,p==='ADMIT'?null:prev?.subject_hash||null,dependency?.id||null,prevs.length+1,lineage,'B'+uuid(),commit,seed,cost,3600,'QUEUED',expires]
 const ops=[
 guard(e,'(SELECT phase FROM control WHERE id=1)=? AND (SELECT coalesce(result_id,?) FROM claims WHERE id=?)=?',c.phase,'-',q.id,q.result_id||'-'),
 sql(e,'INSERT INTO subjects(id,claim,root,semantic,phase,variant,branch,head,baseline,prior,parent_result,attempt,lineage,budget_id,seed_commit,seed,charge,cap,state,expires) VALUES('+args.map(()=>'?').join(',')+')',...args),
 sql(e,'INSERT INTO nonces(nonce_hash,task,expires) VALUES(?,?,?)',await hash(ticket),ticket,expires),
 event(e,ticket,'RESERVE',{phase:p,cap:cost,branch:x.branch})]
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
 all(e,"SELECT id,seed FROM subjects WHERE claim=? AND state IN ('CERTIFIED','FAILED','EXPIRED') AND pre_hash IS NOT NULL AND baseline=? ORDER BY id",t.claim,t.baseline),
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
  sql(e,"UPDATE work_queue SET state='QUEUED',phase=?,lease=NULL WHERE claim=?",a.goal,t.claim))
 }else{
  if(solved){
   ops.push(sql(e,'UPDATE claims SET stage=?,result_id=?,reason=NULL,updated=unixepoch() WHERE id=?',res,rid,t.claim),
   sql(e,"UPDATE work_queue SET state='QUEUED' WHERE claim IN (SELECT child FROM routes WHERE parent=?) AND state='DEPENDENCY'",t.claim),
   sql(e,'UPDATE budgets SET no_gain=0 WHERE root=?',t.root))
   if(res==='REFUTED')ops.push(sql(e,"INSERT INTO regressions(id,claim,origin,trace_hash,expected,github_blob,summary) VALUES(?,?,?,?,'STILL_BAD',?,?)",'C'+uuid(),t.claim,rid,b.diff.trace,t.head+':submission/vectors.json',a.summary))
   if(b.proposal?.length){
    ok(c.phase===2&&b.proposal.length<=4,'PROPOSAL_WAVE')
    for(const y of b.proposal){
     const sem=await digest([y.question,y.anchor]),fp=await digest(y)
     ok(/^[A-Z][A-Z0-9_-]{2,12}$/.test(y.id)&&/^https:\/\//.test(y.source)&&y.score.reduce((l,z)=>l+z,0)>=8,'PROPOSAL_FILTER')
     const root='ROOT-'+y.id
     ops.push(sql(e,'INSERT OR IGNORE INTO budgets(root,token_limit,cpu_limit) VALUES(?,?,?)',root,120000,21600),
     sql(e,"INSERT OR IGNORE INTO claims(id,root,baseline,title,question,anchor,scope,spec_digest,semantic,priority,origin_task) SELECT ?,?,?,?,?,?,'线索待独立准入',?,?,?,? WHERE NOT EXISTS(SELECT 1 FROM claims WHERE semantic=?)",y.id,root,t.baseline,y.title,y.question,y.anchor,fp,sem,y.score.reduce((l,z)=>l+z,0)*7,t.id,sem),
     sql(e,"INSERT OR IGNORE INTO work_queue(claim,state,rank,phase) SELECT id,'QUEUED',priority,'ADMIT' FROM claims WHERE id=? AND origin_task=?",y.id,t.id))
    }
   }
   if(a.digest)ops.push(sql(e,"INSERT INTO digests(id,result,kind,name,body,next_move) VALUES(?,?,?,?,?,?)",'D'+uuid(),rid,res,a.digest.name,a.summary,a.digest.next))
  }
  for(const replay of b.replays||[])ops.push(sql(e,'INSERT INTO replays(task,regression,disposition,evidence) VALUES(?,?,?,?)',t.id,replay.id,replay.outcome,replay.evidence))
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
 const s=cleanNote(x.body),groups=JSON.parse(c.policy).claims
 const changes={}
 for(const a of groups){
  if((a.keywords||[]).some(k=>s.toLowerCase().includes(k.toLowerCase()))){
   changes[a.root]=/(暂停|少做|减少|降低|搁置|少研究)/.test(s)?8000:12000
  }
 }
 const limits={weights:changes,free_shift_bps:1000,multiple:s.match(/(\d{1,4})\s*倍/)?.[1]||(/十倍/.test(s)?'10':null),writes_claim:false}
 const id=uuid()
 await e.DB.batch([sql(e,"INSERT INTO directives(id,body,weight,until_wave) VALUES(?,?,?,?)",id,s,J(limits),c.wave+1),event(e,null,'DIRECTION',id)])
 return json({id,limits},201)
}
async function view(e,c){
 if(!c)return {phase:0,baseline:null,nodes:[],links:[],runs:[],budgets:[],digests:[],proofs:[],controls:[],counterexamples:[],queue:[],counts:{}}
 const queries=[
 "SELECT id,root,title,question,anchor,scope,priority,stage,result_id,reason,updated FROM claims ORDER BY priority DESC,id",
 "SELECT parent,child,relation,back FROM routes",
 "SELECT claim,phase,variant,run,state,code,created,finished,attempt FROM subjects ORDER BY created DESC LIMIT 45",
 "SELECT root,token_limit,cpu_limit,tokens_spent,cpu_spent,token_hold,cpu_hold,no_gain FROM budgets ORDER BY root",
 "SELECT d.kind,d.name,d.body,d.next_move,d.created,r.claim,r.id FROM digests d JOIN results r ON r.id=d.result WHERE d.live=1 AND r.active=1 ORDER BY d.created DESC LIMIT 20",
 "SELECT r.claim,r.id,r.polarity,r.scope,r.verified_at,s.run,m.cases,m.mutants,m.mismatch,r.runner_sec,(SELECT count(*) FROM receipts w WHERE w.task=r.task AND w.consumed IS NOT NULL) AS roles FROM results r JOIN subjects s ON s.id=r.task JOIN manifests m ON m.task=s.id WHERE r.active=1 ORDER BY r.verified_at DESC",
 "SELECT kind,created FROM observations ORDER BY created DESC LIMIT 4",
 "SELECT g.claim,g.summary,g.trace_hash,g.created FROM regressions g JOIN results r ON r.id=g.origin WHERE r.active=1 ORDER BY g.created DESC",
 "SELECT claim,state,rank,phase FROM work_queue ORDER BY rank DESC,claim",
 "SELECT (SELECT count(*) FROM pinned_paths WHERE sha=(SELECT current_sha FROM control)) AS paths,(SELECT count(*) FROM conflicts WHERE active=1) AS conflicts,(SELECT count(*) FROM receipts WHERE consumed IS NOT NULL) AS receipts,(SELECT count(*) FROM replays) AS replays,(SELECT count(*) FROM directives) AS notes"]
 const sets=await e.DB.batch(queries.map(q=>sql(e,q)))
 const [nodes,links,runs,budgets,digests,proofs,controls,counterexamples,queue,counts]=sets.map(v=>v.results)
 return {phase:c.phase,baseline:c.current_sha,nodes,links,runs,budgets,digests,proofs,controls,counterexamples,queue,counts:counts[0],asof:now()}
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
 if(req.method==='GET'&&p==='/health')return json({ready:!!(await one(e,'SELECT 1 AS ok FROM sqlite_master WHERE name=?','subjects')),version:3})
 const c=await control(e)
 if(req.method==='GET'){
  if(p==='/')return page(await view(e,c))
  if(p==='/api/state')return json(await view(e,c))
  if(p==='/api/me')return json({owner:!!await browserOwner(req,e)})
  if(p==='/favicon.ico')return new Response(null,{status:204})
  ok(false,'NO_PATH',404)
 }
 ok(req.method==='POST'&&req.headers.get('Content-Type')?.startsWith('application/json'),'JSON_POST',405)
 const raw=await req.text();ok(raw.length<=400000,'BODY_LIMIT',413)
 const x=JSON.parse(raw)
 if(p==='/api/preflight'){await controller(req,e);const z=await gh(e,'/git/ref/heads/main');return json({commit:z.object.sha})}
 if(p==='/api/install'){await controller(req,e);return install(e,x)}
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
 if(p==='/api/dispatch')return dispatch(e,c,x)
 if(p==='/api/sync')return sync(e,c,x.ticket)
 if(p==='/api/gate')return gate(e,c,x)
 if(p==='/api/tasks')return json({tasks:await all(e,'SELECT id,claim,phase,variant,run,branch,head,created,expires,state,code,attempt FROM subjects ORDER BY created DESC LIMIT 100'),directives:await all(e,'SELECT * FROM directives WHERE until_wave>=?',c.wave)})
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

