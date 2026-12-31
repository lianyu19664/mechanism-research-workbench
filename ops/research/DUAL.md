# 有限状态支付下界，用少数状态约束全部组合

## 只需一条不等式

给选中的状态或收款要求 s 配非负权重 wₛ。把一个合法的最小组合 i 视作一列，支付为 aᵢₛ，计价为 cᵢ。若逐列有 ∑ₛ wₛaᵢₛ ≤ cᵢ，任意有限列的组合只要覆盖目标 h，就满足

**∑ₛ wₛhₛ ≤ ∑ᵢ ∑ₛ wₛaᵢₛ ≤ ∑ᵢ cᵢ。**

第一步用权重非负，第二步逐列相加。列可携带整笔数量，允许支付为负。不能自由做空的腿按买卖方向分列，担保与其对应的空头绑成一列。若某腿可任意取反，逐列不等式须双向成立。跨状态必须使用同一组列。计价也可以是某个指定状态的备付额，只要对列可加。

- [MathFinLib 的 emm_le_superReplication，固定提交](https://github.com/formal-applied-math/mathfinlib/blob/d54042bd981ae34f05c155136672db21c54758fc/MathFinLib/Pricing/SuperhedgingDuality.lean#L64-L112) 采用非负、归一且定价全部超额收益为零的权重。这里取其加权求和的证明方向。受担保和单向交易限制，允许定价不等式与非归一权重，不主张存在鞅概率或强对偶。
- [Mathlib v4.37.0 的 Matrix.dotProduct_mulVec](https://github.com/leanprover-community/mathlib4/blob/v4.37.0/Mathlib/Data/Matrix/Mul.lean#L739-L743) 给出交换状态求和与持仓求和的恒等式。[PayDual.lean](PayDual.lean) 用整数分配律与列表归纳实现同一步，`weakDual` 是入口。权重为自然数，有理系数可同乘正公分母。
