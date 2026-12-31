# RP-BURN　rETH 回流与单笔兑付上限

本次为已有题面复审。以下数字属于模型检查样例，当前版本仍需独立准入和求解。

## 问题的收窄

原题　若兑换率和持有人份额均未改变，rETH 将超额抵押回流至存款池再分配，能否保证原先可以一次烧毁换回的 ETH 仍能如数到账？

操作解释　RocketSweep.liquid 先留出待匹配池资金，moved 在回流后重新分配并重算即时可兑额。

正式问题　若兑换率和持有人份额均未改变，在给定的排队状态和整百分之一份额网格内，能否保证所有原先可一次销毁的 rETH 数量在回流和再分配后仍可一次销毁？

## 机制与对照

- 对象　holder-A / node-B / caller-C / token / vault / pool / queue
- 规则　Rocket Pool 8d4d5c0f1b810f97ca42cd1ceece0e7c81eb81ee with OpenZeppelin 3.4.2，入口 RocketTokenRETH
- 控制权　all n in 0..3 / all q in 1..10000 / same q in both snapshots / one request chosen before n for guaranteed bills / nonnegative integral retained and assigned amounts under funding constraints for the conservation identity
- 信息与观测　vaultBefore / nodeBefore / capacityBefore / liquidBefore / okBefore / paidBefore / remainingBefore / drawBefore / recycled / matched / vaultAfter / nodeAfter / capacityAfter / liquidAfter / okAfter / paidAfter / remainingAfter / drawAfter / directFinal / vaultFinal
- 资源与单位　0.01 ETH or rETH per unit, wei on EVM, integer counts and flags, same block per comparison
- 时限　sameBlock
- 对照　beforeRecycle，no queue / exactly funded / one cent excess / only direct ETH / both paths fail / rollback leaves shares intact / assignment count clipped / transfer from vault / same exchange quote and opening wallet after restore
- 终点　holder-A / rETH / BurnCapacity / hundredthRETH

## 独立核对

目标 `RocketSweep.stable`，方向 `REFUTE`。

见证　排队三项时同一笔 72 rETH 原可兑 72 ETH，回流后上限降为 10，整笔拒绝并保留原 100 rETH。

敏感性　去掉回流步骤，同一队列及持仓仍可兑 72；改为无排队的给定快照，回流后上限为 76。

盲回译　RocketSweep.stable 要求对任意自然数 n≤3、1≤q≤10000，若 q 不超过划转前额度 first(n)，则也不超过划转后额度 last(n)。未要求所有 n 共用一个可覆盖指定账单的 q。

差异核对　每格 0.01 rETH。整笔请求在同一状态下比较，数量可随状态变化。

范围　固定一比一和零存款费，限同区块单次销毁。拒绝不等于本金损失。

保留理由　排队资金优先权改变一次销毁的现金可得性，同额持仓会得到不同执行结果。
