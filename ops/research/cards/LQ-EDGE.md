# LQ-EDGE　清算跳降的唯一极值

本次为已有题面复审。以下数字属于模型检查样例，当前版本仍需独立准入和求解。

## 问题的收窄

原题　在指定整美元网格中，最少恢复额的跳点及所有本金对的最大罚金降幅是多少？

操作解释　Liquidation.exitOK 同时要求合法还款量、残余门槛和恢复健康，least 再取最小额。

正式问题　在 2000 至 3600 的偶数本金网格中，最少恢复额的跳点及所有本金对的最大罚金降幅是多少？

## 机制与对照

- 对象　borrower / liquidator
- 规则　Aave V3 origin 5431379，入口 Liquid
- 控制权　forall even principals in 2000..3600 / forall actual whole second repayments / all ordered principal pairs and sharp equality
- 信息与观测　guard / first / remainingDebt / collateralCents / healthy / penaltyCents
- 资源与单位　whole quote in, collateral cents, debt 6 and collateral 8 decimals, prices 1e8
- 时限　secondCall
- 对照　InitialDebt，dust / residual exactly 1000 / cap / exit / below recovery / 3110 full / 3112 partial / any increasing pair including nonadjacent / CAP only restricts actual payment
- 终点　Borrower / Quote / SeizurePenalty / cents

## 独立核对

目标 `Liquidation.edgeLaw`，方向 `PROVE`。

见证　本金 3110 和 3112 时第二次分别至少还 1555、556，罚金为 24880、16896 分。

敏感性　删除 dustOK 后本金 3110 还 556 即恢复健康，余债 999，罚金 16888 分；原先强制还清的跳点消失。

盲回译　Liquidation.edgeLaw 对任意 d,z，least 等价于 d 为[2000,3600]内偶数且 z 在 d<3112 时为 d/2，否则为⌈5d/28⌉。任意最小解对 d<e 罚金下降当且仅当 d<3112≤e 且 19e+28≤28d，最大降幅7984仅见于3110→3112。未比较非最小解。

差异核对　罚金按分。最大下降 7984 分只比较各本金的最小恢复方案。

范围　限偶数本金 2000 至 3600，首笔偿还一半、次笔整美元实际偿还。只比较该路径的罚金。

保留理由　残债及健康度守卫产生非单调罚金，给出全域最大下降与唯一达到点。
