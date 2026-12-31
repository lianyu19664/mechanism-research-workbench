# OCX-WINDOW　到期价误差与十倍净回款的投入上限

本次为已有题面复审。以下数字属于模型检查样例，当前版本仍需独立准入和求解。

## 问题的收窄

原题　已知到期价可能偏离预设中心上下各 30，计入净权利金、费用和垫资回收后，何时存在一个完整价格窗口，让每个终值下的净回款都达到期初投入的十倍？

操作解释　OptionBands.netWindow 先固定中心后覆盖整段，两组 credit 各自除整再求和。

正式问题　已知到期价可能偏离预设中心上下各 30，计入净权利金、费用和垫资回收后，何时存在一个完整价格窗口，让每个终值下的净回款都达到期初投入的十倍？

## 机制与对照

- 对象　spread buyer / matched writer / settlement pool
- 规则　Opyn GammaProtocol 841f81d9d05da9d27277b5775edfbb48c4012d2a，入口 OptionBandsRef
- 控制权　all positive net premiums, nonnegative entry fees, reserve, refund up to reserve, and terminal charge in U atoms / one full window with centre m fixed before any realized p, then every integer p with |p-m| <= r, all vaults priced at this p / existence of such a centre at r=3000000000 iff the budget inequality holds, plus all centres and radii at or above this radius and demand / at baseline cost 0.03 U with zero extra flows, all centres and radii including equality and one-tick overshoot
- 信息与观测　price8 / buyerAHi / buyerALo / buyerBHi / buyerBLo / jointHi / jointLo / writerAHi / writerALo / writerBHi / writerBLo / residueAtoms / meetsTenfold
- 资源与单位　price Q/U and oTokens 1e8, signed fixed point 1e27, U atoms 1e18 split in base 1e9
- 时限　afterFinalization
- 对照　TenTimesCommitted，each strike and adjacent ticks / inside and outside all four decision endpoints / two separate floors at price 240 / two equal global peaks and interior shortfall / price range endpoints and signed carry across l=79999 / counterparty refund and zero, one or two residual U atoms / full 90..120 and 180..240 bands at 333333333333333332 atoms with each endpoint shifted by one tick both ways / at 240 each spread floors separately, so increasing the terminal charge by one atom rules out every full radius-30 window / baseline at 0.03 U with no extra cash flows, two adjacent optimal centres and one-tick failures on either side / precommitted ledger, valid refunds and full window required even at boundary, endpoints cannot bridge the price gap
- 终点　Buyer / Underlying / NetSettlement / atoms

## 独立核对

目标 `OptionBands.windowLaw`，方向 `PROVE`。

见证　中心 210、半径 30，价格 180、240 两端分别记 333333333333333333、333333333333333332 原子，后一数为窗口上限。

敏感性　移除逐腿取整，价格 240 时两笔各 40/240 的支付合并后取整为 333333333333333333，比原值多 1 原子。

盲回译　OptionBands.windowLaw 对任意五项自然数参数，存在半径30亿、全窗达标的合法窗口，当且仅当 保费正、退款≤准备金且10×(保费+费用+准备金)+附加费≤333333333333333332+退款。取等时半径≥30亿仅中心210亿、半径30亿可行，超限无解。未穷举低成本窗口。

差异核对　半径 30 亿个价格刻度对应 30，中心 210 亿对应 210。扣费覆盖比较的是完整窗口。

范围　同一到期价、正权利金、垫资回收不超过本金，费用外给。仅刻画窗口存在性，不保证报价落入窗口。

保留理由　同价结算与逐腿舍入决定完整窗口可承受的成本，包含一原子的区分边界。
