/** Pure read model. Inputs are one public D1 snapshot and the trusted control/index.json. */
export const STRATEGY_BASELINE = 'baba1ac091543c48dff9c64af6cd24a58621fd1e'

const ledger = {
  ST: {
    pin: '1de68c6e41211b386d673144dc249e2c1e9194ee32cd3ece3761700d11989db0',
    title: '同样延后解除，奖励差额可以反号',
    fact: '固定池与模拟仓位中，A 准点先解除记账 24。A 改在第 72 分钟后手解除时，B 在第 48 分钟先解除，A 记 21。B 在第 72 分钟同秒先解除，A 记 28。',
    friction: '到期后第三方也能触发解除。A 不能靠等待锁定多出的 4 个奖励单位，记账后能否卖出仍未知。',
    hypothesis: '若两条路径同价足额售出，单位价为 p，延期多花 C，有利路径要优于准点须有 4p > C。另一个见证已少记 3 个单位。',
    next: '核对两种顺序在整个允许时间窗内共同保证的记账下限。'
  },
  'ST-GUAR': {
    pin: 'd55dfba8d778087ee148eec997c56b9d5ff398bc43e9f8149a3b5210719c3485',
    title: '整个窗口内，A 的记账奖励介于 21 与 28',
    fact: '在第 2880 至 4320 秒内依次解除，两种顺序合起来的紧界为 21 至 28。两个端点都有 B 先解除的见证。',
    friction: '下界保护记账数量。谁先触发、可卖多少以及何时到账仍影响可兑现收入。',
    hypothesis: '把可售数量限制在已证边界内，扣清其他净损失后，能否排除一部分十倍情景？',
    next: '将数量上限、其他损失和初始本金换算为达标所需的最低执行价。'
  },
  'ST-MULT': {
    pin: 'a8e22977298555d60f60e5a60c31d6d69796dfac5c9757f459bed100daf3b5ca',
    title: '十倍目标有必要价格门槛',
    fact: '本金 100、其他净损失至少 2、可售整数数量不超过记账奖励时，十倍终值要求单位执行价至少 32.2143。可售数至多 21 时，至少 42.9524。两者均按万分之一向上取整。',
    friction: '价格达到门槛仍须同时满足建仓资金、足额深度、结算顺序与截止前到账条件。',
    hypothesis: '同一笔本金能否取得该仓位，并在同一条可达路径上及时兑现足额奖励？',
    next: '核对初始资金占用和分档卖出净回款。若可证明的全域净增量上界低于 900，就排除此域。'
  },
  LQ: {
    pin: '6f5b578f6cd7f72954d31915a0fa3ee6ef665024da9e95d47bbf69c4968882ec',
    title: '原债务较小，借款人罚金反而更高',
    fact: '同初始健康度、首次最大清算、第二次最小整美元恢复时，原债务 2800 的罚金为 224，原债务 3360 的罚金为 182.40。',
    friction: '最低余款规则迫使前一例清债。后一例仍欠 1080。罚金比较没有覆盖剩余债务风险。',
    hypothesis: '若还款规模可控，调整余额能否在同资本、同期限下减少罚金，并覆盖融资和残债风险？',
    next: '锁定整美元网格上最小合法恢复额发生跳变的位置，再比较总净损失。'
  },
  PF: {
    pin: 'd81a77e4269cf927d0030c835016303e4838d174865ab9a5b9a32210a3b5726e',
    title: '首尾费率相同，资金费仍可由收入变支出',
    fact: '相同价格路径、两个整日、固定空头下，交换偏斜顺序后，资金费从收入 6.30 变为支出 6.30 sUSD，终点费率均为零。',
    friction: '首尾费率没有记录中间累积。这里只算资金费分量，价格盈亏、保证金与交易成本另计。',
    hypothesis: '能否用中间费率变化的上限约束最坏资金费支出，让套保准备金覆盖这项支出？',
    next: '在相同持仓、期限和价格范围内求资金费支出的紧上界。'
  },
  RT: {
    pin: '64db07021f865ed63f18b42ac9b17e384758753637395588c444636707888ac2',
    title: '强制多卖一个单位，最优净收款反而少 4',
    fact: '一次性强制整笔成交时，卖 350 个单位最多净收 340，卖 351 个单位最多净收 336。',
    friction: '第二条腿的容量和启用费是合成条件。多卖一个单位后，原来的整笔分配不可行。',
    hypothesis: '若允许留下一个单位，旧分配加上余仓可回收净值，能否覆盖延后处置的全部成本？',
    next: '允许少成交后，检查旧分配能否复用，并把剩余库存、到期责任和费用计入同一净额。'
  }
}

// New editions quote only the pinned, published digest. These prompts are separate questions.
const questions = {
  'BA-FAIR': {
    friction: '方向总分汇总了多笔订单。原卖方在扣费后拿到多少，还取决于成交集合、统一价格和费用分担。',
    hypothesis: '若要求原卖方逐单不减收，还能保留多少新增成交？需要谁支付多少补偿？',
    next: '只用同批实际提交的基准报价。固定其他方向，分别计算过分数线和保住原订单净到账的最低总支付。'
  },
  'LP-JOINT': {
    friction: '两种币的手续费必须来自同一条价格路径。按终点价格折算，还须核对分账、取整与退出深度。',
    hypothesis: '共同可得的费用扣除换回成本后，能否覆盖同一仓位的库存损失？',
    next: '保留每步的方向、活跃流动性和币种。把同一条路径的可领费用与撤仓净值一起和持币基线比较。'
  },
  'WQ-CLIP': {
    friction: '申请总量、逐笔可领权和截止前到账是三项不同的数。合并估值会抹去每笔请求的上限。',
    hypothesis: '给定到期负债，逐笔可领额达到哪一档，才有可能按期清偿？',
    next: '按各自报告汇率逐笔核算，再核对队列顺序、锁款、领取权限和实付时间。到期后到账的部分单列。'
  },
  'LQ-EDGE': {
    friction: '罚金只覆盖借款人的一项成本。恢复健康所需的最小整额还取决于余额门槛，清算人未必选择它。',
    hypothesis: '把债务移到相邻档位，节省的罚金能否覆盖调仓、融资和残债风险？',
    next: '在临界点两侧保留合法还款、剩债和剩余抵押。以同一初始净资产比较到期可用净额。'
  },
  'RT-FEES': {
    friction: '路由启用费按实际使用的腿支付。容量、整数报价和整笔成交要求会共同改变可选分配。',
    hypothesis: '哪一档启用费使多卖一个单位带来的额外毛收入恰好耗尽？若允许少卖，结论是否保留？',
    next: '对照费用门槛两侧及等号。分开记录垫资、实际扣费和未卖库存的到期处置成本。'
  },
  'PF-BOUND': {
    friction: '资金费支出的上界只约束这一项。保证金、价格浮亏和资金占用可能在更早时点形成现金缺口。',
    hypothesis: '在相同方向和持仓下，按最坏资金费预留后，还需多少流动资金才能维持到期？',
    next: '逐个重算时点核对付款、可用保证金和补仓截止时间。将期间峰值需求与终点累计支出分列。'
  },
  'ST-CASH': {
    friction: '解除时记账的奖励，需要经过领取、足额卖出和结算才能使用。不同路径的最好数量与最好价格不能拼接。',
    hypothesis: '同一笔本金能否取得仓位并按期卖出？扣除新增等待成本后，延期相对准点还剩多少净增量？',
    next: '把建仓占用、领取时点、分档卖出和最终到账列在同一时间轴。比较总终值时另列准点基线，避免重复计入已有奖励。'
  },
  'YRD-GRID': {
    lead:'YRD',
    friction: '目标是一次实收至少 1000 个底层单位。最大实收相差 1520，反映可动用本金的变化。比较净值还须计入剩余份额和费用。',
    hypothesis: '若持有人能指定顺序，调换顺序后能否用更少的份额按期清偿同一笔债务？',
    next: '将整份细化到最小单位，核对临界请求的分摊取整、回滚与实收。拆单须从上一笔成交后的状态继续。'
  },
  'CT-LIQ': {
    lead:'CT-CASH',
    friction: '只比较计息后一次按份赎回的现金。剩余份额仍归供款人，单次少拿的金额不能当作永久损失。',
    hypothesis: '同样本金和截止时间下，改按底层金额赎回或分次赎回，能否缩小现金缺口？',
    next: '从同一计息后状态分别执行各方案，逐笔扣减池内现金与份额。分列截止前净到账和余份的后续回收。'
  },
  'VEST-CAP': {
    lead:'VEST',
    friction: '只可在原期限的 1% 至 50% 间按整百分比决策一次，含半程。净释放至少 10r 份配对凭证 P 时，只计同一持有人预充 100 C 后至原到期日累计转回的 C。转回 75 C 时，持有人较预充前少 25 C。',
    hypothesis: '若允许多次退出和重存，同样净释放目标下，原到期日累计转回的 C 能否提高？',
    next: '先扣除重锁的 P，再逐次核对归属基数与 C 到账。分列预充成本与提前释放 P 的实际回款，保持不追加托管代币的约束。'
  },
  'OCX-BANDS': {
    lead:'OCX',
    friction: '十倍指按同一到期价逐仓计算的标的币总回款达到全部投入的十倍。达标区间没有给出成交概率、建仓资金峰值或实际支付保证。',
    hypothesis: '计入净权利金、垫资成本和全部费用后，是否仍有到期价能使这组仓位达标？',
    next: '逐仓保留取整和抵押占用。在同一可建仓路径上核对总投入、资金峰值、终局报价和买方实收。'
  },
  'ECP-PEN': {
    lead:'ECP',
    friction: '罚没窗口总量每格 20 ETH，逐户余额和后续损耗每格 0.0001 ETH。5 ETH 的保证只到中期扣款结束，提款前还可能发生损耗。',
    hypothesis: '在没有外部净流入的条件下，哪些窗口总量能使所有允许的分布在提款时仍可实收至少 5 ETH？',
    next: '分别核对提款资格和等待期限。用后续损耗下界排除不足的余额，再用损耗上界检查能否保证实收。'
  },
  'RP-BURN': {
    lead:'RP-SWEEP',
    friction: '原存款为 100 ETH。固定 1 rETH 兑 1 ETH，单次销毁以 0.01 rETH 为一档。拒绝后仍持有凭证，眼前少收的 ETH 不能直接计作永久损失。',
    hypothesis: '同一笔外部账单加上费用后，在不同排队长度下，一次销毁能否按期支付？',
    next: '账单和外部费用按 0.01 ETH 计。逐项核对回流后的可兑额，另列未销毁的 rETH，再放宽零存款费和固定兑换率。'
  },
  'LRC-ORDER': {
    lead:'LRC',
    friction: '清算报价为 100 LUSD/ETH，卖价门槛适用于之后的 ETH 出售。三仓内的 LUSD 供给不足以支持 40000 LUSD 终值，须另有外部买方和新增流动性。',
    hypothesis: '若存款人不能指定清算顺序，同一可成交卖价和深度能否让两种顺序都达标？',
    next: '分开核对两种顺序下能提取的 LUSD 和 ETH。按 LUSD/ETH 计价，只加上可成交的 ETH 净回款，扣一次退出费。'
  },
  'ROLL-END': {
    lead:'ROLL',
    friction: '第三方出资追加奖励。1 个奖励单位 U 为 86400 × 10¹² 个代币原子。只计按期卖出的整 U，每 U 的报价步长为 0.0001 个计价单位。第 11 天才取回的本金不能计入第 7 天现金。',
    hypothesis: '若统一到账期限，保留过期仓位多领的奖励能否覆盖延迟取回本金的融资成本？',
    next: '分别核对原期末和新期末的可售奖励、实际成交量和到账日。本金只计一次，仍在续锁的本金单列。'
  },
  'YRD-CAP': {
    parent:'YRD-GRID',
    friction: '要求两种顺序都达标时，须用同一笔整份请求。调用者仍可指定顺序。实收和缺口按底层资产的百万分之一计，份额差和实收差不能相加。',
    hypothesis: '若外部资金须填平缺口，指定顺序节省的融资费用能否抵消执行成本？',
    next: '固定同一账单和份额上限，分别核对两种要求下的一次实收、最低缺口与剩余份额价值。'
  },
  'CT-SIZE': {
    parent:'CT-LIQ',
    friction: '只允许一次成功赎回。先观察再选份数要求读数至执行期间状态不变。份数按 cToken 原子计，费用和外部备用金按底层资产原子计。备用金不能让失败的请求通过。',
    hypothesis: '若观察借款量需要花费或等待，能省下的补款是否足以覆盖这些成本？',
    next: '核对观察与提交之间余额能否变化。按同一借款区间比较两种指令的最低补款，另列未赎回份额。'
  },
  'VEST-CASH': {
    parent:'VEST-CAP',
    friction: '同一持有人预充 100 C，成本计入本金。数量按 0.01 C 计，预充单价和卖价上限每 C 一格为 0.0001 个计价单位，费用和回款精确到百万分之一。正延迟使到期转回的 C 无法按时变现。',
    hypothesis: '把预充资金占用、成交深度和结算时间放在同一条路径上，门槛对应的数量能否在原到期日前卖出并到账？',
    next: '分列提前转回和到期转回的 C，只计截止时已结算的款项。其他投入的回收额不得超过该笔投入。'
  },
  'OCX-WINDOW': {
    parent:'OCX-BANDS',
    friction: '价格每格 0.00000001 Q/U，金额每格 10⁻¹⁸ U。买方自有资金承担正额净权利金、前期费用和垫资，返还额至多等于垫资。买方不能选择终价，达标区间不代表落入概率。',
    hypothesis: '同一组仓位计入实际垫资、返还和结算费用后，还有多宽的价格区间能逐价达标？',
    next: '固定可建仓的资金安排。沿用同一个终价逐仓取整，检查整个区间，逐项核对预留、返还与额外扣费。'
  }
}
// A review prompt cannot publish a result, admit a claim or change the work queue.
const leadChecks = {
  ECP: '固定 64 户的余额总和、各户有效余额与全网罚没额。交换余额分布，逐户核对扣款上限与罚后总额。',
  'RP-SWEEP': '固定兑换率和持仓，分别核对回流前、回流后和再分配后可调用的 ETH。比较一次销毁 rETH 的最大实收。',
  LRC: '仅将第三仓抵押增加 0.01 ETH。按两种顺序逐仓核对恢复模式、抵债上限和存款人实得，再比较十倍所需卖价。',
  ROLL: '对照追加与不追加奖励两条路径。分别核对原七天期末立即解锁和到期未取回时的已领、待领与后续权重。',
  YRD: '分别核对相邻整份请求的分摊取整、整单容损和实际转账。拆单时从前一次执行后的状态继续计算。',
  OCX: '在每个行权点及区间内逐仓结算，分别检查达标区间和缺口。用同币种、同期限的全部投入作分母。',
  'CT-CASH': '从同一计息后状态核对可赎回的最大整份数、实付现金与未赎回份额。另列以后才能到账的部分。',
  VEST: '在同一截止日比较单领、退出和重存。分列已领、净释放、重锁与仍未归属的余额，单独检查改变最优选择的临界点。'
}
const leadReview = '先核对来源版本、付款方、可达路径与到期净额，再决定是否立题。'

// This query runs in the SAME read batch as the public snapshot and is never returned verbatim.
// A later baseline may preserve an earlier certified result. Use that result's own archived policy.
export const STRATEGY_PROVENANCE_SQL = `SELECT r.id,r.claim,s.baseline,s.phase,s.parent_result,
    s.run,m.witness AS trace,m.source,r.semantic,q.spec_digest,
    json_extract(a.value,'$.formalizes') AS formalizes,json_extract(a.value,'$.lead_digest') AS lead_digest,
    json_extract(a.value,'$.parent') AS parent,json_extract(a.value,'$.relation') AS relation,
    json_extract(a.value,'$.requires') AS requires,
    (SELECT path FROM pinned_paths WHERE sha=s.baseline AND path='control/bindings/'||r.claim||'.json') AS inputs
  FROM results r JOIN subjects s ON s.id=r.task AND s.claim=r.claim AND s.semantic=r.semantic
    JOIN claims q ON q.id=r.claim AND q.semantic=r.semantic AND q.result_id=r.id
    JOIN digests d ON d.result=r.id AND d.live=1 AND d.kind=r.polarity
    JOIN manifests m ON m.task=r.task AND m.mismatch=0 AND m.cases>=128 AND m.mutants>=6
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
    AND json_extract(a.value,'$.source')=m.source AND json_extract(a.value,'$.scope')=r.scope
    AND json_extract(a.value,'$.receiptScope')='REFERENCE'
    AND (SELECT count(*) FROM receipts w WHERE w.task=s.id AND w.consumed IS NOT NULL
      AND w.subject_hash=s.subject_hash AND w.verified=1 AND w.scope='REFERENCE')=7`

const list = v => Array.isArray(v) ? v : []
const one = (rows, pred) => {
  const matches = list(rows).filter(x => x && pred(x))
  return matches.length === 1 ? matches[0] : null
}
const nat = n => Number.isSafeInteger(n) && n >= 0
const pin = n => typeof n==='string' && /^[a-f0-9]{64}$/.test(n)
const sha = n => typeof n==='string' && /^[a-f0-9]{40}$/.test(n)
const direction = c => c.goal === 'REFUTE' ? 'REFUTED' : 'PROVED'
const validProof = (p,c,asof) => p && p.scope === c.scope && p.roles === 7 &&
  p.mismatch === 0 && nat(p.cases) && p.cases >= 128 && nat(p.mutants) && p.mutants >= 6 &&
  nat(p.verified_at) && p.verified_at <= asof && /^R[a-f0-9]{32}$/.test(p.id) &&
  /^[1-9][0-9]*$/.test(p.run)

// The proof and its admission must both still be active, even when the short
// run history no longer contains either job. Never substitute the latest admission.
function certified(p,c,phase) {
  return p.active===1 && Array.isArray(p.issues) && !p.issues.length && p.phase===phase &&
    p.state==='CERTIFIED' && p.variant==='NORMAL' && p.job_state==='ALL_GREEN' &&
    p.spec_digest===c.spec_digest && p.source===c.source
}
function admissionMatches(s,c,n,p) {
  const prior=one(s.proofs,v=>v.subject_hash===p.prior)
  return pin(p.prior) && pin(p.core_hash) && validProof(prior,c,s.asof) && certified(prior,c,'ADMIT') &&
    prior.id===n.admitted && prior.claim===c.id && prior.polarity==='ADMITTED' &&
    prior.baseline===p.baseline && prior.core_hash===p.core_hash && prior.verified_at<=p.verified_at &&
    prior.parent_result===p.parent_result
}

function receipt(s,c,n,parent) {
  const id = n.result_id
  const p = one(s.proofs,v=>v.id===id)
  const d = one(s.digests,v=>v.id===id)
  if (n.stage!==direction(c) || !validProof(p,c,s.asof) || p.claim!==c.id ||
      p.polarity!==n.stage || !d || d.claim!==c.id || d.kind!==n.stage ||
      d.name!==c.digest.name || d.body!==c.summary || d.next_move!==c.digest.next) return null
  // The original, static public snapshot predates provenance. Never use that fallback for new editions.
  const legacy = !Object.hasOwn(s,'provenance') && s.baseline===STRATEGY_BASELINE &&
    Object.hasOwn(ledger,c.id) && ledger[c.id].pin===c.spec_digest
  const a = one(s.provenance,v=>v.id===id)
  if (!legacy && (!a || !sha(a.baseline) || a.claim!==c.id || a.phase!==c.goal ||
      !certified(p,c,c.goal) || !admissionMatches(s,c,n,p) || p.baseline!==a.baseline ||
      p.summary!==d.body || p.parent_result!==a.parent_result || list(s.withdrawn).some(v=>v?.id===id) ||
      a.parent!==(c.parent??null) || a.relation!==(c.relation??null) || a.requires!==(c.requires??null) ||
      n.spec_digest!==c.spec_digest || p.source!==a.source || p.trace_hash!==a.trace ||
      a.formalizes!==(c.formalizes??null) || a.lead_digest!==(c.lead_digest??null) ||
      a.run!==p.run || a.spec_digest!==c.spec_digest || a.semantic!==c.semantic ||
      a.source!==c.source || !pin(a.trace) || a.parent_result!==(parent?.result??null))) return null
  const runs = list(s.runs).filter(v=>v?.run===p.run)
  if (runs.length>1 || runs.some(v=>v.claim!==c.id || v.state!=='CERTIFIED' ||
      v.variant!=='NORMAL' || v.phase!==c.goal || v.code!==n.stage)) return null
  const path = 'control/bindings/' + c.id + '.json'
  const r = {claim:c.id,result:id,polarity:n.stage,run:p.run,verifiedAt:p.verified_at,
    scope:c.scope,baseline:a?.baseline??s.baseline,inputs:legacy||a?.inputs===path?path:null,artifact:'diff'}
  if (n.stage==='REFUTED') {
    const counter = one(s.counterexamples,v=>v.claim===c.id)
    if (counter?.summary!==c.summary || !pin(counter?.trace_hash) ||
        (!legacy && (counter.origin!==id || counter.trace_hash!==a.trace))) return null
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
  if (!c || c.live!==true || !['PROVE','REFUTE'].includes(c.goal) || c.receiptScope!=='REFERENCE' ||
      ![c.spec_digest,c.semantic,c.source].every(pin) || !c.digest?.name || !c.digest.next ||
      ![c.summary,c.scope,c.digest.name,c.digest.next].every(v=>typeof v==='string' && v.trim()) ||
      !/^[A-Z][A-Z0-9_-]+$/.test(c.id)) return null
  if (Object.hasOwn(ledger,c.id)) {
    const rule = ledger[c.id]
    const parent = c.id==='ST-MULT'?'ST-GUAR':c.id==='ST-GUAR'?'ST':null
    return rule.pin===c.spec_digest && c.root==='ROOT-'+c.id.split('-')[0] &&
      c.parent===parent && c.goal===(parent?'PROVE':'REFUTE') ? rule : null
  }
  const q=questions[c.id]
  if (q?.lead && (c.formalizes!==q.lead || c.root!=='ROOT-'+q.lead || !pin(c.lead_digest) ||
      c.parent!==null || c.goal!==(c.id==='VEST-CAP'?'PROVE':'REFUTE'))) return null
  if (q?.parent && (c.parent!==q.parent || c.goal!=='PROVE' || c.formalizes!=null ||
      (q.parent==='VEST-CAP' ? c.requires!=='PROVED' || c.relation!=='CONDITIONAL' :
        c.requires!=='REFUTED' || c.relation!=='REVISION'))) return null
  if (c.parent && (c.formalizes!=null || !['PROVED','REFUTED'].includes(c.requires) ||
      !c.relation || c.relation==='FORMALIZES')) return null
  if (!c.parent && (c.requires!=null || c.relation!=null)) return null
  // A future signed edition can publish its exact digest. Never borrow another
  // edition's economic assumptions by prefix or family.
  const prompts=q??{
    friction:'当前结论仅适用于所列范围。额外资金、成交条件和到账期限须分别核对。',
    hypothesis:'在同一资金来源与截止期限下，结论能否转化为可用净额？',
    next:c.digest.next
  }
  return {...prompts,title:c.digest.name,fact:c.summary}
}

/** Pure synthesis. Claims can arrive out of order. A missing ancestor suppresses its descendants. */
export function synthesizeStrategy(s,catalog,{baseline=STRATEGY_BASELINE,previous=null}={}) {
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
    if (!rule || !n || ['root','title','question','anchor','scope'].some(k=>n[k]!==c[k])) {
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
        status:'收益假说待检验，最大损失未知',next:rule.next,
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
    const order=Object.keys(leadChecks)
    const priority=new Map()
    for (const n of list(s.nodes)) {
      if (n?.stage!=='READY' || n.result_id!==null || n.scope!=='线索待独立准入' || typeof n.id!=='string' ||
          typeof n.question!=='string' || !n.question.trim() ||
          list(catalog?.claims).some(c=>c?.id===n.id && c.live===true)) continue
      if (n.formal_id || priority.has(n.id)) continue
      priority.set(n.id,nat(n.priority)?n.priority:0)
      const review=Object.hasOwn(leadChecks,n.id)?leadChecks[n.id]:leadReview
      leads.push({claim:n.id,question:n.question,review,status:'线索待独立准入'})
    }
    const tie=id=>Object.hasOwn(leadChecks,id)?order.indexOf(id):order.length
    leads.sort((a,b)=>priority.get(b.claim)-priority.get(a.claim) || tie(a.claim)-tie(b.claim) ||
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
