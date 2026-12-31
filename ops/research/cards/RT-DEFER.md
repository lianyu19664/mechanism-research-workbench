# RT-DEFER　保留库存的价值与强制清仓的临界成本

本次为已有题面复审。以下数字属于模型检查样例，当前版本仍需独立准入和求解。

## 问题的收窄

原题　持有 351 单位，第二条卖出路径最多接收 350。余货有独立净估值，留货另付一次固定费用。一次决策中哪些卖出数量和分配最优，何时强制全部卖出不会损失价值？

操作解释　Routing.optimum 比较 0 至 351 的全部卖量及合法分配，marked 另扣留货费用，最优订单须覆盖实际启用费。

正式问题　持有 351 单位，第二条卖出路径最多接收 350。余货有独立净估值，留货另付一次固定费用。一次决策中哪些卖出数量和分配最优，何时强制全部卖出不会损失价值？

## 机制与对照

- 对象　seller / pool / venue-B
- 规则　Uniswap V2 6961711，入口 Router
- 控制权　for every integer scale d > 0, signed residual quote numerator v, and one-time carry charge numerator h >= 0 / sell q in 0..351, allocate integer x to A and q-x to B, with 0 <= x <= q and q-x <= 350 / all feasible decisions have a simultaneous sharp upper bound, attained by at least one joint allocation / all maximizers including every tie, and strict advantage over forced liquidation iff h < carry(d,v) - 336*d
- 信息与观测　grossA / grossB / fees / net / feasible
- 资源与单位　whole input units, quote atoms, d subunits per atom for the external ledger
- 时限　oneWindow
- 对照　ForcedLiquidation，exact baseline mandatory witness order, original forced sale comparison at 350 and 351, B at and over capacity / all legal endpoint splits for q=350,351, plus x=199,200,201 around the unique mandatory optimum / no sale, inactive leg fees, zero outside option, exact fee and one net atom / A-only q=199,200,201,234,235,236 and q=263,264,292,293 around the discrete bounds / whole and partial choices valued in a common signed ledger, no repeated pool calls within one allocation / three switch prices, tie at the full liquidation threshold, three-way optimum at d=115, v=111, h=571 / v nonpositive including zero disposal value, and the 235-unit optimum at v/d=0.968
- 终点　Seller / Quote / InventoryAdjustedValue / subunits

## 独立核对

目标 `Routing.deferLaw`，方向 `PROVE`。

见证　余值、留货费均为零，卖 350 全走 B 得 340；卖 351 最优为 A 走 200、B 走 151，得 336。留货费 4 时打平。

敏感性　去掉 A 的 45 启用费，351 单位同分配净得 381，已超过所有部分卖出的最高 380，原来的留货优势消失。

盲回译　Routing.deferLaw 对所有整数 d>0、h≥0 及任意整数 v，断言合法订单的 marked 最大值为 top 且可达，最优解恰为 choice。存在 q<351 的订单严格胜过 336d 当且仅当 h<carry(d,v)−336d。未覆盖其他费率。

差异核对　v 是独立账面估值，可为负。最优性只在给定费表和余货口径下成立。

范围　固定 V2 储量、B 容量 350 和一次成交。余值外给，单笔报价保留截零，最终总价值有符号，未承诺变现。

保留理由　路线容量、固定收费和库存余值共同产生多个最优卖量及切换点。
