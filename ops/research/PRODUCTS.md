# 谁愿意付钱，把决定留到最后一刻？

交割日临近时，企业可能已经备足了币，却不知道该送到哪家账户。手握赎回单的人可能只缺今天的一小笔钱。售电商则希望等到尖峰电价出现再决定是否停掉一部分负荷。这三种需求都可以试着单独定价。

下文的合同、数字与经济效果均为待检验的设想。链接说明已有的业务背景，拟议中的转让权和履约承诺还需另行约定。

## 交货人付预留费，换取晚填借币人的权利

[Bitget 的积分交付案例](https://www.bitget.com/en-CA/support/articles/12560603814858)里，卖出的 5000 积分最终对应 27500 枚新币。若两家企业受同一份映射公告影响，能否先订一批备用币，公告后再填收货人？

设甲欠的币数随公告在 12500 至 27500 之间变化，手里有 18000 枚。乙恰好能收到公告所列的币数，却固定要交 20000 枚。两家合计始终差 2000 枚，但截止前最多只能互借 6000 枚。公告取上端时甲还差 3500 枚，取下端时乙还差 1500 枚。

若外部库存必须事前分户，分别预订要占用 5000 枚。若出借人接受晚填借币人，共用 3500 枚或已足够。这项选择权的价格上限，可以先按少预订 1500 枚所省的费用估算。先问公告后还能按时互借多少枚，再扣掉双户担保、转账和违约成本。

## 短期出资人买先到款，交货人避开最后一档折价

[OKX 的 BETH 赎回](https://www.okx.com/earn/ethereum-staking)涉及[锁定、排队和分批到账](https://www.okx.com/help/eth-staking-faq)。拟由平台将一张旧单最先到账的部分划给出资人，保留原排位，余款仍归原持有人。

甲今天要交 4.976 ETH，手里有 5 BETH 和第三天预计回款 5 ETH 的旧单。卖前四枚 BETH 可得 3.996 ETH，末枚只能卖 0.98。乙手里的 ETH 恰好闲三天。若乙今天出 0.98 买下旧单最先到账的 0.99，甲便可把末枚另行申请赎回，等到第九天收回 1 ETH。

若如期足额到账，甲比全卖多留 0.01 ETH，乙比持币多收 0.01 ETH。每方新增成本只要达到 0.01 ETH，优势就会消失。乙应先问第三天前最少能收到多少，甲则要比较借三天的总成本。若旧单延迟，乙还得为自己的交货另找币。

## 售电商付容量费，买矿场的临时停机权

[ERCOT 的负荷资源安排](https://www.ercot.com/services/programs/load/laar/index.html)提供了容量付费的参照。设矿池承诺全期开机可产 30 BTC，售电商预付一笔钱，换取尖峰时段分次叫停的权利，最多减产 5 枚，每少产一枚另补 K 枚 USDC。

矿场可尝试通过[组合询价](https://support.deribit.com/hc/en-us/articles/25951371614621-Deribit-Block-RFQ)买入 30 份[线性看跌](https://support.deribit.com/hc/en-us/articles/31424932728093-Linear-USDC-Options)，只卖 25 份同到期看涨。若行权价同为 K，实际产出的币能按交割均价卖掉，现货、补偿和期权三项毛回款合计能否守住 30 × K 枚 USDC？若仍卖足 30 份，币价高于 K 时，每少产一枚就要自补一份价差。

售电商愿付的上限取决于省下的尖峰购电费扣除停机补偿后还剩多少。若容量费为 18000 USDC，少卖看涨、保证金占用和执行等新增成本合计 15000，矿场还须检验余下的 3000 USDC 是否足以承担计量偏差。交割价恰为 K 时，只要少补一枚，回款就会少 K。

## 两种权利拼在一起，能否省下一整枚备用币？

把晚填收货人的约定写进先到款合同。明天、后天各有一家企业须交 1 ETH，今晚才知道谁先交。设一张旧赎回单在这两天的交货截止前各到账 1 ETH。款项直接进各自独立的交付账户，截止前不能互转，外部备用币必须在今晚公布顺序前分户预订。

**猜想是单独开放拆款或晚填收款人，最低备用量仍为 1 ETH，同时开放则可降到零。** 整单只给一家，另一家还得自备。提前固定拆分，即使首笔各得一半，两家也得各备半枚应付先交。若今晚才指定两笔的收款人，首笔给先交者，次笔给后交者即可。检验时允许任意比例预拆，再把首笔推迟一天，观察这项权利还能省多少预留费。

## 其他方向，按付款人索引

**企业为改变结算币种付费。** [双币产品](https://www.bybit.com/en/help-center/article/FAQ-Dual-Asset)的两位持有人可预约互换到账余额，只有双方都比自行换币省钱才付撮合费。[分档抵押](https://www.bybit.com/en/help-center/article/Assets-Collateral-Value-Ratio-List-UTA)下的矿场可向托管商购买混币付款权，收费空间取决于双方少做几笔换币。[进出口企业](https://support.kraken.com/articles/115004862007-business-account)可同时买下两张发票的改币权，合并后真正取消一笔[银行提款](https://support.kraken.com/articles/360000423043-cash-withdrawal-options-fees-minimums-and-processing-times-)才节省固定费。

**急需付款的人为周转付费。** 持有[大额定期](https://www.binance.com/en/support/faq/detail/af607a50de614350ae57be3e6f616699)的商户可补偿小单持有人先赎回，再由服务商垫付到账前的缺口。[近月交货人](https://support.deribit.com/hc/en-us/articles/31424954805405-Linear-Futures)可向远月卖家预订一枚现货，看到[跨期价差](https://support.deribit.com/hc/en-us/articles/31424954956061-Combo-Books)再决定借币还是展期。发薪企业可折价让出[同一市场的债权](https://docs.morpho.org/learn/concepts/midnight/)，向愿意续持的人换取[已经提回的还款](https://docs.morpho.org/developers/midnight/tutorials/redeem-lend-at-maturity/)。两家[排队退出质押](https://docs.lido.fi/contracts/withdrawal-queue-erc721/)的机构可按成功交付付费，第一家实收补足垫款后才轮到第二家。

**中介为凑足一笔交易付费。** 做市商可向客户购买提前赎回部分 [SPYx](https://support.kraken.com/articles/market-hours-explained) 的权利，前提是周一合并的批次和周二余下的批次都达到[发行方门槛](https://docs.xstocks.fi/docs/issuance-and-redemption/market-flow)。换汇商可向金库购买[分批交货](https://docs.cow.fi/protocol/order-types)的授权，以减少临时垫币，仍须另作安排以防[竞拍未成交](https://docs.cow.fi/protocol/security)。[Kalshi 的流动性奖励](https://help.kalshi.com/en/articles/13823851-liquidity-incentive-program)由平台支付，值得追问补齐最后一张反向挂单能为另一侧换来多少有效快照。

**付款承诺的双方为分担不同结果付费。** 运力采购商可买两档[简易期权](https://www.okx.com/help/okx-lists-btc-and-eth-simple-options)，看分别满足[担保和交割条件](https://www.okx.com/help/introduction-to-simple-options)后能否少占本金。保底凭证发行人可组合 BTC 和 [USDC 结算期权](https://support.deribit.com/hc/en-us/articles/31424932728093-Linear-USDC-Options)，争取缩小交割均价与随后换币价格分离时的超额备付。[本金权和收益权分开受领](https://github.com/pendle-finance/pendle-core-v2-public/blob/81b32774afea7d9d199965e596bde4dd45c26c24/contracts/core/YieldContracts/PendleYieldToken.sol#L301-L363)时，收益权买方能付多少，取决于贷款减记后本金买方还须保住多少回款。
