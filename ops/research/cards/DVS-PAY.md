# DVS-PAY　两池缺报结算与组合回款上限

本次为已有题面复审。以下数字属于模型检查样例，当前版本仍需独立准入和求解。

## 问题的收窄

原题　同标的、同到期的高区间多头与低区间空头各 100 份。两池按各自报告时钟完成确认后，合计回款一定不超过同值报告时的上限 99.70 吗？

操作解释　ReportPair.resolve 在主备期限都过后取各池拐点，joint 约束两次确认的共同时序。

正式问题　同标的、同到期的高区间多头与低区间空头各 100 份。两池按各自报告时钟完成确认后，合计回款一定不超过同值报告时的上限 99.70 吗？

## 机制与对照

- 对象　paired buyer / counterparty / primary provider / fallback provider / permissionless confirmer / treasury
- 规则　DIVA Protocol v1 1263828cd5c5b2192e876edef90444448e66176d，入口 ReportPairRef
- 控制权　For every one of 16 ordered time pairs m and every common input tick x in [0,25000], is buyer collateral at most 99700000 atoms? / For each pair of slots and tick, existence of a sorted single history, uniqueness of the two final values and their fee recipients / For each fixed tick, exactly the report/report, default/report, report/default and default/default value forms, allowing coincident values / For every positive all-in cost in atoms, separate existence and guarantee over ticks conditional on a fixed route, and existence over routes with or without synchronized default / For every legal scenario, per-pool coverage, the two-pool waterfall and the tenfold condition at 15000000 atoms of cost
- 信息与观测　mode / submittedCents / highElapsed / lowElapsed / highProvider / lowProvider / highFinalCents / lowFinalCents / highLongPaid / highShortPaid / lowLongPaid / lowShortPaid / highRemainder / lowRemainder / treasuryClaim / primaryClaim / fallbackClaim / buyerReceived / tenfoldAt15 / maximumCostAtFinal
- 资源与单位　collateral 1e-6, x in 0.01, report x*1e16, time seconds after expiry, 100 tokens per leg
- 时限　afterConfirmation
- 对照　CommonReportCap，Normal primary and fallback reports share x. All four time slots on each side and all sixteen chronological pairs, including ties, execute from one two-pool state. / Both inclusive deadlines and their next seconds. Six band endpoints and bends with neighbors. For each mixed route, the last failing tick and first passing tick in the favorable direction. / At expiry an open-pool redemption fails. Sender, method, pool, time, exact revert reason, empty log and successful later redemption checked. / Two confirmations and four full redemptions. Verify fee events, reserved amount zero, claim recipients, unspendable pool dust, per-pool conservation, buyer and counterparty payments. / At x=12500 test all 16 timing pairs. Every route includes attainable minimum and maximum. Default inputs ignored, normal reports not selectable independently.
- 终点　Buyer / Collateral / RedeemBoth / atoms

## 独立核对

目标 `ReportPair.preserved`，方向 `REFUTE`。

见证　x=12500 时正常同值报告 m=0 买方两腿合计 0，双池缺报且确认 m=15 时共 159.52；m=12、x=5000 时为 179.46。

敏感性　删除缺报必须同步的限制，m=12 的 179.46 超过同步路径上限 159.52。若移除缺报替代值、始终用 x，合计回到同值上限 99.70 以内。

盲回译　ReportPair.preserved 断言对所有自然数 m<16、x≤25000，高腿多头与低腿空头的买方合计所得均不超过99700000。两腿共用输入 x，允许单腿回退。未要求两腿同步回退，也未直接量化 joint 结算路径或给出收益下界。

差异核对　99700000 个原子是 99.70。两腿共用输入，回退标志分开，目标是上界，求解方向为寻找反例。

范围　固定双方持仓和抵押，每池实际确认后才计账。报告状态不可由买方指定，不含外部成交和收益概率。

保留理由　两池独立的确认时钟决定同一标的组合的回款上限，结果可约束支付承诺。
