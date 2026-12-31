# ROLL-END　追加奖励反而削减准点解锁收入

本次为已有题面复审。以下数字属于模型检查样例，当前版本仍需独立准入和求解。

## 问题的收窄

原题　两名持有人等额锁仓。中途追加奖励后，甲在原第 7 天到期时取回本金并领取，奖励一定不少于未追加时吗？等到新奖励期末再取回能领多少？

操作解释　Rollover.rate 重设分配速率，first 与 tail 区分原到期和继续保留仓位的支付。

正式问题　两名持有人等额锁仓。任意合法正额追加奖励后，甲在原第 7 天取回本金并领取时的奖励都至少与未追加时相同吗？

## 机制与对照

- 对象　LockerA / LockerB / OwnerDistributor / StakingProxy / CvxLockerV2
- 规则　Convex CvxLockerV2 4f22038387ca4ce014dec3d7f5781a8e28051c13 / OpenZeppelin 3.4.2，入口 CvxLockerV2
- 控制权　For every t in 1..6 and positive k in 1..7, compare mode 0 day-7 reward against the same t with k=0 and mode 0. / For all positive top-ups, establish sharp day-7 extrema and the sign of the difference by k versus t. / For t in 1..6, k in 0..7 and each m in 1..3, measure the cumulative reward through the actual period finish. Only m=1 releases the principal there.
- 信息与观测　vetoEarly / rate / finishDay / firstRewardA / midCashA / midLockedA / midVotesA / midPendingA / midUnlockableA / newTermWeeks / tailRewardA / totalRewardA / totalRewardB / finalCashA / reserve
- 资源与单位　D=86400s, W=7D, P=10^18 atoms, U=D*10^12 atoms, rate=10^12 atoms/s
- 时限　OriginalDay7
- 对照　SameDayNoTopup，到期前一秒拒绝且回滚 / 不追加不调用零额通知 / 追加量低于、等于、高于旧速率阈值 / 到期未取回保留奖励权重 / 直接续锁与先退再新锁 / 两人全额结清
- 终点　LockerA / RewardToken / WalletCredit / RewardUnit

## 独立核对

目标 `Rollover.noDrop`，方向 `REFUTE`。

见证　第 4 天追加 14，原第 7 天可领 40，保留到第 11 天可领 56；无追加时第 7 天为 49。

敏感性　取消追加调用，k=0 时第 7 天恢复 49。删除第 7 天固定退出要求而允许等到新期末，同一笔追加下 40 变为 56。

盲回译　Rollover.noDrop 要求对任意自然数 1≤t≤6、1≤k≤7，首段金额 first(t,k) 不低于同一 t 下的 first(t,0)=49。failure 只需一例严格下降。未比较含尾段的总额、投票权或退出时间。

差异核对　只比较原到期日的首段所得，49 为未追加时的基准，尾段金额不计入终点。

范围　限两人等额锁仓、一次追加和列明的取回或续锁方式。未计等待成本，不把后续售价倒推当作主发现。

保留理由　追加重置奖励时钟，原到期日和新期末两种退出动作的到账不同。
