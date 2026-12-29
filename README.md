# 机制研究台

[在线图谱](https://mech-research-workbench.38bexosol7mxms5a.workers.dev) · [固定题面](control/spec) · [审核契约](control/schemas) · [源定位](control/sources.json) · [研究背景](design/00_使用顺序.md)

GitHub 保存实现、输入、证明及证据工件，Cloudflare Worker 负责按版本、权限和研究阶段调度，D1 负责事务状态。候选只通过本地推送程序进入一次性的 `submit/` 分支。主分支提交与所有受信文件的对象编号、权限和 SHA-256 在 D1 单独固定。GitHub 账户本身的写权限由所有者管理。本地前缀限制只约束提交程序。即使主分支指针被移动，Worker 也拒绝接受新基线下的未授权执行。

## 执行路径

1. 发布端检查主分支与批准的前驱相同，通过 Git 数据接口签入控制树并向 Worker 登记摘要。独立身份不得在有运行中的租约时替换基线。
2. `ops/submit.py` 只接收 6 个有名字的文件，单独构建临时 Git 索引，用内存中的 SSH agent 推送一条新引用。`ops/pre-push` 拒绝覆盖、删除及其他前缀。
3. `ops/orchestrator.py` 向 `/api/dispatch` 提交题号、阶段、提交、分支和预算。`/api/sync` 回读 Actions 最终状态。单线程验收后，提交端和 D1 各自限制最多 8 个并行运行。每个逻辑任务最多一次重试，第二次失败封存。所有者可在页面获取配对码，再在本私有仓库的 Owner browser pairing 工作流中从 main 输入该码确认。无需输入 API 密钥。
4. 仅 `verify.yml` 允许核销机器结论。PREPARE 校验 GitHub OIDC 和清单。DIFF 在独立执行环境运行上游合约或明确列出的代码片段及合成夹具。KERNEL 使用 Lean 4.37.0、普通内核和五个外部检查器，再对独立副本运行 lake check。SEAL 发送待确认收据。最终核销要求远程运行已结束且四个作业全部通过。
5. 在 GitHub Actions 的 pack、diff、kernel、receipt 工件中查看编号对应的输入、原始参考执行、证明与签收载荷。正式结果从 D1 已核销记录读取。用户只能改变未来调度权重，不能直接写结论。

## 解释范围

所有向量均为合成场景。ST 使用固定 Staker 合约与模拟 NFT、恒定流动性和奖励代币。LQ 使用 Aave 指定源码的清算比例与最低余额守卫，限整数偿还网格。PF 保留上游资金费函数体，环境为两段各整日的固定条件。RT 以 V2 计价库配合合成的容量与固定成本。每条结论的范围都受 `control/bindings` 约束。完整实施状态以线上工作台为准，`design` 目录中的原始设计及演示收据不作为正式结果。

预算字段记录保守核销的 token 配额和各作业运行秒数。账单未由代理自行声明。代理对外部条件的独立审查封存在候选中，七个角色的程序检查以独立的签名密钥签收。单线程先行验收只使用程序审核。
