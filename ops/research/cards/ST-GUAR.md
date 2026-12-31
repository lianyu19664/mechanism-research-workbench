# ST-GUAR　两种顺序的奖励边界

本次为已有题面复审。以下数字属于模型检查样例，当前版本仍需独立准入和求解。

## 问题的收窄

原题　双方在第 2880 至 4320 秒内依次解除，A 能否保证至少 21 且最多 28？

操作解释　Staker.secondAward 从剩余预算和剩余计量中计算后退出者的记账奖励。

正式问题　双方在第 2880 至 4320 秒内依次解除，无论谁先解除，A 的记账奖励是否始终在 21 至 28 之间，且两个端点都可达到？

## 机制与对照

- 对象　LP-A / LP-B / anyone after expiry / reward sponsor
- 规则　Uniswap V3 Staker v1.0.2，入口 UniswapV3Staker
- 控制权　forall order / forall first time / forall second time / both endpoints tight
- 信息与观测　veto / firstToken / A1 / B1 / unclaimed1 / claimedEighth1 / stakeCount1 / AStaked1 / BStaked1 / secondToken / A2 / B2 / unclaimed2 / claimedEighth2 / stakeCount2 / AStaked2 / BStaked2 / refund
- 资源与单位　seconds, RewardToken atoms, 1/8 seconds, Q128
- 时限　t4320s
- 对照　BothOrdersTightBounds，third party cannot act at 2879 / owner or third party at 2880 / same-second order / B first at 3801 and 3802 / failed repeated exit
- 终点　LP-A / RewardToken / UnstakeCredit / atoms

## 独立核对

目标 `Staker.bounds`，方向 `PROVE`。

见证　B 在 2880 或 4320 秒先退，A 固定在 4320 秒后退，credit 分别为 21 和 28。

敏感性　移除 B 对奖励池及计量分母的消耗，A 在 4320 秒直接按 firstAward 结算均得 28，原来的 21 消失。

盲回译　Staker.bounds 对自然数 i∈{1,2}、2880≤x≤y≤4320，要求1号所得恒在[21,28]内，且(i,x,y)为(2,2880,4320)、(2,4320,4320)时分别取21、28。未限定2号所得或时间单调性。

差异核对　i = 2 时第二次解除的是 A。同一时间也允许两个次序，界仅约束 A 的记账奖励。

范围　固定流动性比 3:4:1、奖励 96、退出窗口 2880 至 4320 秒。A 不能指定 B 的时点，限记账奖励。

保留理由　两种结算顺序给出可达到的共同下界与上界，可据此限定承诺。
