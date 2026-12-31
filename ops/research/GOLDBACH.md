# 哥德巴赫研究台怎样拆题和验收

## 谁决定研究路线

[Our Goldbach 的项目论文](https://arxiv.org/pdf/2612.38135#page=2)把选题、找路线和判断公式是否表达原意交给人，把已发布任务的证明验收交给机器。论文举出一条由一名成员选定、另七名成员完成六个引理和主定理的路线。[主仓贡献指南](https://github.com/CGandGameEngineLearner/goldbach-proofs/blob/133b0fd6fb5b3285b5bdd7ed7fb04e57d9f34391/CONTRIBUTING.md#L59)要求路线提案写出文献依据、可独立验证的下一条引理及其依赖，由另一人核对量词、假设和结论，维护者合入清单。

Agent 也参与拆题。[官方研究流程](https://github.com/Goldbach-Proofs/goldbach-proofs-cli/blob/219c4345819d365c53038286e19345a0b1a9f29b/.agents/skills/goldbach-research-loop/SKILL.md#L44-L72)让 Agent 盘点母题尚缺的推导，检查现有成果，比较各分支成功或被推翻后的价值，再写 Lean 题面。只服务一次推导的短引理并回原题，没有进展时可以不发题。[参与者的实验报告与材料](https://github.com/Lucifer-St/goldbach-ai-formalization)记录了人指挥多个模型的实例。这些资料支持人机协作的结论，无法确定每道题最初由谁提出。

同一题内部还有一层分工。[证明小组手册](https://github.com/CGandGameEngineLearner/goldbach-proofs/blob/133b0fd6fb5b3285b5bdd7ed7fb04e57d9f34391/.agents/skills/goldbach-proof-teams/SKILL.md#L33-L70)让领队先检查下游推导是否用得上每条接口引理，再按依赖分包给不同助手。发现假设不足时，助手交回反例或缺失条件，领队统一更新接口。这里的助手可以并行试证，能否正式改动题库仍取决于研究台权限。

## 任务怎样流转

[研究台](https://www.goldbach.tech/)采用 [Vite 和 React 前端、Python 控制面](https://github.com/Goldbach-Proofs/goldbach-web/blob/79a173193e06cd4a566e4eea20b05617a2ef430d/README.md#L3-L35)。Git 保存题库与证明源码，运行数据库记录认领和裁决。控制面用 [TopologicalSorter](https://github.com/Goldbach-Proofs/goldbach-web/blob/79a173193e06cd4a566e4eea20b05617a2ef430d/deploy/web/control_plane/persistence/tasks.py#L474-L503) 检查依赖，区分就绪、前提未完成和被反驳阻断。依赖图回答谁能先做，逻辑上能否从子题推出母题还须另证。

常规制题先排入 [check_statement](https://github.com/Goldbach-Proofs/goldbach-web/blob/79a173193e06cd4a566e4eea20b05617a2ef430d/deploy/web/control_plane/persistence/tasks.py#L712-L768)，[收到通过裁决再核对冲突并入库](https://github.com/Goldbach-Proofs/goldbach-web/blob/79a173193e06cd4a566e4eea20b05617a2ef430d/deploy/web/control_plane/store.py#L1947-L1982)。发布后冻结陈述、模块和文件。[双轨拆题规范](https://github.com/Goldbach-Proofs/goldbach-proofs-cli/blob/219c4345819d365c53038286e19345a0b1a9f29b/.agents/skills/goldbach-research-loop/references/decomposition-deliverables.md#L7-L25)把开放猜想单列为挑战，条件归约则把未证前提写入公式。证明了 `P → Q`，可以先复用这条推导，仍需单独取得 `P` 才能据此推出 `Q`。例如[首条题卡](https://github.com/CGandGameEngineLearner/goldbach-proofs/blob/133b0fd6fb5b3285b5bdd7ed7fb04e57d9f34391/research/gaps.json#L3-L18)的[证明](https://github.com/CGandGameEngineLearner/goldbach-proofs/blob/133b0fd6fb5b3285b5bdd7ed7fb04e57d9f34391/lean/Conjectures/Goldbach/PrimeWeightExtraction.lean#L1-L17)只从权函数的支撑条件和卷积正性提取素数对。所有目标偶数的卷积正性仍需证明。

[独立 CLI](https://github.com/Goldbach-Proofs/goldbach-proofs-cli/blob/219c4345819d365c53038286e19345a0b1a9f29b/README.md) 通过 tasks、prepare、submit、status 选题、取冻结目标、私密提交、查回执。[CI v4](https://github.com/Goldbach-Proofs/goldbach-ci/blob/176c1dc2b77e1f40caa6ce6cd4f6cf0e95d127f9/README.md#L34-L60) 由 FastAPI 主服务分配核验作业，Worker 编译并用 leck 重放，裁决回传控制面。提交反例需证明原命题的否定。核验通过后[停用依赖该前提的归约](https://github.com/Goldbach-Proofs/goldbach-web/blob/79a173193e06cd4a566e4eea20b05617a2ef430d/deploy/web/control_plane/store.py#L2105-L2128)，其他拆法仍可继续。

## 一条可逐行复查的归约

[Cut52c479483b5aea1544c33838.lean](https://github.com/CGandGameEngineLearner/goldbach-proofs/blob/133b0fd6fb5b3285b5bdd7ed7fb04e57d9f34391/lean/Conjectures/Cuts/Cut52c479483b5aea1544c33838.lean#L12-L19) 将算术级数中的 ψ 估计按模数分为 3 至 30 和 31 至 105 两段。两段保留相同的起点和误差界，按 `q ≤ 30` 分情况证明两条前提足以推出原目标。[Assemblycf25233b1f624ab05880ea37.lean](https://github.com/CGandGameEngineLearner/goldbach-proofs/blob/133b0fd6fb5b3285b5bdd7ed7fb04e57d9f34391/lean/Conjectures/Cuts/Assemblycf25233b1f624ab05880ea37.lean#L1-L8) 导入两份子证明，按原顺序传给归约定理。[组装程序](https://github.com/Goldbach-Proofs/goldbach-web/blob/79a173193e06cd4a566e4eea20b05617a2ef430d/deploy/web/control_plane/persistence/assemblies.py#L61-L157) 仅在前提全部获证后生成父题源码并送验。

[贡献指南](https://github.com/CGandGameEngineLearner/goldbach-proofs/blob/133b0fd6fb5b3285b5bdd7ed7fb04e57d9f34391/CONTRIBUTING.md#L105-L124)记录了旧制允许用户提交含二至四个前提的归约。本次读取[官网健康接口](https://www.goldbach.tech/health)所得版本为 `79a1731`，其[提交处理代码](https://github.com/Goldbach-Proofs/goldbach-web/blob/79a173193e06cd4a566e4eea20b05617a2ef430d/deploy/web/control_plane/store.py#L1210-L1216)明确拒绝用户新增 cut，归约由题库编写。既有组装记录不能证明该入口仍开放。

## 交易机制工作台的取舍

从规则来源和可核查的条款差异选题，保留外部方向入口。遇到费率分档，可先问阈值两侧是否穷尽取值、等号归哪一档，再用 Lean 检查分段结论能否合成原命题。候选陈述通过 BUILD 只代表准入，证明和反驳另计。

沿用研究建模、命题研究、敌对核验三个权限域与两次冻结。由 D1 记录预算，GitHub Actions 单 BUILD 使用 Lean 4.37.0，Worker 展示结果。研究台的制题审批、积分、弹性集群和独立重放增加人力或基础设施成本。此处采用确定性机器准入，舍弃人工逐题签收和额外内核。判断一个新分支是否值得推进，要看它能否借助规则差异、反例或可复用前提，减少原命题仍需证明的情形。
