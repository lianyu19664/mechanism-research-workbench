# 币安联动订单的两条设想

### 把采购额度留到付款通知后再定

设商户只有一个订单列表名额，按单价 1 用 10 份现金挂 OPOCO 被动买单。已买 7 份，身后同价排了 4 份。这时才知道今天要不要另付 2 份现金。要付就把原单总量减至 8，否则保留 10。若随后分别只有 1 或 3 份卖盘，能否兼顾付款和尽量多买入，并让符合步长的净到货自动挂出退出单？

猜想这项选择权来自排队位置和按实收量挂卖的结合。先看减量获准后现金能否赶上付款，再看下次人工操作前退出单能否生效。与撤单重排、预拆 8 加 2 比较，把普通单需另挂卖单的时间也算进去。币对须支持改量和 OPOCO，部分成交后能否及时改主单、解冻资金仍待核实。

### 用零头保住整笔卖单

设按单价 100 买入 10 份非 BNB 资产，手续费为 0.01 份，卖量步长 0.1。OPO 可从充足的可用余额扣费，再按步长调整卖量。若卖价为 101，最低金额为 1000，卖 9.9 份差 0.1 才达标，卖 10 份则足额，留出 0.01 份现货或能让整笔卖单入场。可比较借入这点零头、用 BNB 付费与加大买量。观察卖单是否获准、实际回款和买回还货的成本，未成交时也计借费。

依据为币安现货的[保留排队位置改量与列表规则](https://github.com/binance/binance-spot-api-docs/blob/master/faqs/order_amend_keep_priority.md)、[OPO 的资金锁定、扣费与币对条件](https://github.com/binance/binance-spot-api-docs/blob/master/faqs/opo.md)、[BNB 付费条件](https://github.com/binance/binance-spot-api-docs/blob/master/faqs/commission_faq.md#how-is-the-commission-calculated)和[数量步长与最低金额](https://github.com/binance/binance-spot-api-docs/blob/master/filters.md#min_notional)。数值均为假设。
