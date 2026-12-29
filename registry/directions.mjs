/** Owner intent affects only the next genuine batch. No dispatch, signature or D1 write is performed here. */
const known = v => Number.isSafeInteger(v) && v >= 0
const positive = /优先|优先级提高|更关心|多做|多看|多研究|重点|加大|提高|增加|偏重|重视|侧重|先看/
const negative = /暂停|少做|少看|少研究|少花|放缓|减少|降低|搁置|暂缓|暂不|别做|不做|先不|推迟|不优先|不考虑|别花太多|不要花太多/
const aliases = {
  'BA-FAIR':['批量竞价','统一价','原订单','竞价公平'],
  'LP-JOINT':['手续费联合','联合手续费','流动性提供','做市费','做市商'],
  'WQ-CLIP':['提现队列','提款队列','逐笔领取','可领额度','lido'],
  'LQ-EDGE':['清算','抵押余额','剩债'], 'PF-BOUND':['资金费','永续','套保准备金'],
  'RT-FEES':['路由','启用费'], 'ST-CASH':['奖励兑现','奖励','质押'],
  YRD:['yearn','容损'], OCX:['opyn','看涨价差','期权组合'],
  'CT-CASH':['compound','供款利率'], VEST:['gmx','配对凭证','归属期']
}
const neutral = /恢复默认|正常排序|取消偏好/
const cmp = (a, b) => a === b ? 0 : a < b ? -1 : 1
const byId = (a, b) => cmp(a.claim, b.claim)
const live = catalog => (catalog?.claims ?? []).filter(c => c?.live === true)

/** Input must already have passed the existing owner check and cleanNote. */
export function interpretDirection(text, catalog) {
  if (typeof text !== 'string' || !text.trim() || text.length > 280) throw new TypeError('INVALID_NOTE')
  const s = text.normalize('NFKC').toLowerCase()
  const groups = live(catalog)
  const weights = new Map()
  // Associate a local preference with its own clause. Do not apply a global negative.
  const clauses=s.split(/[。，；！？,;!?\n]+|但(?:是)?|同时|而且|然后|(?:以及|、|和)(?=先|少|多|暂停|降低|优先)/u)
    .flatMap(part=>{
      const matches=[...part.matchAll(/先别花太多|少研究|暂停|少做|多做|多看|少看|降低|搁置|重点研究|不优先|优先/g)]
      if (matches.length<2) return [part]
      const cuts=[0,...matches.slice(1).map(m=>m.index),part.length]
      return cuts.slice(0,-1).map((i,j)=>part.slice(i,cuts[j+1]))
    })
  for (const clause of clauses) {
    const roots = new Set(groups.filter(c => {
      const named = new RegExp('(?:^|[^a-z0-9_-])' + c.id.toLowerCase() + '(?:$|[^a-z0-9_-])').test(clause)
      const keywords=[...(c.keywords || []),...(aliases[c.id] || aliases[c.family] || [])]
      return named || keywords.some(k=>typeof k==='string' && k && k!=='倍' && clause.includes(k.toLowerCase()))
    }).map(c => c.root))
    const bps = neutral.test(clause) ? 10000 : negative.test(clause) ? 8000 : 12000
    for (const root of roots) {
      // Do not let a passive second mention overwrite an explicit direction.
      if (!weights.has(root) || neutral.test(clause) || negative.test(clause) || positive.test(clause)) {
        weights.set(root, bps)
      }
    }
  }
  const numerals={二:'2',两:'2',三:'3',四:'4',五:'5',六:'6',七:'7',八:'8',九:'9',十:'10'}
  const multiples = new Set(Array.from(s.matchAll(/(?:^|[^0-9.零一二两三四五六七八九十百千万])([1-9][0-9]{0,3}|[二两三四五六七八九十])\s*倍/g), m =>
    numerals[m[1]] || m[1]))
  if (/[一二两三四五六七八九十百千万]{2,}\s*倍/.test(s)) multiples.add('unknown')
  const multiple = multiples.size === 1 && Number([...multiples][0]) > 1 ? [...multiples][0] : null
  return {weights: Object.fromEntries([...weights].sort(([a], [b]) => cmp(a,b))),
    multiple, free_shift_bps: 0, writes_claim: false}
}

/** SQL for the existing owner-authorized note transaction. Bind id, cleaned text, serialized limits, pinned SHA. */
export const RECORD_DIRECTION_SQL = `INSERT INTO directives(id,body,weight,until_wave)
  VALUES(?,?,?,(SELECT wave+1 FROM control WHERE id=1 AND current_sha=?))`

/** Bind directive id. Revocation affects only future ordering. Preserve the direction and append an audit event. */
export const REVOKE_DIRECTION_SQL = `UPDATE directives SET status='REVOKED'
  WHERE id=? AND status='RECORDED' AND until_wave=(SELECT wave+1 FROM control WHERE id=1)`

function activeRows(rows, wave) {
  return rows.filter(r => r?.status === 'RECORDED' && r.until_wave === wave)
    .sort((a,b) => (a.ordinal ?? 0) - (b.ordinal ?? 0) || (a.created ?? 0) - (b.created ?? 0) ||
      cmp(String(a.id), String(b.id)))
}

function factors(rows) {
  const result = new Map()
  for (const row of rows) {
    let obj
    try { obj = typeof row.weight === 'string' ? JSON.parse(row.weight) : row.weight }
    catch { continue }
    if (obj?.writes_claim !== false || !obj.weights || Array.isArray(obj.weights)) continue
    for (const [root, bps] of Object.entries(obj.weights)) {
      if (Number.isSafeInteger(bps)) result.set(root, Math.min(13000, Math.max(7000, bps)))
    }
  }
  return result
}

/** Rank only controller-approved, currently feasible, first-attempt candidates. This does not grant a lease. */
export function rankDirections(eligible, rows, wave, catalog) {
  if (!known(wave) || !wave) throw new TypeError('BAD_WAVE')
  return scoreDirections(eligible,activeRows(rows,wave),catalog)
}

function scoreDirections(eligible,rows,catalog) {
  const factorsByRoot = factors(rows)
  const approved = new Map(live(catalog).map(c => [c.id, c]))
  const result = [], seen = new Set()
  for (const task of eligible) {
    const claim = task.claim ?? task.id
    const c = approved.get(claim)
    if (!c || (task.root && task.root !== c.root) || (task.variant ?? 'NORMAL') !== 'NORMAL' ||
        (task.attempt ?? 1) !== 1 || !['ADMIT', c.goal].includes(task.phase)) continue
    if (Object.hasOwn(task,'parent') && ((c.parent??null)!==task.parent ||
        c.parent && (task.relation!==c.relation || task.parent_outcome!==c.requires))) continue
    if (seen.has(claim)) throw new TypeError('DUPLICATE_CLAIM')
    seen.add(claim)
    const rank = task.rank ?? task.priority ?? c.priority
    const weight = factorsByRoot.get(c.root) ?? 10000
    const score = rank * weight
    if (!known(rank) || !known(score)) throw new TypeError('BAD_PRIORITY')
    result.push({claim, root: c.root, phase: task.phase, rank, weight_bps: weight, score})
  }
  return result.sort((a,b) => b.score - a.score || byId(a,b))
}

export const PENDING_DIRECTIONS_SQL = `SELECT rowid AS ordinal,id,status,until_wave,weight
  FROM directives WHERE status='RECORDED' AND until_wave=? ORDER BY rowid`

// A batch spans overlapping first attempts. Controls, retries and replays do
// not consume a direction or keep an interval open. The opening task may finish
// before the other participants, so it is not the test for an active interval.
const research = `t.state IN ('QUEUED','RUNNING','PENDING') AND t.variant='NORMAL'
    AND t.attempt=1 AND t.phase IN ('ADMIT','PROVE','REFUTE')`
const otherActive = `EXISTS (SELECT 1 FROM subjects t
  WHERE t.id<>? AND ${research} AND t.baseline=(SELECT current_sha FROM control WHERE id=1))`
const intervalSQL = `WITH current AS (
    SELECT c.current_sha,c.wave,
      EXISTS(SELECT 1 FROM subjects t WHERE ${research}) AS active,
      EXISTS(SELECT 1 FROM subjects t WHERE ${research} AND t.baseline<>c.current_sha) AS stale
    FROM control c WHERE c.id=1 AND c.phase=2 AND c.current_sha=?
  )
  SELECT c.*,e.detail FROM current c LEFT JOIN direction_waves e
    ON c.active=1 AND e.kind='DIRECTION_WAVE'
    AND json_extract(e.detail,'$.baseline')=c.current_sha AND json_extract(e.detail,'$.wave')=c.wave
  LIMIT 2`
const consumedSQL = `SELECT rowid AS ordinal,id,status,until_wave,weight
  FROM directives WHERE status='CONSUMED' AND until_wave=? ORDER BY rowid`
const validKey = key => typeof key==='string' && /^[a-f0-9]{64}$/.test(key)

/** No default cap. An explicit nonnegative size only restricts the selected prefix.
 * The first lease pins the interval key. A later join reuses the same key and
 * consumed weights, even if additional claims have since become eligible. */
export async function rankDirectionsD1(db, control, eligible, limit) {
  if ((limit!==undefined && !known(limit)) || control.phase!==2 || !known(control.wave) ||
      !/^[a-f0-9]{40}$/.test(control.current_sha)) throw new RangeError('BAD_WAVE')
  const baseline=control.current_sha
  const state=await db.prepare(intervalSQL).bind(baseline).all()
  const current=state.results[0]
  // A concurrent opener may have won after the caller read control.
  if (state.results.length!==1 || current.stale || !known(current.wave) ||
      (current.wave!==control.wave && !(current.active && current.wave===control.wave+1)))
    throw new RangeError('STALE_WAVE')
  const active=current.active===1
  const wave=current.wave+(active?0:1)
  if (!known(wave) || !wave) throw new RangeError('BAD_WAVE')
  const {results:rows}=await db.prepare(active?consumedSQL:PENDING_DIRECTIONS_SQL).bind(wave).all()
  const catalog=typeof control.policy==='string'?JSON.parse(control.policy):control.policy
  const ranked=scoreDirections(eligible,rows,catalog)
  const members=ranked.slice(0,limit)
  const plan={wave,baseline,directiveIds:rows.map(r=>r.id),members}
  if (active) {
    const prior=JSON.parse(current.detail)
    if (!validKey(prior?.key) || prior.wave!==wave || prior.baseline!==baseline ||
        !Array.isArray(prior.directiveIds) || prior.directiveIds.length!==rows.length ||
        rows.some((r,i)=>r.id!==prior.directiveIds[i])) throw new RangeError('STALE_WAVE')
    plan.key=prior.key
  }
  // The pending fence is private. A join must not read or spend next-wave notes.
  const fence=active?[]:rows.map(r=>[r.ordinal,r.id,r.weight])
  return {plan,fence,ranked,active}
}

const openWave = `INSERT INTO direction_waves(task,kind,detail)
  SELECT ?,'DIRECTION_WAVE',?
  FROM control c WHERE c.id=1 AND c.phase=2 AND c.current_sha=? AND c.wave+1=?
    AND NOT ${otherActive}
    AND (SELECT count(*) FROM directives WHERE status='RECORDED' AND until_wave=c.wave+1)=json_array_length(?)
    AND NOT EXISTS (
      SELECT 1 FROM json_each(?) expected WHERE NOT EXISTS (
        SELECT 1 FROM directives d WHERE d.status='RECORDED' AND d.until_wave=c.wave+1
          AND d.rowid=json_extract(expected.value,'$[0]')
          AND d.id=json_extract(expected.value,'$[1]')
          AND d.weight=json_extract(expected.value,'$[2]')
      )
    )`

// A concurrent participant can join an existing interval without spending a second direction.
// A new interval must have its own current ranking. A stale preview rolls back its reservation.
const opened = "EXISTS(SELECT 1 FROM direction_waves WHERE task=? AND kind='DIRECTION_WAVE')"
const verify = `INSERT INTO guards(id,ok)
  VALUES(?,CASE WHEN EXISTS (
    SELECT 1 FROM control c JOIN subjects s ON s.id=? AND s.baseline=c.current_sha
      AND s.variant='NORMAL' AND s.attempt=1 AND s.phase IN ('ADMIT','PROVE','REFUTE')
      AND s.state='QUEUED'
    JOIN work_queue w ON w.claim=s.claim AND w.phase=s.phase AND w.state='QUEUED' AND w.lease IS NULL AND w.closed IS NULL
    JOIN json_each(?,'$.members') m ON json_extract(m.value,'$.claim')=s.claim
      AND json_extract(m.value,'$.phase')=s.phase AND json_extract(m.value,'$.root')=s.root
      AND json_extract(m.value,'$.rank')=w.rank
    WHERE c.id=1 AND c.phase=2 AND c.current_sha=?
      AND ((c.wave+1=? AND ${opened}) OR (c.wave=? AND ${otherActive}))
  ) THEN 1 ELSE 0 END)`

/** Append after the subject insert in the same D1 batch. Preview is server-generated only. */
export function directionLeaseStatements(db, preview, ticket, requestedKey=null) {
  const {plan,fence} = preview
  const {wave, baseline} = plan
  if (!ticket) throw new TypeError('MISSING_SUBJECT')
  const payload = JSON.stringify(plan), expected = JSON.stringify(fence)
  const ops = []
  if (!preview.active) ops.push(db.prepare(openWave).bind(ticket,payload,baseline,wave,ticket,expected,expected))
  ops.push(db.prepare(verify).bind('direction:'+ticket,ticket,payload,baseline,wave,ticket,wave,ticket))
  if (!preview.active) ops.push(
    db.prepare('UPDATE control SET wave=? WHERE id=1 AND wave=?-1 AND '+opened).bind(wave,wave,ticket),
    db.prepare("UPDATE directives SET status='CONSUMED' WHERE status='RECORDED' AND until_wave=? AND "+opened)
      .bind(wave,ticket)
  )
  // Pin a join even for a direct caller that did not send a key.
  if (requestedKey!==null || preview.active || plan.key!=null) {
    const key=requestedKey??plan.key
    if (!validKey(key)) throw new TypeError('BAD_DIRECTION_KEY')
    ops.push(db.prepare(`INSERT INTO guards(id,ok) VALUES(?,CASE WHEN EXISTS(
      SELECT 1 FROM direction_waves e JOIN control c ON c.id=1 WHERE e.kind='DIRECTION_WAVE'
        AND json_extract(e.detail,'$.baseline')=c.current_sha
        AND json_extract(e.detail,'$.wave')=c.wave AND json_extract(e.detail,'$.key')=?
    ) THEN 1 ELSE 0 END)`).bind('rank:'+ticket,key))
  }
  return ops
}

/** Candidate selection is advisory. Existing D1 guards still check the actual requested envelopes. */
export async function previewDirections(db, c, limit) {
  const {results} = await db.prepare(`SELECT w.claim,w.rank,w.phase,q.root,k.parent,k.relation,rp.polarity AS parent_outcome
    FROM work_queue w JOIN claims q ON q.id=w.claim JOIN budgets b ON b.root=q.root
    LEFT JOIN routes k ON k.child=q.id AND k.relation!='FORMALIZES' LEFT JOIN claims qp ON qp.id=k.parent
    LEFT JOIN results rp ON rp.id=qp.result_id AND rp.active=1 AND rp.claim=qp.id
      AND rp.semantic=qp.semantic AND qp.root=q.root AND k.back='ROUTE_ONLY'
    WHERE w.state='QUEUED' AND w.closed IS NULL AND w.lease IS NULL
      AND q.result_id IS NULL AND b.blocked=0 AND b.no_gain<2
      AND ((w.phase='ADMIT' AND (q.stage='READY' OR (q.stage='ADMITTED' AND NOT EXISTS(
          SELECT 1 FROM results a JOIN subjects z ON z.id=a.task JOIN control u ON u.id=1
          WHERE a.id=q.admitted AND a.active=1 AND a.polarity='ADMITTED' AND z.baseline=u.current_sha)))) OR (w.phase IN ('PROVE','REFUTE') AND q.stage='ADMITTED'
        AND EXISTS(SELECT 1 FROM results r JOIN subjects s ON s.id=r.task
          WHERE r.id=q.admitted AND r.active=1 AND r.polarity='ADMITTED' AND s.baseline=?
            AND r.claim=q.id AND r.semantic=q.semantic AND s.claim=q.id AND s.phase='ADMIT'
            AND s.variant='NORMAL' AND s.state='CERTIFIED')))
      AND b.token_limit-b.tokens_spent-b.token_hold>=CASE WHEN w.phase='ADMIT' THEN 6000 ELSE 2000 END
      AND b.cpu_limit-b.cpu_spent-b.cpu_hold>=CASE WHEN w.phase='ADMIT' THEN 7200 ELSE 3600 END
      AND (b.hard_end IS NULL OR b.hard_end>=unixepoch()+CASE WHEN w.phase='ADMIT' THEN 9600 ELSE 4800 END)
      AND NOT EXISTS(SELECT 1 FROM subjects s WHERE s.claim=w.claim AND s.phase=w.phase
        AND s.baseline=? AND s.variant='NORMAL')
      AND NOT EXISTS(SELECT 1 FROM conflicts v WHERE v.active=1 AND v.semantic=q.semantic)
      AND NOT EXISTS(SELECT 1 FROM subjects t WHERE t.claim=w.claim AND t.variant='NORMAL'
        AND t.state IN ('QUEUED','RUNNING','PENDING'))`)
    .bind(c.current_sha,c.current_sha).all()
  return rankDirectionsD1(db,c,results,limit)
}
