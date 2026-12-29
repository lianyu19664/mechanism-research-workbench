# Kraken 融资时钟的两条设想

# 06｜Kraken 的两种结算选择

**让三笔旧仓共用一笔周转金。** 限符合条件、实际借入美元的账户。假设已持有等量衔接的 BTC/USD 多仓、ETH/BTC 多仓和 ETH/USD 空仓，每对只有一笔，另备担保与费用。Kraken 允许[跨交易簿对冲](https://support.kraken.com/articles/203053116-how-leverage-works-in-spot-transactions-on-margin)（Hedging），[交易对表](https://support.kraken.com/articles/227876608-margin-trading-pairs-and-their-maximum-leverage)列出这三对。[部分结算规则](https://support.kraken.com/articles/218741078-settling-a-spot-position-on-margin)允许归还借入币并取得原成交资产。

设想将每仓分十批。先还一批美元，取回 BTC 归还第二仓，再用释放的 ETH 归还第三仓，所得美元接下一轮。先看每步余额能否立即再用，再看美元回款不足、数量精度和跨期费会把峰值垫资抬高多少。与整仓顺次结算及三笔反向成交比较，统一要求债务清零、币量相同。若资产仍受限，周转链就在该步断开。

**把展期风险写进交货合同。** 商户有一笔 1 BTC 应收款及等量 BTC/USD 空仓。设想向付款方买一项提前交货权，临近四小时收费点，若仅到账 0.6 BTC，可付费提前取得余下 0.4，足额归还。对照先结清 0.6、余仓等自然到账。按[开仓和展期费说明](https://support.kraken.com/articles/206161568-what-are-the-fees-opening-and-rollover-for-trading-using-margin-)核对锁定费率，另备费用。两路最终均无币债，比较实际少扣的展期费、提前费和美元提早可用的价值。关键观察是补交款能否在扣费前入账并完成结算。
