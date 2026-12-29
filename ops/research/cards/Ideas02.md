# Bybit 逐仓资金费的两条设想

**让买家把交货时段卖给商家**

设想商家持有 [1 BTC 现货和等量 USDT 永续空仓](https://www.bybit.com/en/help-center/article/Arbitrage-Trading)。买家愿按交货时现价付款，原定早交。商家给一笔固定折扣，换取在早交前决定是否延至下一次资金费结算后交货的权利。交货时买回空仓。两个时段都远离[结算前后五秒的不确定区间](https://www.bybit.com/en/help-center/article/Funding-fee-calculation)。

猜想这种折扣对补库存时间宽松的买家有吸引力。每枚币晚交多赚多少，取决于空仓净收的资金费，加上“现货售价减永续平仓价”的变化，再扣晚收款成本和手续费差。若按事先可见的费率预测选时，长期比固定早交和固定晚交都多赚，超出的部分才有望支付这笔折扣。选早交也照付。

**用仓位里的钱赶付款期限**

另一种设想是逐仓账户临时缺 USDT。能否在允许范围内先调低[追加保证金](https://www.bybit.com/en/help-center/article/How-to-Get-Started-With-Futures-Trading-Perpetual-and-Expiry-Contracts)，把释放的余额转去付账，保留整笔对冲等下一期结算？直接减保证金会缩小强平缓冲。若触及商家自定的缓冲下限，可改为等量卖出现货、平掉部分空仓，按比例释放追加保证金。只算截止前[实际可转出](https://www.bybit.com/en/help-center/article/Glossary-Unified-Trading-Account)且能按时到账的钱。两条路都能付款时，等现金回补、仓位恢复后，比较两者资金费净收支、基差损益和往返费用。
