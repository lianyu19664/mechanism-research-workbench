# VPR-FREE　连续保留配对资产的最低锁量

本次为已有题面复审。以下数字属于模型检查样例，当前版本仍需独立准入和求解。

## 问题的收窄

原题　初存 100 E、锁 1000 P。自首个季度末起持续锁定至多 L 个 P，365 天前一秒累计到账至少 49 C。允许任意领取和全退，额外正额存款至多一至四次时最低整数 L 各是多少？

操作解释　VPR.valid 同时约束余额、锁量和有效操作，plan 在同一整秒截止前累计领取。

正式问题　初存 100 E、锁 1000 P。自首个季度末起持续锁定至多 L 个 P，365 天前一秒累计到账至少 49 C。允许任意领取和全退，额外正额存款至多一至四次时最低整数 L 各是多少？

## 机制与对照

- 对象　VestingHolder / Vester / RewardTrackerMock / EscrowAsset / PairAsset / ClaimableAsset
- 规则　GMX Vester fe55c4ba8911ae2378b50bfb9bece5ee50cf2af8，入口 Vester
- 控制权　For each known post-initial deposit budget n in 1..4, one funded integer-second schedule at cut n reaches 49 C by second 31535999. / For every integer L and every normalized schedule satisfying the same budget and persistent pair constraint, a successful receipt implies cut n ≤ L. / The EVM replay checks selected schedules only. Unlimited deposits and costs are outside this claim.
- 信息与观测　elapsed / freePairAtQuarter / finalPairLocked / hit49 / paidHi / paidLo / balanceHi / balanceLo / cumulativeHi / cumulativeLo / walletEHi / walletELo
- 资源与单位　E、C、P 按 10⁻¹⁸ 原子，L 为整份 P，时间为秒。观测按十亿原子分商余。
- 时限　QuarterToBeforeMaturity
- 对照　DepositBudget，All four adjacent lock minima and their one-P lower neighbors are mandatory. / L=250 distinguishes three replenishment opportunities from four. / The 320 P full-term control reaches 49 C one second too late. / Split claims add two separately rounded pieces per interval. Full exits reset cumulative amounts instead of increasing the base.
- 终点　VestingHolder / PairedToken / MinimumLockCap / WholeP

## 独立核对

目标 `VPR.frontier`，方向 `PROVE`。

见证　季度末后持续锁定上限 250 P，目标 49 C。三次补存最低 252 P，四次最低 243 P，故只有后者可行。

敏感性　移除到期前一秒的限制，320 P、一次补存的整期对照在到期秒达到 49 C，早一秒未达。

盲回译　VPR.frontier 断言 n 取 1 至 4 时，后段限额 L（单位 0.1U）的最小自然数值依次为 321、270、252、243。各阈值均有合法方案，首投 100U，前段至多四分之一年并清仓，全年届满前共领取至少 49U。未覆盖 n>4。

差异核对　内部 lock 把 P 除以 10，0.1 U 对应外部 1 P。L 按整份 P 计，时限是全年到期前 1 秒。

范围　允许归一化时间表内重复领取、退出和一至四次正额补存。49 C 为预充款转回。

保留理由　固定时间限制下，合法补存次数改变持续占用上限和可留用凭证。
