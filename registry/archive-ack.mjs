// Worker extension. Mount both handlers only after await controller(req,e).
// Uses the registry's repository-bound GitHub reader. No GitHub mutations.
export function makeArchiveAPI({gh, checkRun, sql, one, all, ok, json, hash, canonical,
                                validateHex, RID, CHECKS}) {
  const single = t => t.mode === 'lake-build'
  const phases = {ADMIT:'ADMITTED', REFUTE:'REFUTED', PROVE:'PROVED', REPLAY:'REPLAYED'}
  const pinSQL = 'SELECT * FROM evidence_archives WHERE run=?'
  const rowSQL = `SELECT s.id,s.run,s.claim,s.head,s.baseline,s.subject_hash,s.phase,s.pre_hash,
                   s.variant,s.state,s.job_state,s.code,s.finished,r.id AS result,
                   r.polarity,r.scope,r.active,r.reference AS run_hash,json_extract(r.kernel,'$.mode') AS mode
                   FROM subjects s JOIN results r ON r.task=s.id AND r.claim=s.claim
                     AND r.semantic=s.semantic
                   WHERE s.run=? AND (
                     (json_extract(r.kernel,'$.mode')='lake-build' AND json_extract(r.kernel,'$.log')=r.reference)
                     OR EXISTS(SELECT 1 FROM manifests m WHERE m.task=s.id AND m.run_hash=r.reference AND m.mismatch=0))`
  const branch = run => 'submit/evidence-' + run
  const own = (o, k) => Object.hasOwn(o,k)
  const object = o => !!o && typeof o === 'object' && !Array.isArray(o)
  const exact = (o, keys) => object(o) && Object.keys(o).length === keys.length &&
                                         keys.every(k => own(o,k))
  const oid = s => validateHex(s,40)
  const names = t => (single(t) ? ['build'] : ['pack','diff','kernel','receipt']).map(k => k + '-' + t.run)
  const isResult = id => typeof id === 'string' && /^R[a-f0-9]{32}$/.test(id)
  const sameID = (actual,expected) => (typeof actual === 'string' ||
    Number.isSafeInteger(actual)) && String(actual) === expected
  const bytesLimit = 8 * 1024 * 1024
  const encoder = new TextEncoder()
  const decoder = new TextDecoder('utf-8',{fatal:true,ignoreBOM:true})

  function fields(x, statusOnly=false) {
    ok(object(x) && Object.keys(x).every(k => k === 'run' ||
      (!statusOnly && ['commit','manifest_sha256','candidate','result'].includes(k))) &&
      own(x,'run') &&
      typeof x.run === 'string' && /^[1-9][0-9]{0,19}$/.test(x.run) &&
      (!own(x,'commit') || oid(x.commit)) &&
      (!own(x,'candidate') || oid(x.candidate)) &&
      (!own(x,'result') || isResult(x.result)) &&
      (!own(x,'manifest_sha256') || validateHex(x.manifest_sha256)), 'ARCHIVE_INPUT',400)
  }

  function certified(t) {
    return t && t.variant === 'NORMAL' && t.state === 'CERTIFIED' &&
      Number.isSafeInteger(t.finished) && t.finished > 0 &&
      t.job_state === 'ALL_GREEN' && own(phases,t.phase) && t.polarity === phases[t.phase] &&
      t.code === t.polarity && oid(t.head) && oid(t.baseline) && t.head !== t.baseline &&
      validateHex(t.subject_hash) && validateHex(t.pre_hash) && validateHex(t.run_hash) &&
      isResult(t.result) && [0,1].includes(t.active)
  }

  function bound(p,t) {
    return p && p.run === t.run && p.result === t.result && p.task === t.id &&
      p.candidate === t.head && oid(p.commit_sha) && oid(p.tree_oid) &&
      validateHex(p.manifest_sha256) && validateHex(p.files_sha256) &&
      Number.isSafeInteger(p.acknowledged) && p.acknowledged > 0
  }

  // Read the candidate and any existing pin from the same database snapshot.
  async function snapshot(e,run) {
    const [tasks,pins] = await e.DB.batch([sql(e,rowSQL,run),sql(e,pinSQL,run)])
    const t=tasks.results[0], prior=pins.results[0]
    ok(t,'ARCHIVE_NO_RESULT',404)
    ok(certified(t) && t.run === run,'ARCHIVE_NOT_CERTIFIED')
    ok(!prior || bound(prior,t),'ARCHIVE_DIVERGED')
    return {t,prior}
  }

  function summary(a) {
    return a ? {run:a.run, result:a.result, candidate:a.candidate, commit:a.commit_sha,
      tree:a.tree_oid, manifest_sha256:a.manifest_sha256, files_sha256:a.files_sha256,
      acknowledged:a.acknowledged} : null
  }

  async function ref(e,run) {
    const suffix = 'heads/' + branch(run)
    let r
    try { r = await gh(e,'/git/ref/' + suffix) }
    catch (err) {
      if (err.business === 'GITHUB_HTTP_404') return null
      throw err
    }
    ok(r?.ref === 'refs/' + suffix && r.object?.type === 'commit' &&
       oid(r.object.sha), 'ARCHIVE_REF')
    return r.object.sha
  }

  async function archiveStatus(e,x) {
    fields(x,true)
    const run=x.run
    const {prior:p,t}=await snapshot(e,run)
    const observed=await ref(e,run)
    const status = p ? (!observed ? 'PIN_REF_MISSING' :
      observed !== p.commit_sha ? 'DIVERGED' : 'PIN_MATCH') :
      (observed ? 'NEEDS_ACK' : 'REF_NOT_FOUND')
    return json({run,claim:t.claim,phase:t.phase,outcome:t.polarity,result:t.result,
      candidate:t.head,branch:branch(run),status,observed,pin:summary(p),active:t.active===1})
  }

  async function commitTree(e,sha,parent) {
    const c = await gh(e,'/git/commits/' + sha)
    ok(c?.sha === sha && Array.isArray(c.parents) && c.parents.length === 1 &&
       c.parents[0]?.sha === parent && oid(c.tree?.sha),'ARCHIVE_PARENT')
    return c.tree.sha
  }

  // Only the top-level evidence subtree may differ. Equal tree IDs cover every
  // unchanged descendant and mode. No recursive-tree truncation or path guessing.
  async function tree(e,sha) {
    const t = await gh(e,'/git/trees/' + sha)
    ok(t?.sha === sha && t.truncated === false && Array.isArray(t.tree),'ARCHIVE_TREE')
    const m = new Map()
    for (const f of t.tree) {
      ok(typeof f?.path === 'string' && f.path && !f.path.includes('/') &&
         !m.has(f.path) && oid(f.sha),'ARCHIVE_TREE_ENTRY')
      m.set(f.path,f)
    }
    return m
  }

  async function files(e,t,commit) {
    const [headTree,archiveTree] = await Promise.all([
      commitTree(e,t.head,t.baseline), commitTree(e,commit,t.head)])
    const [base,root] = await Promise.all([tree(e,headTree),tree(e,archiveTree)])
    const dir = root.get('evidence')
    ok(!base.has('evidence') && root.size === base.size + 1 &&
       dir?.mode === '040000' && dir.type === 'tree','ARCHIVE_LAYOUT')
    for (const [path,item] of base) {
      const child = root.get(path)
      ok(child?.sha === item.sha && child.type === item.type && child.mode === item.mode,
         'ARCHIVE_BASE_CHANGED')
    }
    const table = await tree(e,dir.sha)
    const paths = ['manifest.json', ...names(t).map(k => k + '.zip')]
    ok(table.size === paths.length && paths.every(path => {
      const f = table.get(path)
      return f?.mode === '100644' && f.type === 'blob' &&
        Number.isSafeInteger(f.size) && f.size > 0 &&
        f.size <= (path === 'manifest.json' ? 65536 : bytesLimit)
    }),'ARCHIVE_FILES')
    return {table,archiveTree}
  }

  async function blob(e,f) {
    const b = await gh(e,'/git/blobs/' + f.sha)
    ok(b?.sha === f.sha && b.encoding === 'base64' && b.size === f.size &&
       typeof b.content === 'string' && b.content.length <= f.size * 2 + 16,
       'ARCHIVE_BLOB')
    let binary
    try { binary = atob(b.content) }
    catch { ok(false,'ARCHIVE_BASE64') }
    ok(binary.length === f.size,'ARCHIVE_SIZE')
    // Git's blob ID and Actions' ZIP digest cover different byte strings.
    const header = encoder.encode('blob ' + f.size + '\0')
    const objectBytes = new Uint8Array(header.length + f.size)
    objectBytes.set(header)
    const raw = objectBytes.subarray(header.length)
    for (let i=0; i<raw.length; i++) raw[i]=binary.charCodeAt(i)
    const gitID = Array.from(new Uint8Array(await crypto.subtle.digest('SHA-1',objectBytes)),
                            n=>n.toString(16).padStart(2,'0')).join('')
    ok(gitID === f.sha,'ARCHIVE_BLOB_ID')
    return {raw, sha256:await hash(raw)}
  }

  function parseManifest(raw) {
    // Parse syntax first. Then track decoded object keys so even escaped duplicate
    // names fail. Accept both compact and pretty-printed JSON without normalizing bytes.
    let source,doc
    try { source=decoder.decode(raw); doc=JSON.parse(source) }
    catch { ok(false,'ARCHIVE_JSON') }
    const stack=[]
    for (const m of source.matchAll(/"(?:[^"\\]|\\.)*"|[{}\[\]]/gs)) {
      const token=m[0]
      if (token === '{' || token === '[') {
        stack.push(new Set())
        ok(stack.length <= 12,'ARCHIVE_JSON_DEPTH')
      } else if (token === '}' || token === ']') stack.pop()
      else if (/^\s*:/.test(source.slice(m.index + token.length))) {
        const set=stack.at(-1), key=JSON.parse(token)
        ok(set && !set.has(key),'ARCHIVE_DUPLICATE_KEY')
        set.add(key)
      }
    }
    return doc
  }

  async function checkManifest(e,t,m) {
    const keys = ['run','task','candidate','d1','state','outcome','jobs','files']
    ok(exact(m,keys) && m.run === t.run && m.task === t.id && m.candidate === t.head &&
       m.state === 'CERTIFIED' && m.outcome === t.polarity && m.jobs === 'ALL_GREEN' &&
       (exact(m.d1,['events','roles','results']) || (single(t) && exact(m.d1,['events','results']))) &&
       exact(m.files,names(t)),
       'ARCHIVE_BINDING')
    const [events,roles] = await Promise.all([
      all(e,'SELECT kind,detail,ts FROM events WHERE task=? ORDER BY id',t.id),
      single(t) ? [] : all(e,'SELECT role,scope,subject_hash,consumed,verified FROM receipts WHERE task=?',t.id)])
    const equalRows = (a,b) => Array.isArray(a) && a.length === b.length &&
      canonical(a.map(canonical).sort()) === canonical(b.map(canonical).sort())
    const order=['RESERVE','BOUND','PENDING','FINAL']
    ok(events.length === 4 && events.every((v,i) => v.kind === order[i] &&
       typeof v.detail === 'string' && Number.isSafeInteger(v.ts) && v.ts > 0 &&
       (!i || events[i-1].ts <= v.ts)) &&
       equalRows(m.d1.events,events),'ARCHIVE_EVENTS')
    const [reserve,binding,pending,final] = events.map(v=>parseManifest(encoder.encode(v.detail)))
    ok(reserve?.phase === t.phase && binding?.run === t.run && binding.pre === t.pre_hash &&
       pending?.run === t.run && pending.report === t.run_hash &&
       final?.result === t.result && final.polarity === t.polarity,'ARCHIVE_EVENT_BINDING')
    if (single(t)) ok(!own(m.d1,'roles') || equalRows(m.d1.roles,[]),'ARCHIVE_ROLES')
    else ok(roles.length === 7 && new Set(roles.map(v=>v.role)).size === 7 &&
       roles.every(v => own(CHECKS,v.role) && v.verified === 1 &&
         Number.isSafeInteger(v.consumed) && v.consumed > 0 &&
         v.subject_hash === t.subject_hash) && equalRows(m.d1.roles,roles),'ARCHIVE_ROLES')
    const result={id:t.result, polarity:t.polarity, scope:t.scope, active:1}
    ok(equalRows(m.d1.results,[result]),'ARCHIVE_RESULT')
    const ids=new Set()
    for (const name of names(t)) {
      const f=m.files[name]
      ok(exact(f,['id','size_in_bytes','digest']) && Number.isSafeInteger(f.id) &&
         f.id > 0 && !ids.has(f.id) && Number.isSafeInteger(f.size_in_bytes) &&
         f.size_in_bytes > 0 && typeof f.digest === 'string' &&
         /^sha256:[0-9a-f]{64}$/.test(f.digest),'ARCHIVE_FILE_METADATA')
      ids.add(f.id)
    }
  }

  async function checkOriginals(e,t,manifest) {
    const api='/actions/runs/' + t.run
    const [r,listing,attempt] = await Promise.all([gh(e,api),gh(e,api + '/artifacts?per_page=100'),
      gh(e,api + '/attempts/1/jobs?per_page=50')])
    ok(r && sameID(r.id,t.run),'ARCHIVE_RUN')
    await checkRun(e,t,r)
    ok(r.run_attempt === 1 && r.status === 'completed' && r.conclusion === 'success','ARCHIVE_RUN')
    const jobs = single(t) ? ['BUILD'] : ['PREPARE','DIFF','KERNEL','SEAL']
    const remaining=new Set(jobs)
    ok(attempt?.total_count === jobs.length && Array.isArray(attempt.jobs) &&
      attempt.jobs.length === jobs.length && attempt.jobs.every(j =>
        remaining.delete(j?.name) && sameID(j.run_id,t.run) && j.head_sha === t.baseline &&
        (j.run_attempt === undefined || j.run_attempt === 1) &&
        j.status === 'completed' && j.conclusion === 'success'),'ARCHIVE_JOBS')
    const expected = new Set(names(t))
    ok(listing?.total_count === expected.size && Array.isArray(listing.artifacts) &&
       listing.artifacts.length === expected.size,'ARCHIVE_ORIGINALS_UNAVAILABLE')
    ok(listing.artifacts.every(a => expected.delete(a?.name)) && !expected.size,
       'ARCHIVE_ARTIFACT_NAME')
    for (const a of listing.artifacts) {
      const f=manifest.files[a.name], w=a.workflow_run
      ok(f.id === a.id && f.digest === a.digest && f.size_in_bytes === a.size_in_bytes,
         'ARCHIVE_ARTIFACT_MISMATCH')
      if (w != null) ok(sameID(w.id,t.run) && sameID(w.repository_id,RID) &&
        sameID(w.head_repository_id,RID) && w.head_branch === 'main' &&
        w.head_sha === t.baseline,'ARCHIVE_ARTIFACT_RUN')
    }
  }

  // Compare the *same* D1 evidence again inside the first-write transaction.
  // Both expected sets already have unique kind/role keys. Equal cardinality
  // and no missing expected rows therefore exclude extra and duplicate rows.
  function firstPin(e,t,commit,archiveTree,manifestHash,filesHash,d1) {
    return sql(e,`INSERT INTO evidence_archives
      (run,task,result,candidate,commit_sha,tree_oid,manifest_sha256,files_sha256)
      SELECT ?,?,?,?,?,?,?,?
      WHERE NOT EXISTS(SELECT 1 FROM evidence_archives WHERE run=?)
        AND EXISTS(SELECT 1 FROM (${rowSQL}) AS current
          WHERE id=? AND result=? AND claim=? AND scope=? AND polarity=? AND active=1
            AND phase=? AND head=? AND baseline=? AND subject_hash=? AND pre_hash=?
            AND run_hash=? AND finished=? AND variant='NORMAL' AND state='CERTIFIED'
            AND job_state='ALL_GREEN' AND code=polarity)
        AND (SELECT count(*) FROM events WHERE task=?)=4
        AND NOT EXISTS(
          SELECT json_extract(value,'$.kind'),json_extract(value,'$.detail'),
                 json_extract(value,'$.ts') FROM json_each(?)
          EXCEPT SELECT kind,detail,ts FROM events WHERE task=?)
        AND (SELECT count(*) FROM receipts WHERE task=?)=?
        AND NOT EXISTS(
          SELECT json_extract(value,'$.role'),json_extract(value,'$.scope'),
                 json_extract(value,'$.subject_hash'),json_extract(value,'$.consumed'),
                 json_extract(value,'$.verified') FROM json_each(?)
          EXCEPT SELECT role,scope,subject_hash,consumed,verified FROM receipts WHERE task=?)`,
      t.run,t.id,t.result,t.head,commit,archiveTree,manifestHash,filesHash,t.run,
      t.run,t.id,t.result,t.claim,t.scope,t.polarity,t.phase,t.head,t.baseline,t.subject_hash,
      t.pre_hash,t.run_hash,t.finished,t.id,JSON.stringify(d1.events),t.id,t.id,
      single(t)?0:7,JSON.stringify(d1.roles||[]),t.id)
  }

  async function archiveAck(e,x) {
    fields(x)
    const run=x.run
    const {prior,t}=await snapshot(e,run)
    ok(prior || t.active === 1,'ARCHIVE_NOT_CERTIFIED')
    ok((!x.candidate || x.candidate === t.head) && (!x.result || x.result === t.result),
       'ARCHIVE_BINDING')
    const commit=await ref(e,run)
    ok(commit, prior ? 'ARCHIVE_PIN_REF_MISSING' : 'ARCHIVE_REF_NOT_FOUND',404)
    ok(commit !== t.head && commit !== t.baseline &&
       (!prior || prior.commit_sha === commit) && (!x.commit || x.commit === commit),
       'ARCHIVE_DIVERGED')
    const {table,archiveTree}=await files(e,t,commit)
    const manifestBlob=await blob(e,table.get('manifest.json'))
    const manifestHash=manifestBlob.sha256
    ok((!prior || prior.manifest_sha256 === manifestHash) &&
       (!x.manifest_sha256 || x.manifest_sha256 === manifestHash),'ARCHIVE_MANIFEST_HASH')
    const manifest=parseManifest(manifestBlob.raw)
    await checkManifest(e,t,manifest)
    const filesHash=await hash(canonical(manifest.files))
    if (prior) ok(prior.files_sha256 === filesHash && prior.tree_oid === archiveTree &&
      prior.task === t.id && prior.result === t.result && prior.candidate === t.head,
      'ARCHIVE_DIVERGED')
    else await checkOriginals(e,t,manifest)
    // Process sequentially. Do not unpack archives or evaluate their contents.
    for (const name of names(t)) {
      const f=table.get(name + '.zip'), expected=manifest.files[name]
      ok(f.size === expected.size_in_bytes,'ARCHIVE_SIZE')
      const {sha256}=await blob(e,f)
      ok('sha256:' + sha256 === expected.digest,'ARCHIVE_ZIP_HASH')
    }
    ok(await ref(e,run) === commit,'ARCHIVE_REF_MOVED')
    let winner=prior
    if (!winner) {
      // First writer wins. A same-run race reads the winner in the same transaction.
      const bind=firstPin(e,t,commit,archiveTree,manifestHash,filesHash,manifest.d1)
      const result=await e.DB.batch([bind,sql(e,pinSQL,run)])
      winner=result[1].results[0]
      ok(winner,'ARCHIVE_RESULT_CHANGED')
      ok(bound(winner,t) && winner.commit_sha === commit && winner.manifest_sha256 === manifestHash &&
         winner.tree_oid === archiveTree && winner.files_sha256 === filesHash,
         'ARCHIVE_DIVERGED')
      ok(await ref(e,run) === commit,'ARCHIVE_REF_MOVED_AFTER_PIN')
    }
    return json({status:'VERIFIED', branch:branch(run), pin:summary(winner)})
  }
  return {archiveAck,archiveStatus}
}
