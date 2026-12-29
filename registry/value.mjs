/**
 * A grade governs new work on a single pinned edition. It never changes live,
 * queue history, dependency evidence, active results, or the underlying catalog.
 *
 * Worker integration (use one named local import in worker.mjs):
 *   import {valueGate, VALUE_REPLAY_SQL} from './value.mjs'
 *   const gate = valueGate(policy)                 // also accepts control.policy JSON
 *   ok(gate.mode !== 'INVALID','INVALID_ASSESSMENTS') // before catalog installation
 *
 * Missing assessments means LEGACY. If present, any missing, duplicate, stale,
 * malformed or extra row invalidates the entire baseline. Reject installation
 * atomically. An invalid stored annotation exposes no grades or new work, while
 * the original catalog still serves proofs, historical evidence and replays.
 *
 * Dispatch after reading q, including direct and retry paths:
 *   if (p !== 'REPLAY') ok(gate.canStart(a.id,q.spec_digest),'VALUE_BLOCKED')
 *   if (p === 'REPLAY') ops.unshift(guard(e,VALUE_REPLAY_SQL,a.id,a.spec_digest,q.result_id))
 * Retain all existing admission, phase, replay, dependency and budget checks.
 *
 * For both rank and dispatch, use previewDirections(e.DB,{...c,policy:gate.ranking}).
 * For notes, use interpretDirection(s,gate.ranking). No nested imports are needed.
 * Publish only gate.assessments and gate.mode as state.assessments and
 * state.assessment_mode. Keep the full policy for synthesizeStrategy and filter
 * only its choices by gate.canStart(id, spec_digest) using the matching edition.
 * Preserve cards, leads and the full public catalog. Extend bundle-worker's
 * allowed module names with value, and change its expected import count to four.
 */

const grades = new Set(['KEEP','MERGE','REDESIGN','DROP'])
const fields = ['claim','spec_digest','grade','reason','question','group']
const isObject = x => x !== null && typeof x === 'object' && !Array.isArray(x)
const text = x => typeof x === 'string' && x.trim().length > 0
const digest = x => typeof x === 'string' && /^[a-f0-9]{64}$/.test(x)

function projection(mode,rows,eligible) {
  const allowed=new Map(eligible.map(c=>[c.id,c.spec_digest]))
  const claims=eligible.map(c=>Object.freeze({
    id:c.id,live:true,root:c.root,family:c.family,goal:c.goal,priority:c.priority,
    parent:c.parent,relation:c.relation,requires:c.requires,spec_digest:c.spec_digest,
    keywords:Object.freeze(Array.isArray(c.keywords)?[...c.keywords]:[])
  }))
  return Object.freeze({
    mode,
    assessments:Object.freeze(rows),
    canStart:(id,spec)=>digest(spec) && allowed.get(id)===spec,
    ranking:Object.freeze({claims:Object.freeze(claims)})
  })
}

const invalid = projection('INVALID',[],[])

/** Validate the complete signed policy, never a set inferred from D1 leads. */
export function valueGate(policy) {
  if (typeof policy==='string') {
    try { policy=JSON.parse(policy) } catch { return invalid }
  }
  if (!isObject(policy) || !Array.isArray(policy.claims)) return invalid
  const annotated=Object.hasOwn(policy,'assessments')
  const live=new Map(),ids=new Set()
  for (const c of policy.claims) {
    if (!isObject(c) || !text(c.id) || ids.has(c.id) || typeof c.live!=='boolean') return invalid
    ids.add(c.id)
    if (!c.live) continue
    if (annotated && !digest(c.spec_digest)) return invalid
    live.set(c.id,c)
  }
  if (!annotated) return projection('LEGACY',[],[...live.values()])
  if (!Array.isArray(policy.assessments) || policy.assessments.length!==live.size) return invalid
  const rows=[],seen=new Set(),keep=new Set()
  for (const r of policy.assessments) {
    if (!isObject(r) || Object.keys(r).length!==fields.length ||
        !fields.every(k=>Object.hasOwn(r,k)) || !live.has(r.claim) || seen.has(r.claim) ||
        live.get(r.claim).spec_digest!==r.spec_digest || !grades.has(r.grade) ||
        !text(r.reason) || !text(r.question) || !text(r.group)) return invalid
    seen.add(r.claim)
    if (r.grade==='KEEP') keep.add(r.claim)
    rows.push(Object.freeze(Object.fromEntries(fields.map(k=>[k,r[k]]))))
  }
  return projection('ACTIVE',rows,[...live.values()].filter(c=>keep.has(c.id)))
}

/** For the existing atomic Worker guard only. Bind claim, spec_digest, result_id.
 * The replay exception follows the original active certificate and archived
 * policy. An attempted admission, unrelated result or replay cannot grant it.
 */
export const VALUE_REPLAY_SQL = `EXISTS (
  SELECT 1 FROM claims q
  JOIN results r ON r.id=q.result_id AND r.claim=q.id AND r.semantic=q.semantic
  JOIN subjects s ON s.id=r.task AND s.claim=q.id AND s.root=q.root AND s.semantic=q.semantic
  JOIN baselines b ON b.sha=s.baseline
  JOIN json_each(b.policy,'$.claims') a ON json_extract(a.value,'$.id')=q.id
  WHERE q.id=? AND q.spec_digest=? AND q.result_id=? AND q.stage=r.polarity
    AND r.active=1 AND r.polarity IN ('PROVED','REFUTED')
    AND s.state='CERTIFIED' AND s.job_state='ALL_GREEN' AND s.variant='NORMAL'
    AND s.code=r.polarity AND s.phase=CASE r.polarity WHEN 'PROVED' THEN 'PROVE' ELSE 'REFUTE' END
    AND json_extract(a.value,'$.live')=1 AND json_extract(a.value,'$.goal')=s.phase
    AND json_extract(a.value,'$.spec_digest')=q.spec_digest AND json_extract(a.value,'$.root')=q.root
    AND json_extract(a.value,'$.semantic')=q.semantic AND json_extract(a.value,'$.scope')=r.scope
)`
