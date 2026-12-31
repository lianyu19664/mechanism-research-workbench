# 机制研究台

[在线图谱](https://mech-research-workbench.38bexosol7mxms5a.workers.dev) · [固定题面](control/spec) · [审核契约](control/schemas) · [源定位](control/sources.json) · [研究背景](design/00_使用顺序.md)

GitHub 保存实现、输入、证明及证据工件，Cloudflare Worker 负责按版本、权限和研究阶段调度，D1 负责事务状态。候选只通过本地推送程序进入一次性的 `submit/` 分支。主分支提交与所有受信文件的对象编号、权限和 SHA-256 在 D1 单独固定。GitHub 账户本身的写权限由所有者管理。本地前缀限制只约束提交程序。即使主分支指针被移动，Worker 也拒绝接受新基线下的未授权执行。

仓库公开后，验证运行使用 GitHub 标准 Ubuntu 托管运行器。公开读取不授予调度或写入权限。Worker 只接受本仓库、指定所有者、公开可见性、已固定主分支与指定工作流的首轮手动调度身份。配对还要求发起浏览器持有独立的 HttpOnly 会话。请只输入自己的配对码。

## 研究取舍

[给产品设计者的札记](ops/research/PRODUCTS.md)从付费需求出发，讨论交付对象、赎回顺序和停机权。[有限状态下的资金下界](ops/research/DUAL.md)把期权备付和收益权分配归结为同一个定价问题。两篇提供待验证的问题，认证结果以线上证据为准。

[选题工作簿](ops/research/FRONT.md)保留每条问题的替代方案、子题与取舍。首批 12 条研究线中 9 条面向中心化交易所，3 条面向链上机制。探索中的构想不计入形式成果。

[首轮 37 项核验](ops/research/RELEVANCE.md)将机制价值和形式结果分别记录。[价值清单](control/value.json)以题面摘要匹配具体版本。只有 KEEP 参与新的求解，合并与改题不会撤销历史证据。

采用组合路线时，准入阶段先把各子题当作前提，检验能否恢复冻结目标。最终阶段必须实证这些前提并重新组合，原目标也由提交者独立证明。Lean 在同一次构建中检查组合证明和原目标。单条路径失败只撤下这一条路径。

## 执行路径

1. 发布端核对 GitHub 主分支和前驱提交，向 D1 登记基线。变更前须等待在途任务结束。
2. `ops/submit.py` 使用本机 SSH 配置推送新的 `submit/` 分支。必交文件为 `Model.lean`、`Admission.lean` 和 `Proof.lean`。可以附上 `proposal.json`，也兼容旧的 `vectors.json` 和 `audits.json`。
3. `ops/orchestrator.py` 将题号、阶段、候选提交和预算发送到 `/api/dispatch`。Worker 根据价值分级、父题状态及预算派发任务。
4. [verify.yml](.github/workflows/verify.yml) 只运行一个 `BUILD` 作业。控制端校验候选来源、冻结模型和声明头。准入时编译准入声明，终局时再包含最终证明。两者均用 Lean 4.37.0 运行一次 `lake build Solution`，拦截 `sorry`、`sorryAx` 和 `admit` 占位符。
5. Worker 通过 GitHub OIDC 绑定运行，收到构建摘要后等待 `/api/sync` 确认作业成功，再登记结果。`build-<run>` 工件包含本次输入、Lean 工程、构建日志和结果摘要。

## 解释范围

所有向量均为合成场景。ST 使用固定 Staker 合约与模拟 NFT、恒定流动性和奖励代币。LQ 使用 Aave 指定源码的清算比例与最低余额守卫，限整数偿还网格。PF 保留上游资金费函数体，环境为两段各整日的固定条件。RT 以 V2 计价库配合合成的容量与固定成本。每条结论的范围都受 `control/bindings` 约束。完整实施状态以线上工作台为准，`design` 目录中的原始设计及演示收据不作为正式结果。

新记录标记为 `lake-build`。验收只检查冻结的 Lean 声明和证明能否在选定环境中无占位符地编译，不检查传递公理、执行合约差分或收集角色签名。历史记录保留原始验收方式和归档。预算继续记录 token 配额和实际作业秒数。

## Lean 外部依赖

新题可在 `control/editions/<题号>.json` 顶层指定 `"lean_profile": "mathlib-nat"` 或 `"lean_profile": "batteries-nat"`。前者导入 `Mathlib.Data.Nat.Init`，后者独立导入 `Batteries.Data.Nat.Lemmas`。省略该字段时沿用原有的无外部包环境。已经冻结的题目保留原来的模型和环境。

[依赖锁](control/toolchain/lean-packages.json)固定模块、直接依赖、传递依赖、提交号及源码摘要。控制端生成一个项目，按需运行 `lake exe cache get`。Actions 缓存工具链、源码压缩包和 Mathlib 编译缓存。扩展依赖和复核证书的步骤见[依赖接入说明](control/toolchain/README.md)。

## 在线核对

[全量登记簿](https://mech-research-workbench.38bexosol7mxms5a.workers.dev/api/state?archive=1) 包括全部有效与已撤回结果。每条记录都保留执行时的基线、候选提交和核销状态。归档完成后，`links.archive` 固定到独立证据提交，包含工作流附件和清单。`counts.archived` 统计已通过登记服务复查的归档数。检查收据绑定、引用、队列与图谱的一致性可运行以下命令。

```sh
curl --fail --silent --show-error 'https://mech-research-workbench.38bexosol7mxms5a.workers.dev/api/state?archive=1' | python3 ops/check_archive.py
node ops/check-ui.mjs --all-evidence
```

第二条命令使用 Node.js 22 及 Chrome，逐条读取公开证据接口，并比对桌面和窄屏页面。两者仅读取登记结果。正式编译由 GitHub Actions 执行。

## 线索与研究范围

`FORMALIZES` 边记录原始线索如何成为范围更窄的可检验命题。已核销题目的依赖关系与原始题面都保留在各自的执行基线。策略指令只调整后续研究的排序。涉及范围、假设或目标变化时，使用新的题号。

- `BA-FAIR` 采用固定 CoW 规则的 Solidity 特化，考察中选报价。原始规则位置见 [来源锁](control/refs/BA.lock.json)。
- `WQ-CLIP` 采用 Lido 已终结提款队列的双请求情形，衡量可领权，未覆盖实际转账。
- `LP-JOINT` 比较四个独立的 SwapMath 报价步。手续费上界不代表 LP 仓位实际可提取的金额。
- `LQ-EDGE`、`PF-BOUND`、`RT-FEES` 与 `ST-CASH` 沿用各自父题的参考轨迹，并在新限定条件下检验边界。外部成交、融资和定价条件见各题的 [绑定文件](control/bindings)。
