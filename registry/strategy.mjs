/** Pure read model. Inputs are one public D1 snapshot and the trusted control/index.json. */
const leadReview = '先核对来源版本、付款方、可达路径与到期净额，再决定是否立题。'

// This query runs in the SAME read batch as the public snapshot and is never returned verbatim.
// A later baseline may preserve an earlier certified result. Use that result's own archived policy.
export const STRATEGY_PROVENANCE_SQL = `SELECT r.id,r.claim,s.baseline,s.phase,s.parent_result,
    s.run,r.semantic,q.spec_digest,json_extract(r.kernel,'$.mode') AS mode,
    json_extract(a.value,'$.source') AS source,
    json_extract(a.value,'$.formalizes') AS formalizes,json_extract(a.value,'$.lead_digest') AS lead_digest,
    json_extract(a.value,'$.parent') AS parent,json_extract(a.value,'$.relation') AS relation,
    json_extract(a.value,'$.requires') AS requires,
    (SELECT path FROM pinned_paths WHERE sha=s.baseline AND path='control/bindings/'||r.claim||'.json') AS inputs
  FROM results r JOIN subjects s ON s.id=r.task AND s.claim=r.claim AND s.semantic=r.semantic
    JOIN claims q ON q.id=r.claim AND q.semantic=r.semantic AND q.result_id=r.id
    JOIN digests d ON d.result=r.id AND d.live=1 AND d.kind=r.polarity
    JOIN baselines b ON b.sha=s.baseline
    JOIN json_each(b.policy,'$.claims') a ON json_extract(a.value,'$.id')=r.claim
  WHERE r.active=1 AND r.polarity IN ('PROVED','REFUTED') AND s.state='CERTIFIED'
    AND s.variant='NORMAL' AND s.code=r.polarity AND s.job_state='ALL_GREEN'
    AND json_extract(a.value,'$.live')=1 AND json_extract(a.value,'$.goal')=s.phase
    AND json_extract(a.value,'$.root')=q.root AND s.root=q.root
    AND json_extract(a.value,'$.summary')=d.body AND s.summary=d.body
    AND json_extract(a.value,'$.digest.name')=d.name AND json_extract(a.value,'$.digest.next')=d.next_move
    AND json_extract(a.value,'$.spec_digest')=q.spec_digest
    AND json_extract(a.value,'$.semantic')=r.semantic
    AND json_extract(a.value,'$.scope')=r.scope`

const list = v => Array.isArray(v) ? v : []
const one = (rows, pred) => {
  const matches = list(rows).filter(x => x && pred(x))
  return matches.length === 1 ? matches[0] : null
}
const nat = n => Number.isSafeInteger(n) && n >= 0
const pin = n => typeof n==='string' && /^[a-f0-9]{64}$/.test(n)
const sha = n => typeof n==='string' && /^[a-f0-9]{40}$/.test(n)
const direction = c => c.goal === 'REFUTE' ? 'REFUTED' : 'PROVED'
const build = p => p?.mode === 'lake-build'
const environment = p => build(p) ? p.environment : p.core_hash
const validProof = (p,c,asof) => p && p.scope === c.scope &&
  nat(p.verified_at) && p.verified_at <= asof && /^R[a-f0-9]{32}$/.test(p.id) &&
  /^[1-9][0-9]*$/.test(p.run)

// The proof and its admission must both still be active, even when the short
// run history no longer contains either job. Never substitute the latest admission.
function certified(p,c,phase) {
  return p.active===1 && Array.isArray(p.issues) && !p.issues.length && p.phase===phase &&
    p.state==='CERTIFIED' && p.variant==='NORMAL' && p.job_state==='ALL_GREEN' &&
    p.spec_digest===c.spec_digest && (build(p) ? pin(p.log) : p.source===c.source)
}
function admissionMatches(s,c,n,p) {
  const prior=one(s.proofs,v=>v.subject_hash===p.prior)
  return pin(p.prior) && pin(environment(p)) && validProof(prior,c,s.asof) && certified(prior,c,'ADMIT') &&
    prior.id===n.admitted && prior.claim===c.id && prior.polarity==='ADMITTED' &&
    prior.baseline===p.baseline && build(prior)===build(p) && environment(prior)===environment(p) &&
    prior.verified_at<=p.verified_at &&
    prior.parent_result===p.parent_result
}

function receipt(s,c,n,parent) {
  const id = n.result_id
  const p = one(s.proofs,v=>v.id===id)
  const d = one(s.digests,v=>v.id===id)
  if (n.stage!==direction(c) || !validProof(p,c,s.asof) || p.claim!==c.id ||
      p.polarity!==n.stage || !d || d.claim!==c.id || d.kind!==n.stage ||
      d.name!==c.digest.name || d.body!==c.summary || d.next_move!==c.digest.next) return null
  const a = one(s.provenance,v=>v.id===id)
  if (!a || !sha(a.baseline) || a.claim!==c.id || a.phase!==c.goal ||
      !certified(p,c,c.goal) || !admissionMatches(s,c,n,p) || p.baseline!==a.baseline ||
      p.summary!==d.body || p.parent_result!==a.parent_result || list(s.withdrawn).some(v=>v?.id===id) ||
      a.parent!==(c.parent??null) || a.relation!==(c.relation??null) || a.requires!==(c.requires??null) ||
      n.spec_digest!==c.spec_digest || build(a)!==build(p) ||
      a.formalizes!==(c.formalizes??null) || a.lead_digest!==(c.lead_digest??null) ||
      a.run!==p.run || a.spec_digest!==c.spec_digest || a.semantic!==c.semantic ||
      a.source!==c.source || a.parent_result!==(parent?.result??null)) return null
  const runs = list(s.runs).filter(v=>v?.run===p.run)
  if (runs.length>1 || runs.some(v=>v.claim!==c.id || v.state!=='CERTIFIED' ||
      v.variant!=='NORMAL' || v.phase!==c.goal || v.code!==n.stage)) return null
  const path = 'control/bindings/' + c.id + '.json'
  const r = {claim:c.id,result:id,polarity:n.stage,run:p.run,verifiedAt:p.verified_at,
    scope:c.scope,baseline:a.baseline,inputs:a.inputs===path?path:null,
    artifact:build(p)?'build':'diff'}
  if (n.stage==='REFUTED' && !build(p)) {
    const counter = one(s.counterexamples,v=>v.claim===c.id)
    if (counter?.summary!==c.summary || !pin(counter?.trace_hash) ||
        counter.origin!==id || counter.trace_hash!==p.trace_hash) return null
    r.traceHash=counter.trace_hash
  }
  return r
}

function suggestion(s,c,n) {
  const q = one(s.queue,v=>v.claim===c.id)
  const b = one(s.budgets,v=>v.root===c.root)
  if (s.phase!==2 || !q || q.state!=='QUEUED' || !nat(q.rank) || !b ||
      ![b.token_limit,b.tokens_spent,b.token_hold,b.cpu_limit,b.cpu_spent,b.cpu_hold,b.no_gain].every(nat) ||
      b.no_gain>=2 || b.blocked || n.result_id!==null) return null
  const admit = q.phase==='ADMIT'
  if (admit) {
    if (n.stage!=='READY' && !(n.stage==='ADMITTED' && n.admission_current===0 && n.admitted)) return null
  } else {
    const admission = one(s.proofs,v=>v.id===n.admitted)
    if (q.phase!==c.goal || n.stage!=='ADMITTED' || n.admission_current===0 || !validProof(admission,c,s.asof) ||
        admission.polarity!=='ADMITTED' || admission.claim!==c.id ||
        !certified(admission,c,'ADMIT') || admission.baseline!==s.baseline) return null
  }
  if (b.token_limit-b.tokens_spent-b.token_hold < (admit?6000:2000) ||
      b.cpu_limit-b.cpu_spent-b.cpu_hold < (admit?7200:3600) ||
      (b.hard_end!=null && b.hard_end<s.asof+(admit?9600:4800))) return null
  return {claim:c.id,root:c.root,phase:q.phase,rank:q.rank,title:c.title}
}

function template(c) {
  if (!c || c.live!==true || !['PROVE','REFUTE'].includes(c.goal) ||
      ![c.spec_digest,c.semantic,c.source].every(pin) || !c.digest?.name || !c.digest.next ||
      ![c.summary,c.scope,c.digest.name,c.digest.next].every(v=>typeof v==='string' && v.trim()) ||
      !/^[A-Z][A-Z0-9_-]+$/.test(c.id)) return null
  if (c.parent && (c.formalizes!=null || !['PROVED','REFUTED'].includes(c.requires) ||
      !c.relation || c.relation==='FORMALIZES')) return null
  if (!c.parent && (c.requires!=null || c.relation!=null)) return null
  if (c.formalizes && c.lead_digest!=null && !pin(c.lead_digest)) return null
  return {
    title:c.digest.name,fact:c.summary,next:c.digest.next,
    friction:'结论限于题面列出的规则、可选动作和外部条件。',
    hypothesis:'补回题面省略的执行成本和时间限制，原有的决策边界是否改变？'
  }
}

/** Pure synthesis. Claims can arrive out of order. A missing ancestor suppresses its descendants. */
export function synthesizeStrategy(s,catalog,{baseline=null,previous=null}={}) {
  if (previous && nat(s?.asof) && previous.asof>s.asof) throw new RangeError('快照时间倒退')
  const conflicts=s?.counts?.conflicts
  const usable=sha(baseline) && s?.baseline===baseline && nat(s?.asof) && nat(conflicts) &&
    (!conflicts || list(s.nodes).some(n=>n?.stage==='CONFLICT'))
  const groups=new Map(),chains=new Map(),evidence=new Map(),seen=new Set(),choices=[],held=[],leads=[]
  const visit = id => {
    if (seen.has(id)) return evidence.get(id)
    seen.add(id)
    const c=one(catalog?.claims,v=>v.id===id)
    const n=one(s.nodes,v=>v.id===id)
    const rule=template(c)
    if (!rule || !n || ['root','title','question','anchor','scope','spec_digest'].some(k=>n[k]!==c[k])) {
      if (n?.result_id || c?.live) held.push(id)
      return
    }
    if (c.formalizes) {
      const lead=one(s.nodes,v=>v.id===c.formalizes)
      const seed=one(catalog.claims,v=>v.id===c.formalizes && v.live===false)
      const expected=c.lead_digest??seed?.spec_digest
      if (!lead || !pin(expected) || lead.stage!=='LINKED' || lead.formal_id!==id ||
          lead.formal_stage!==n.stage || lead.root!==c.root || lead.spec_digest!==expected ||
          lead.result_id!==null || !one(s.links,v=>v.parent===c.formalizes && v.child===id &&
            v.relation==='FORMALIZES' && v.back==='ROUTE_ONLY')) {held.push(id);return}
    }
    const parent=c.parent ? visit(c.parent) : null
    if (c.parent && (!parent || parent.polarity!==c.requires || chains.get(c.parent)?.root!==c.root ||
        !one(s.links,v=>v.parent===c.parent && v.child===id && v.relation===c.relation &&
          v.back==='ROUTE_ONLY'))) {
      if (n.result_id) held.push(id)
      return
    }
    if (n.result_id || ['REFUTED','PROVED','CONFLICT'].includes(n.stage)) {
      const r=receipt(s,c,n,parent)
      if (!r) {held.push(id);return}
      evidence.set(id,r)
      // Only merge facts on this exact dependency chain. Independent siblings
      // each retain their own scope, constraints and next question.
      const old=chains.get(c.parent)
      const group=groups.get(c.root)??new Map()
      const card={
        root:c.root,claim:id,title:rule.title,
        facts:[...(old?.facts||[]),{claim:id,text:rule.fact,result:r.result,scope:r.scope}],
        surprise:[old?.surprise,rule.fact].filter(Boolean).join(' '),
        friction:rule.friction,hypothesis:rule.hypothesis,
        status:'待检验的外推条件',next:rule.next,
        evidence:[...(old?.evidence||[]),r]
      }
      chains.set(id,card)
      group.delete(c.parent)
      group.set(id,card)
      groups.set(c.root,group)
      return r
    }
    const item=suggestion(s,c,n)
    if (item) choices.push(item)
  }
  if (usable) {
    for (const c of list(catalog?.claims)) if (c?.live===true) visit(c.id)
    const priority=new Map()
    for (const n of list(s.nodes)) {
      if (n?.stage!=='READY' || n.result_id!==null || n.scope!=='线索待独立准入' || typeof n.id!=='string' ||
          typeof n.question!=='string' || !n.question.trim() ||
          list(catalog?.claims).some(c=>c?.id===n.id && c.live===true)) continue
      if (n.formal_id || priority.has(n.id)) continue
      priority.set(n.id,nat(n.priority)?n.priority:0)
      leads.push({claim:n.id,question:n.question,review:leadReview,status:'线索待独立准入'})
    }
    leads.sort((a,b)=>priority.get(b.claim)-priority.get(a.claim) ||
      (a.claim<b.claim?-1:1))
  }
  const cards=[...groups.values()].flatMap(group=>[...group.values()])
  const before=[...new Map(list(previous?.cards).flatMap(c=>list(c?.evidence)).map(e=>[e?.result,e])).values()]
  const withdrawn=before.filter(p=>p && evidence.get(p.claim)?.result!==p.result)
    .map(p=>({claim:p.claim,result:p.result,reason:'当前依据不足，停止引用'}))
  const updated=[...new Set(cards.filter(c=>c.evidence.some(p=>
    !before.some(v=>v?.claim===p.claim && v?.result===p.result))).map(c=>c.root))]
  choices.sort((a,b)=>b.rank-a.rank || (a.claim<b.claim?-1:1))
  return {asof:s?.asof??null,baseline:s?.baseline??null,usable,held,withdrawn,updated,
    cards,choices,leads}
}
