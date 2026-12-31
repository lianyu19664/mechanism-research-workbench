# CJX-CLOCK　一次计息改变足额清偿的期限

本次为已有题面复审。以下数字属于模型检查样例，当前版本仍需独立准入和求解。

## 问题的收窄

原题　借款本金、还款区块、现金预算与利率模型均固定。中途只多做一次公开计息，原本足额的预算一定还够清偿吗？

操作解释　Checkpoint.rate 在利用率超过折点后改变下一段利率，account 由累计指数确定。

正式问题　借款本金、还款区块、现金预算与利率模型均固定。中途只多做一次公开计息，原本足额的预算一定还够清偿吗？

## 机制与对照

- 对象　借款人 / 存款人 / 资金补充方 / 市场
- 规则　Compound V2 a3214f67b73310d547e00fc578e8355911c9d376，入口 CErc20Immutable
- 控制权　For every integer n in 0..10000 compare two schedules at the same offset 400000+100n. / If the first full repayment succeeds for m=0 then it succeeds for m=1. One failure refutes this implication. / For every such n and every natural top-up c in underlying atoms, characterize sufficiency for both m in {0,1}.
- 信息与观测　preFinalRate / accountDue / reserves / firstGuard / firstPayment / firstRemainingDebt / topUp / terminalWallet
- 资源与单位　借款后 400000+100n 区块。m 为额外计息标记。利率列每格每区块 10⁻⁷，金额列每格 0.1 币即 100000 原子，补款阈值 c 以原子计。
- 时限　TerminalBlock
- 对照　AccrualSchedule，同块重复计息 / 利用率等于折点 / 利用率超过折点 / 预算恰足 / 预算首个缺口 / 回滚 / 补款少一最小单位 / 补款恰足
- 终点　Borrower / Underlying / FullRepayment / TenthAsset

## 独立核对

目标 `Checkpoint.preserved`，方向 `REFUTE`。

见证　n=6000 时原路径恰能还 1100000，额外计息路径须再补 64800；n=2884 与 2885 相邻两格跨过预算。

敏感性　去掉第 400000 区块的中间计息，n=6000 时缺口归零，最迟还款格从 2884 变为 6000。

盲回译　Checkpoint.preserved 断言任意自然数 n≤10000，时钟0应付额若≤1100万，时钟1亦然。failure 要求存在反例，n=6000 时两额为1100万、1164.8万。仅比较 due，未约束实际账户余额。

差异核对　due 每格为 0.1 币。1100 万格对应 110 万币，模型比较给定预算与应付额，未断言钱包实际足额。

范围　固定本金、利率模型与百区块网格，只比较首次全额清偿和补款，不推断清算权。

保留理由　额外计息改变同一预算的最迟全额还款区块，简式另由账户指数与总债义务约束。
