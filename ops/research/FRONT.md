# 选题与拆分工作簿

这一轮把 12 条线中的 9 条给中心化交易所，3 条给链上机制。先收集有真实付费人或资金用途的创意，再选少数可以检验的问题。下面的数字均为拟验证条件或合成例子，实时结果以[研究台](https://mech-research-workbench.38bexosol7mxms5a.workers.dev/)的证据为准。

## 首选的四个问题

**币安，重报权值多少钱。** 同一笔买入，旧余额是否可用会影响卖出数量。申报量增大能跨过最低名义金额，也可能超出整笔成交所需的买盘。让一方先报高价限量卖单，只有确认零成交且及时解冻后才允许改报，另一方可用任意单笔或可行的同时拆单。共同目标是留住一枚库存，比较最差情形能收回多少现金。覆盖库存和解冻条件，比单看某次成交更有用。[联动订单规则](https://github.com/binance/binance-spot-api-docs/blob/0bdd70b9b4dc52631819a1cb57be5949602e0770/faqs/opo.md) · [过滤器](https://github.com/binance/binance-spot-api-docs/blob/0bdd70b9b4dc52631819a1cb57be5949602e0770/filters.md#L129-L171)

**OKX，资金费最终相抵时要预留多少。** 固定逐仓两侧的初始分配，比较只覆盖四次扣收与必须覆盖结算之间全部标记价的最低垫资。分开求每侧最坏资金缺口，再检查同一预分配能否守住所有路径。费率网格与标记价范围是外加的压力条件。[资金费规则](https://www.okx.com/help/perps-funding-fee-mechanism) · [逐仓公式](https://www.okx.com/en-us/help/vii-introduction-to-the-isolated-mode-of-single-multi-currency-portfolio-margin)

**Deribit，相同毛支付可否降低到期交割费。** 对冲四份与均价相关的应收款，先核对每种组合在每个正结算价的毛支付，再比较周到期和季到期的费用。加入第二个行权价，可能改变用期货还是用期权组合复制。必须另算建仓净支出、保证金和持有成本，尤其要查节约的交割费是否足以覆盖增加的腿数。[反向期权](https://support.deribit.com/hc/en-us/articles/31424939096093-Inverse-Options) · [费率表](https://support.deribit.com/hc/en-us/articles/25944746248989-Fees)

**GMX，多一次补存可以释放多少配对资产。** 保持截止日前到账目标不变，比较不同正额补存次数下的持续锁定上限。允许提款和重新存入，给出可达到的具体时刻，同时求任意时序的上界。可节约的资本占用要和多付的调用费相比。[归属合约](https://github.com/gmx-io/gmx-contracts/blob/fe55c4ba8911ae2378b50bfb9bece5ee50cf2af8/contracts/staking/Vester.sol#L301-L355)

## 拆题时复用的数学结果

联动订单先按可观察的回报分组，同组只能选同一后续动作。可参考 mathlib 的[完全分配律](https://github.com/leanprover-community/mathlib4/blob/b19a33db3379b26e9dd8e640ee93c4f0548fca0a/Mathlib/Order/CompleteBooleanAlgebra.lean#L311-L313)。若不同分支共享资金，须把共享约束先放回策略集。

把反向期权支付乘正交割价格后，现金和期货变成仿射项。MathFinLib 的[静态对冲斜率跳变](https://github.com/formal-applied-math/mathfinlib/blob/d54042bd981ae34f05c155136672db21c54758fc/MathFinLib/Models/ModelFree/CarrMadan.lean#L315-L323)给出各行权价的净权重，仿射余项与收费仍须另算。这些是拆分依据。当前 Lean 4.37 核验项目使用 Init，未将其他工具链编译的定理当作证明。

## 24 道拆题卡与 24 条自由构想

每条线有两道题和一页自由构想。点击题号可读原始量词、替代策略、分题关系和出处。“待比较”只表示值得保留，未进入求解队列。“暂放”表示现有公开资料不足以支持预定结论。

### 1　币安联动订单

- [S01A](https://github.com/lianyu19664/mechanism-research-workbench/blob/main/ops/research/cards/S01A.md) 九个订单名额内，买满1200手且每个前缀最多裸露300手，最低起始卖量是多少？（待比较）
- [S01B](https://github.com/lianyu19664/mechanism-research-workbench/blob/main/ops/research/cards/S01B.md) 三个交易对共享手续费余额，自动按实收量挂卖单能否省下200原子备付？（待比较）
- [两条延伸构想](https://github.com/lianyu19664/mechanism-research-workbench/blob/main/ops/research/cards/Ideas01.md)

### 2　Bybit 逐仓资金费

- [S02A](https://github.com/lianyu19664/mechanism-research-workbench/blob/main/ops/research/cards/S02A.md) 只用可用余额付资金费，提前平多少最省？（待比较）
- [S02B](https://github.com/lianyu19664/mechanism-research-workbench/blob/main/ops/research/cards/S02B.md) 总资金不变，多加一笔逐仓保证金会不会反而失去抗跌能力？（暂放）
- [两条延伸构想](https://github.com/lianyu19664/mechanism-research-workbench/blob/main/ops/research/cards/Ideas02.md)

### 3　Deribit 到期交割

- [S03A](https://github.com/lianyu19664/mechanism-research-workbench/blob/main/ops/research/cards/S03A.md) 到期前还要不要调空头期货？逐腿收交割费会不会选错保底仓位（待比较）
- [S03B](https://github.com/lianyu19664/mechanism-research-workbench/blob/main/ops/research/cards/S03B.md) 同一交割均价下，分买 BTC 与 USDC 结算的看跌能否多保住现金（待比较）
- [两条延伸构想](https://github.com/lianyu19664/mechanism-research-workbench/blob/main/ops/research/cards/Ideas03.md)

### 4　OKX 多币保证金

- [S04A](https://github.com/lianyu19664/mechanism-research-workbench/blob/main/ops/research/cards/S04A.md) 保留超额现货卖单再挂永续，下一笔该补卖出币还是 USDT？（待比较）
- [S04B](https://github.com/lianyu19664/mechanism-research-workbench/blob/main/ops/research/cards/S04B.md) 抵押币亮红标后，最少要留多少即时调资能力才能接新单？（待比较）
- [两条延伸构想](https://github.com/lianyu19664/mechanism-research-workbench/blob/main/ops/research/cards/Ideas04.md)

### 5　Coinbase 现货库存

- [S05A](https://github.com/lianyu19664/mechanism-research-workbench/blob/main/ops/research/cards/S05A.md) 旧卖单锁着交割币，允许撤旧续买能省多少备付金？（待比较）
- [S05B](https://github.com/lianyu19664/mechanism-research-workbench/blob/main/ops/research/cards/S05B.md) 采购均价有上界，按金额限价买入最少要容忍多少超买？（暂放）
- [两条延伸构想](https://github.com/lianyu19664/mechanism-research-workbench/blob/main/ops/research/cards/Ideas05.md)

### 6　Kraken 融资时钟

- [S06A](https://github.com/lianyu19664/mechanism-research-workbench/blob/main/ops/research/cards/S06A.md) 两批多仓错开四小时收费，同样卖出深度要多留多少美元（待比较）
- [S06B](https://github.com/lianyu19664/mechanism-research-workbench/blob/main/ops/research/cards/S06B.md) 两笔空仓合计不亏，先还多少自有 BTC 才能免掉中途换汇（暂放）
- [两条延伸构想](https://github.com/lianyu19664/mechanism-research-workbench/blob/main/ops/research/cards/Ideas06.md)

### 7　币安触发与成交

- [S07A](https://github.com/lianyu19664/mechanism-research-workbench/blob/main/ops/research/cards/S07A.md) 提前一轮满足止损条件且不误触，价差保护能省多少逐仓押金？（待比较）
- [S07B](https://github.com/lianyu19664/mechanism-research-workbench/blob/main/ops/research/cards/S07B.md) 止损市价单只成交一部分，等价差收窄能多承受多少买盘撤走？（待比较）
- [两条延伸构想](https://github.com/lianyu19664/mechanism-research-workbench/blob/main/ops/research/cards/Ideas07.md)

### 8　Deribit 价差退出

- [S08A](https://github.com/lianyu19664/mechanism-research-workbench/blob/main/ops/research/cards/S08A.md) 同一笔看涨价差，预算允许的分仓比例会断开吗（暂放）
- [S08B](https://github.com/lianyu19664/mechanism-research-workbench/blob/main/ops/research/cards/S08B.md) 退出价差时少一档保护能否减少补款（待比较）
- [两条延伸构想](https://github.com/lianyu19664/mechanism-research-workbench/blob/main/ops/research/cards/Ideas08.md)

### 9　OKX 资金费调频

- [S09A](https://github.com/lianyu19664/mechanism-research-workbench/blob/main/ops/research/cards/S09A.md) 同一预估费率下，少看溢价历史会少承诺多少连续套保量？（待比较）
- [S09B](https://github.com/lianyu19664/mechanism-research-workbench/blob/main/ops/research/cards/S09B.md) 首笔资金费只差一点，自动提频会迫使套保中断超过38个等效秒吗？（待比较）
- [两条延伸构想](https://github.com/lianyu19664/mechanism-research-workbench/blob/main/ops/research/cards/Ideas09.md)

### 10　Yearn 提款次序

- [S10A](https://github.com/lianyu19664/mechanism-research-workbench/blob/main/ops/research/cards/S10A.md) 先报损能否减少后付款人的备款，谁能选队列会改变答案吗（待比较）
- [S10B](https://github.com/lianyu19664/mechanism-research-workbench/blob/main/ops/research/cards/S10B.md) 利润尚未解锁时，分批提取能否抵住策略突然关窗（待比较）
- [两条延伸构想](https://github.com/lianyu19664/mechanism-research-workbench/blob/main/ops/research/cards/Ideas10.md)

### 11　Uniswap V3 做市

- [S11A](https://github.com/lianyu19664/mechanism-research-workbench/blob/main/ops/research/cards/S11A.md) 订单规模已知、顺序未知时，混配宽窄仓能否多保住一万个币1原子（待比较）
- [S11B](https://github.com/lianyu19664/mechanism-research-workbench/blob/main/ops/research/cards/S11B.md) 清仓时保留部分流动性再卖，能否靠自身份额多兑现一笔调用费（待比较）
- [两条延伸构想](https://github.com/lianyu19664/mechanism-research-workbench/blob/main/ops/research/cards/Ideas11.md)

### 12　Convex 激励时间

- [S12A](https://github.com/lianyu19664/mechanism-research-workbench/blob/main/ops/research/cards/S12A.md) 允许任意秒退出后，拆成两个收款地址还值得吗？（待比较）
- [S12B](https://github.com/lianyu19664/mechanism-research-workbench/blob/main/ops/research/cards/S12B.md) 迟到的奖励与第三方清退并存时，是否必须跨周建仓？（待比较）
- [两条延伸构想](https://github.com/lianyu19664/mechanism-research-workbench/blob/main/ops/research/cards/Ideas12.md)
