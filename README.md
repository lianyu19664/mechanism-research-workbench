# 机制研究台

[在线图谱](https://mech-research-workbench.38bexosol7mxms5a.workers.dev) · [固定题面](control/spec) · [审核契约](control/schemas) · [源定位](control/sources.json) · [研究背景](design/00_使用顺序.md)

GitHub 保存实现、输入、证明及证据工件，Cloudflare Worker 负责按版本、权限和研究阶段调度，D1 负责事务状态。候选只通过本地推送程序进入一次性的 `submit/` 分支。主分支提交与所有受信文件的对象编号、权限和 SHA-256 在 D1 单独固定。GitHub 账户本身的写权限由所有者管理。本地前缀限制只约束提交程序。即使主分支指针被移动，Worker 也拒绝接受新基线下的未授权执行。

仓库公开后，验证运行使用 GitHub 标准 Ubuntu 托管运行器。公开读取不授予调度或写入权限。Worker 只接受本仓库、指定所有者、公开可见性、已固定主分支与指定工作流的首轮手动调度身份。配对还要求发起浏览器持有独立的 HttpOnly 会话。请只输入自己的配对码。

## 研究取舍

[给产品设计者的札记](ops/research/PRODUCTS.md)从付费需求出发，讨论交付对象、赎回顺序和停机权。[有限状态下的资金下界](ops/research/DUAL.md)把期权备付和收益权分配归结为同一个定价问题。两篇提供待验证的问题，认证结果以线上证据为准。

[选题工作簿](ops/research/FRONT.md)保留每条问题的替代方案、子题与取舍。首批 12 条研究线中 9 条面向中心化交易所，3 条面向链上机制。探索中的构想不计入形式成果。

[首轮 37 项核验](ops/research/RELEVANCE.md)将机制价值和形式结果分别记录。[价值清单](control/value.json)以题面摘要匹配具体版本。只有 KEEP 参与新的求解，合并与改题不会撤销历史证据。

采用组合路线时，准入阶段先把各子题当作前提，检验能否恢复冻结目标。最终阶段必须实证这些前提并重新组合，原目标也由提交者独立证明。组合证明和原目标都交给比较器和内核。单条路径失败只撤下这一条路径。

## 执行路径

1. 发布端检查主分支与批准的前驱相同，通过 Git 数据接口签入控制树并向 Worker 登记摘要。独立身份不得在有运行中的租约时替换基线。
2. `ops/submit.py` 只接收 6 个有名字的文件，单独构建临时 Git 索引，用内存中的 SSH agent 推送一条新引用。`ops/pre-push` 拒绝覆盖、删除及其他前缀。
3. `ops/orchestrator.py` 向 `/api/dispatch` 提交题号、阶段、提交、分支和预算。`/api/sync` 回读 Actions 最终状态。第一阶段串行验收。第二阶段默认派发所有已就绪、通过审查且根预算充足的任务。实际并行作业数由 GitHub 分配。每个逻辑任务最多一次重试，第二次失败封存。所有者可在页面获取配对码，再在本仓库的 Owner browser pairing 工作流中从 main 输入该码确认。无需输入 API 密钥。
4. 仅 `verify.yml` 允许核销机器结论。PREPARE 校验 GitHub OIDC 和清单。DIFF 在独立执行环境运行上游合约或明确列出的代码片段及合成夹具。KERNEL 使用 Lean 4.37.0、普通内核和五个外部检查器，再对独立副本运行 lake check。SEAL 发送待确认收据。最终核销要求远程运行已结束且四个作业全部通过。
5. 在 GitHub Actions 的 pack、diff、kernel、receipt 工件中查看编号对应的输入、原始参考执行、证明与签收载荷。正式结果从 D1 已核销记录读取。用户只能改变未来调度权重，不能直接写结论。

## 解释范围

所有向量均为合成场景。ST 使用固定 Staker 合约与模拟 NFT、恒定流动性和奖励代币。LQ 使用 Aave 指定源码的清算比例与最低余额守卫，限整数偿还网格。PF 保留上游资金费函数体，环境为两段各整日的固定条件。RT 以 V2 计价库配合合成的容量与固定成本。每条结论的范围都受 `control/bindings` 约束。完整实施状态以线上工作台为准，`design` 目录中的原始设计及演示收据不作为正式结果。

预算字段记录保守核销的 token 配额和各作业运行秒数。账单未由代理自行声明。代理对外部条件的独立审查封存在候选中，七个角色的程序检查以独立的签名密钥签收。单线程先行验收只使用程序审核。

## 在线核对

[全量登记簿](https://mech-research-workbench.38bexosol7mxms5a.workers.dev/api/state?archive=1) 包括全部有效与已撤回结果。每条记录都保留执行时的基线、候选提交和核销状态。归档完成后，`links.archive` 固定到独立证据提交，包含工作流附件和清单。`counts.archived` 统计已通过登记服务复查的归档数。检查收据绑定、引用、队列与图谱的一致性可运行以下命令。

```sh
curl --fail --silent --show-error 'https://mech-research-workbench.38bexosol7mxms5a.workers.dev/api/state?archive=1' | python3 ops/check_archive.py
node ops/check-ui.mjs --all-evidence
```

第二条命令使用 Node.js 22 及 Chrome，逐条读取公开证据接口，并比对桌面和窄屏页面。两者仅读取登记结果。Lean 编译、内核检查和参考差分均由 GitHub Actions 执行。

## 线索与研究范围

`FORMALIZES` 边记录原始线索如何成为范围更窄的可检验命题。已核销题目的依赖关系与原始题面都保留在各自的执行基线。策略指令只调整后续研究的排序。涉及范围、假设或目标变化时，使用新的题号。

- `BA-FAIR` 采用固定 CoW 规则的 Solidity 特化，考察中选报价。原始规则位置见 [来源锁](control/refs/BA.lock.json)。
- `WQ-CLIP` 采用 Lido 已终结提款队列的双请求情形，衡量可领权，未覆盖实际转账。
- `LP-JOINT` 比较四个独立的 SwapMath 报价步。手续费上界不代表 LP 仓位实际可提取的金额。
- `LQ-EDGE`、`PF-BOUND`、`RT-FEES` 与 `ST-CASH` 沿用各自父题的参考轨迹，并在新限定条件下检验边界。外部成交、融资和定价条件见各题的 [绑定文件](control/bindings)。
