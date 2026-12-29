# 命题价值核验

首轮 37 项中，12 项值得独立研究，12 项并入其他问题，11 项需要改题，2 项停止单独投入。核对时已有 10 项证明、14 项反例，另有 1 项只完成准入、12 项尚待提交。这是研究取舍，原有证明和反例不受影响。查看[实时核销状态](https://mech-research-workbench.38bexosol7mxms5a.workers.dev/)。

## 优先改正会影响选择的三处问题

**按份额和按金额赎回不是同一个策略集。** CT-SIZE 在只允许先定份数时得到 5055 个原子的观察优势。原生 [redeemUnderlying 入口](https://github.com/compound-finance/compound-protocol/blob/a3214f67b73310d547e00fc578e8355911c9d376/contracts/CToken.sol#L480-L546)允许固定请求金额。示例全区间现金至少为 190000，每份至少值一个原子。只要求取到 190000 时，无须先看借款量。剩余份额价值仍值得研究。这是对扩大操作集的推导，原证明仅覆盖原来的量词。

**放开领取次数会改变所谓的最后一秒断崖。** [GMX Vester](https://github.com/gmx-io/gmx-contracts/blob/fe55c4ba8911ae2378b50bfb9bece5ee50cf2af8/contracts/staking/Vester.sol#L301-L355)允许补存。VEST-CASH 在一次中途操作和固定末次领取时点下成立。新题改问允许中途领取、退出、重存后，为在截止日前实收 49 份，最少要持续占用多少配对资产。

**先把分项现金流和整笔仓位分开。** [PF 模型](https://github.com/lianyu19664/mechanism-research-workbench/blob/main/control/models/PF.lean#L5-L13)的中段费率是 3s，末段恰好抵销。即使资金费分项在某条路径取到上界，也不能推出持仓在中途一直满足保证金要求。新的逐仓题要把每个扣收时点和两次结算之间的最坏状态一起算入。

## 怎样读这份表

保留项须改变一个可选动作或可承诺数额。相同发现只计一次。删掉关键规则仍成立的换算式不再单列。若增加原本允许的操作、补上现金条件或移除事后信息便足以改变答案，就先改题。表中“反例”针对冻结的形式命题，尤其 ST 的中文问句和形式命题方向相反。

## 保留研究价值（12 项）

| 题号及题面 | 审阅时的形式结果 | 真正要回答的问题 | 取舍依据 |
|---|---|---|---|
| [ST-GUAR](https://github.com/lianyu19664/mechanism-research-workbench/blob/main/control/spec/ST-GUAR.json) | [证明](https://github.com/lianyu19664/mechanism-research-workbench/actions/runs/52598882429) | 持有人在合成双仓池可承诺多少奖励？ | 两种退出顺序下能取到 21 和 28，决定保底承诺。不能把最好顺序视为持有人单方可选。 |
| [LQ-EDGE](https://github.com/lianyu19664/mechanism-research-workbench/blob/main/control/spec/LQ-EDGE.json) | [证明](https://github.com/lianyu19664/mechanism-research-workbench/actions/runs/52605855877) | 残债限制何时改变下一笔最低补款？ | 恢复健康且满足剩余债务约束时，3110 与 3112 的罚金相差 79.84。仅限指定偶数网格，超额请求还需按合约截断核对。 |
| [YRD-GRID](https://github.com/lianyu19664/mechanism-research-workbench/blob/main/control/spec/YRD-GRID.json) | [反例](https://github.com/lianyu19664/mechanism-research-workbench/actions/runs/52610026915) | 哪种取款量和次序满足容损限制？ | 在给定策略账面和容损下，可取量集合断开。使用者能选顺序，需分清可选最佳和固定顺序。 |
| [VEST-CAP](https://github.com/lianyu19664/mechanism-research-workbench/blob/main/control/spec/VEST-CAP.json) | [证明](https://github.com/lianyu19664/mechanism-research-workbench/actions/runs/52610063239) | 期中释放部分配对凭证需牺牲多少年末到账？ | 一次退出和重存的限定问题有可取到的分段边界。100 份垫资与凭证占用均须保留，不能解释为无成本收益。 |
| [OCX-WINDOW](https://github.com/lianyu19664/mechanism-research-workbench/blob/main/control/spec/OCX-WINDOW.json) | [证明](https://github.com/lianyu19664/mechanism-research-workbench/actions/runs/52612381817) | 哪些成本允许存在完整的达标结算窗口？ | 能据窗口宽度排除过高成本。仅说明存在窗口。须按正权利金和垫资返还约束核算，原固定门槛标志不代表增补费用后的净收益。 |
| [RP-BURN](https://github.com/lianyu19664/mechanism-research-workbench/blob/main/control/spec/RP-BURN.json) | [反例](https://github.com/lianyu19664/mechanism-research-workbench/actions/runs/52612483402) | 同一笔 72 rETH 指令为何从可兑变为拒绝？ | 资产回流与排队优先权改变即时现金。被拒时仍持有原资产，不能记为本金归零。 |
| [ROLL-END](https://github.com/lianyu19664/mechanism-research-workbench/blob/main/control/spec/ROLL-END.json) | [反例](https://github.com/lianyu19664/mechanism-research-workbench/actions/runs/52612569213) | 奖励追加会不会反而降低原截止日的可领额？ | 在固定截止日，延长发放可让 49 降至 40。延后退出可改变排序，适合比较资金占用。 |
| [LRC-ORDER](https://github.com/lianyu19664/mechanism-research-workbench/blob/main/control/spec/LRC-ORDER.json) | [反例](https://github.com/lianyu19664/mechanism-research-workbench/actions/runs/52613949535) | 同一组清算目标，次序会怎样改变调用人毛补偿？ | 次序改变可清算集合与补偿。封闭供给 18000 已排除 40000 的目标，应研究调用人真实可交割收入。 |
| [CJX-CLOCK](https://github.com/lianyu19664/mechanism-research-workbench/blob/main/control/spec/CJX-CLOCK.json) | 候选 | 中途多计一次息会改变足额还款期限吗？ | 同一钱包和借款下出现预算翻转。期限只在百区块网格成立，未推出新增清算权。 |
| [VE-CLAIM](https://github.com/lianyu19664/mechanism-research-workbench/blob/main/control/spec/VE-CLAIM.json) | 候选 | 领取与第三方尝试刷新先后能否改变累计额？ | 关键在尝试是否获准。两次都成功时差异可能消失。锁仓资产的成本也须计入。 |
| [DVS-PAY](https://github.com/lianyu19664/mechanism-research-workbench/blob/main/control/spec/DVS-PAY.json) | 候选 | 缺报事件相关性如何限制两池组合付款？ | 同步缺报和单池缺报的组合上界不同。报告状态不可由买方指定，抵押支付与买入成交须分列。 |
| [RT-DEFER](https://github.com/lianyu19664/mechanism-research-workbench/blob/main/control/spec/RT-DEFER.json) | 候选 | 何时宁可留库存也不要强制卖完？ | 给定余货价值和保管成本后，可用分段边界选择清仓或留货。余货估值不是现金，需单列外部条件。 |

## 并为引理或回归例（12 项）

| 题号及题面 | 审阅时的形式结果 | 真正要回答的问题 | 取舍依据 |
|---|---|---|---|
| [ST](https://github.com/lianyu19664/mechanism-research-workbench/blob/main/control/spec/ST.json) | [反例](https://github.com/lianyu19664/mechanism-research-workbench/actions/runs/52594847264) | 相同投入能否因结算次序改变入账？ | 可以。被反驳的是“次序无关”。具体路径并入 ST-GUAR，避免把同一发现计两次。 |
| [LQ](https://github.com/lianyu19664/mechanism-research-workbench/blob/main/control/spec/LQ.json) | [反例](https://github.com/lianyu19664/mechanism-research-workbench/actions/runs/52598739576) | 较高本金的罚金何时更低？ | 两点反例被 LQ-EDGE 的网格边界覆盖。将它作为回归例，勿重复计数。 |
| [RT](https://github.com/lianyu19664/mechanism-research-workbench/blob/main/control/spec/RT.json) | [反例](https://github.com/lianyu19664/mechanism-research-workbench/actions/runs/52598891202) | 多卖一份一定多收钱吗？ | 第二条路的启用费造成台阶。用作费用边界的最小反例，不把特定容量当作普遍结论。 |
| [RT-FEES](https://github.com/lianyu19664/mechanism-research-workbench/blob/main/control/spec/RT-FEES.json) | [证明](https://github.com/lianyu19664/mechanism-research-workbench/actions/runs/52605839965) | 启用费何时改变路由选择？ | 正净额区域有用。340 的最大降幅依赖净额截零，允许实付负净额时不再成立。 |
| [BA-FAIR](https://github.com/lianyu19664/mechanism-research-workbench/blob/main/control/spec/BA-FAIR.json) | [反例](https://github.com/lianyu19664/mechanism-research-workbench/actions/runs/52605800105) | 报价总剩余提高能保证甲多收吗？ | 合法报价给出反例。把总量和个体的缺口作为后续选单约束，单独计值不能说明谁能改选。 |
| [WQ-CLIP](https://github.com/lianyu19664/mechanism-research-workbench/blob/main/control/spec/WQ-CLIP.json) | [反例](https://github.com/lianyu19664/mechanism-research-workbench/actions/runs/52605790434) | 同额申请是否给出相同可领额？ | 逐笔取小再相加有信息，仍缺同一持有人从登记到领款的轨迹。适合做提现研究的局部约束。 |
| [LP-JOINT](https://github.com/lianyu19664/mechanism-research-workbench/blob/main/control/spec/LP-JOINT.json) | [反例](https://github.com/lianyu19664/mechanism-research-workbench/actions/runs/52605757976) | 两种手续费上界能同时实现吗？ | 同路径联合上界比逐项相加紧，但给定路径族没有覆盖真实可执行流动性与卖出过程。 |
| [CT-LIQ](https://github.com/lianyu19664/mechanism-research-workbench/blob/main/control/spec/CT-LIQ.json) | [反例](https://github.com/lianyu19664/mechanism-research-workbench/actions/runs/52609974350) | 账面升值能否掩盖当期取款下降？ | 示例中现金与可取额恰好都少 3 个原子。现金上限与全赎边界有用，微幅下降本身不另立主线。 |
| [YRD-CAP](https://github.com/lianyu19664/mechanism-research-workbench/blob/main/control/spec/YRD-CAP.json) | 仅准入，比较器超时 | 额度上限如何影响可保证回款？ | 主要反解原有容损曲线。若持有人能自行选择提款路径，就不能把另一顺序当成外部强加的风险。 |
| [OCX-BANDS](https://github.com/lianyu19664/mechanism-research-workbench/blob/main/control/spec/OCX-BANDS.json) | [反例](https://github.com/lianyu19664/mechanism-research-workbench/actions/runs/52609865336) | 两个方向的收益能否合成同一到期回款？ | 两腿共用一个结算价，分翼结果可作窗口题的引理。权利金、库存来源和退出费用仍是外部条件。 |
| [ECP-PEN](https://github.com/lianyu19664/mechanism-research-workbench/blob/main/control/spec/ECP-PEN.json) | [反例](https://github.com/lianyu19664/mechanism-research-workbench/actions/runs/52612425734) | 账面扣款是否能由合计值决定？ | 余额截断解释差异。该时期还不能提款，初始激活期与正式规范的对应也不完整。只保留算术边界。 |
| [SR-SAFE](https://github.com/lianyu19664/mechanism-research-workbench/blob/main/control/spec/SR-SAFE.json) | 候选 | 重启分配的追加量何时够补回延期？ | 与 ROLL-END 共用重置时钟。保留协议差异作交叉核验，不再申请一个独立求解名额。 |

## 先改题（11 项）

| 题号及题面 | 审阅时的形式结果 | 真正要回答的问题 | 取舍依据 |
|---|---|---|---|
| [ST-CASH](https://github.com/lianyu19664/mechanism-research-workbench/blob/main/control/spec/ST-CASH.json) | [证明](https://github.com/lianyu19664/mechanism-research-workbench/actions/runs/52605688192) | 第三方能提前解押时，谁能选到最晚时点？ | 可取到 27 需要换一条结算路径。原最晚路径遇一秒到账滞后已不能出售，夹具没有真实买方。 |
| [PF-BOUND](https://github.com/lianyu19664/mechanism-research-workbench/blob/main/control/spec/PF-BOUND.json) | [证明](https://github.com/lianyu19664/mechanism-research-workbench/actions/runs/52605820787) | 两日合计上限能否由可存续的仓位获得？ | 75 是限定矩形上的费用分项极值。账户在首日可能已无力维持仓位。需要逐时校验权益和抵押，再谈可得回款。 |
| [CT-SIZE](https://github.com/lianyu19664/mechanism-research-workbench/blob/main/control/spec/CT-SIZE.json) | [证明](https://github.com/lianyu19664/mechanism-research-workbench/actions/runs/52612386413) | 观察借款后再选份数是否值 5055 个原子？ | 只限按份额指令。允许原生按金额赎回后，固定请求 190000 已覆盖整个示例区间。应比较完整操作集及剩余资产。 |
| [VEST-CASH](https://github.com/lianyu19664/mechanism-research-workbench/blob/main/control/spec/VEST-CASH.json) | [证明](https://github.com/lianyu19664/mechanism-research-workbench/actions/runs/52612520676) | 一秒到账延迟是否真的改变可出售数量？ | 夹具限制中途操作次数和末次领款时点。增加一次到期前领取即可改变上限，且领取不代表成交。 |
| [ECP-RESERVE](https://github.com/lianyu19664/mechanism-research-workbench/blob/main/control/spec/ECP-RESERVE.json) | 候选 | 最小准备金和可调拨金额能否覆盖可提现损失？ | 调拨规则为新设想，且上游账面扣款时尚不能提款。需补足真实付款人、调拨权和资金到期日。 |
| [RP-SIZE](https://github.com/lianyu19664/mechanism-research-workbench/blob/main/control/spec/RP-SIZE.json) | 候选 | 看到空队列后能锁定多少赎回现金？ | 相同空队列可能对应不同可兑上限。场外买方交付未锚定，先检验可观察余额下的最佳操作。 |
| [ROLL-HOLD](https://github.com/lianyu19664/mechanism-research-workbench/blob/main/control/spec/ROLL-HOLD.json) | 候选 | 观察追加金额后选择时机能否节约持有成本？ | 限定两个日期制造了优势，固定第 8 天退出已覆盖示例路径。应让所有合法时点参与比较。 |
| [LRC-FLOOR](https://github.com/lianyu19664/mechanism-research-workbench/blob/main/control/spec/LRC-FLOOR.json) | 候选 | 需要什么交易对手才能兑现清算补偿？ | 封闭供给已排除目标，倒推买价没有解决可成交量。改用实资买方和可达的保本约束。 |
| [BA-GUARD](https://github.com/lianyu19664/mechanism-research-workbench/blob/main/control/spec/BA-GUARD.json) | 候选 | 选单人在只见总量时要预留多少补偿？ | 7 的预算使用完整报价后改选。仅观察总额的示例要 11。先固定真实信息集再优化。 |
| [WQ-FLOOR](https://github.com/lianyu19664/mechanism-research-workbench/blob/main/control/spec/WQ-FLOOR.json) | 候选 | 截止前实际能拿到多少现金？ | 把到账笔数当作外部输入后才能反推补款。需要可兑现的登记、顺序和支付时间规则。 |
| [LP-FRONT](https://github.com/lianyu19664/mechanism-research-workbench/blob/main/control/spec/LP-FRONT.json) | 候选 | 报价上限能否转成 LP 持有人净回款？ | 聚合手续费和理想报价不保证个人收到同额。应同时纳入持仓份额、可成交深度和退出冲击。 |

## 停止独立投入（2 项）

| 题号及题面 | 审阅时的形式结果 | 真正要回答的问题 | 取舍依据 |
|---|---|---|---|
| [ST-MULT](https://github.com/lianyu19664/mechanism-research-workbench/blob/main/control/spec/ST-MULT.json) | [证明](https://github.com/lianyu19664/mechanism-research-workbench/actions/runs/52601074481) | 十倍回款是否有独立的机制支持？ | 已假设成交收入足够，再用 28 的数量上界反推单价。替换为任何配额都成立，保留计算即可。 |
| [PF](https://github.com/lianyu19664/mechanism-research-workbench/blob/main/control/spec/PF.json) | [反例](https://github.com/lianyu19664/mechanism-research-workbench/actions/runs/52598747164) | 相同终点费率足以决定资金流吗？ | 构造令终点费率恒为零，资金流是 30s(p+2000)。适合说明积分有路径依赖，缺少能改变持仓选择的新内容。 |
