# 自主命题形成

研究轮次和证明队列独立。三个角色只写各自的输入，控制端负责冻结、比较和发布。正式目录始终可以为空。

## 无人值守选题

`python3 -B ops/formation.py pool` 在本地读取[公开来源](research/markets.json)。从同一输入分别计算原规则和对照规则的每一步，在规则截点两侧继续试探。两者终值始终一致时不派题。出现差异时，生成计量恒等式和待反驳的全域等价猜想。如果每个非零前缀差都同号，再据此生成一个方向的不等式。恒等式优先，有可核对的已公布费用、首步一致而后分歧的样本优先，在同组中按相对差额和题号排序。相对差额为绝对差额除以两者中较大的终值。

用 `--direction 期权` 按关键词筛选，或用 `--source /path/to/rules.json` 单独提供一条或一组来源。新记录沿用规则文件的字段，提供可公开的出处、原文短摘、版本、定位、经济范围、计量单位和 `[c, r, xs]` 观测。程序不抓取链接、不执行输入脚本。新的规则语义需要在可信代码中同时实现数值参考和参数化 Lean 定义。只更换机构名不会重复发布已冻结的同一机制和目标。

从干净的 `main` 运行 `python3 -B ops/submit.py explore --rounds N`，可以搭配上述两个参数。程序按顺序执行至多 N 轮，每轮自动选一题，由同一程序依次写入三个独立提交，选题前与推送前都核对 D1 根预算。无可用方向时退出。公开草稿只保存公开材料，受保护的保留测试在 GitHub Actions 内另行抽取。需要仅生成草稿时运行 `python3 -B ops/formation.py draft "$w"`。

下列分步方式适用于自行提交研究材料。以当前可信 `main` 为起点，变量 `w` 指向一个尚不存在的仓外临时目录。

```sh
w="$(mktemp -d)/round"
python3 -B ops/formation.py begin "$w"
```

工作区使用独立 Git 仓库，初始化后无远端。每个阶段只允许新增指定的普通文件。提交之间必须是单父快进关系。CI 从最终提交反向读取三个 Git 差异，逐项验证路径、模式、大小、对象和前驱，不检出草稿。任何阶段改写前一阶段、工作流、控制程序、正式目录或其他路径都会被拒绝。隔离依靠可核对的写入范围和受保护执行环境，Git 作者名不提供权限。

## 研究建模 Agent

在 `$w/discovery/model/` 写入 [world.json](research/templates/world.json)、`World.lean` 和每个来源的 `sources/<ID>.raw`。保存版本、定位、原始字节 SHA-256、已有知识及它覆盖的公开样本摘要。建模时先明确对象、可见信息、两种可行动作、竞争基线、资源、时间和终点。声明必须参数化，不能把样例数值塞进规则。可选择锁定的 [Mathlib 和 Batteries 模块](../control/toolchain/README.md)。

```sh
python3 -B ops/formation.py freeze-world "$w"
```

第一次冻结会生成 `freeze.json` 和 `world_digest`。其中绑定前驱基线、上一轮摘要、样本生成器、Lean 环境、世界、来源及使用独立参考执行器算出的缺口。此时不能有候选文件。三个可选缺口各有不同的核对方法。

- `INDISTINGUISHABLE` 按基线观测分组，要求同组真实结果不同且整组可行动作交集为空。
- `THEORY` 用有来源的已知结果所覆盖的样本并集求差，必须得到尚未覆盖的点。
- `BEHAVIOR` 从相同初态和外生输入起步，重演两套合法机制，要求完整轨迹有分歧。

这些都是可枚举的缺口证据。原始来源的现实含义、已知结果列表的完整程度和未建模因素仍须在研究中说明。

## 命题研究 Agent

在 `$w/discovery/candidates/` 按 [formation.json](research/templates/formation.json) 新增 `<ID>.json` 和对应的 `<ID>.lean`。将第一次冻结输出的摘要写入 `card.world_digest`。Lean 片段在冻结世界后追加，只能定义联合准入、目标、目标否定。控制端规定目标方向、声明依赖和可变参数的核对方式，见[探针](PROBES.md)。候选不能写入证据、决定、优先级、预算或目录文件。父子关系的 NECESSARY、SUFFICIENT、EQUIVALENT 分别须有 P → L、L → P、P ↔ L 的正式准入义务。单纯路线使用 ROUTE_ONLY。

```sh
python3 -B ops/formation.py nominate "$w"
```

允许候选集为空。保存命令返回的提交号供下一角色绑定。

## 敌对核验 Agent

只新增 `$w/discovery/adversary/cases.json`。按 [cases.json](research/templates/cases.json) 将 `batch` 替换为上一步返回的提交号，并提供一至两个互不重复、与已知样本不重合的合法输入。不能改模型、目标或保留测试。

```sh
python3 -B ops/formation.py challenge "$w"
```

将这三个输入提交作为独立草稿供 GitHub 读取。草稿无需合入主干。触发当前 `main` 的 [formation.yml](../.github/workflows/formation.yml)，`draft` 取最后一个提交的完整 SHA。真实 Lean 运行仅在 Actions 上进行。

## 确定性准入与第二次冻结

1. 验证世界、来源、缺口、历史轮次和角色边界，重算第一次冻结。
2. 在锁定环境读取实际声明体、量词、依赖、信息时序、公理和算术风险。控制端核对正式目标与测试公式的定义相等性。
3. 逐点验证联合前提、合法性、可区分见证和原始缺口的保留情况。
4. 核对原机制和合法替代机制的每个状态，记录首次分歧，并重算受保护保留样本。
5. 检查作者参数微扰、真实离散边界、目标与否定各 40000 心跳的短搜，以及合取剥离。
6. `DERIVATION` 要求形式化推出必要条件，并在移除该前提后得到真实失败点。`COVERAGE` 要求在原始缺口上增加超过已知结果的覆盖。`EXPLORE` 仅留下有限探测记录。
7. 只在受保护环境重算后物化结果。比较同一缺口下的候选，前提与风险集合均不扩大、覆盖与贡献集合均不缩小且至少一项严格改善者支配另一项。并列按题号排序，同一语义只留一项。每轮合计最多两题。

`ops/research/rounds/<轮次>.json` 记录输入提交、第一次冻结、全部裁决和入选证据。每轮链接上一轮完整摘要，零入选也需要留痕。控制端仅把入选项写入新树，依次绑定研究输入与机器证据、规格、索引行和自动产生的 KEEP。没有独立收益转换证明时 `payoff_bridge_digest` 为 null。

## 受保护发布

`Recompute` 在 `formation-screen` 环境只读取独立 Secret `WB_HOLDOUT_SALT`。使用至少 32 个字符的高熵独立随机值，勿与任何访问凭据复用。只给控制程序提供盐，编译子进程使用新的临时 HOME 和最小环境。工作流没有授予该作业 OIDC 写权限。它输出未来 Git 树、完整路径清单和索引的摘要，以及只含 `catalog.patch`、`publication.json` 的工件。

独立的 `Publish` 作业在 `formation` 环境中取得 OIDC 身份。它只消费固定形状的摘要，向 Worker 登记前驱与未来树。安装时只接受在该前驱上应用补丁生成的单父主干提交，必须与已登记树完全相同。可先运行 `git apply --index catalog.patch`，核对 `git write-tree` 与工件中的 `tree`，再用 `python3 -B ops/catalog.py --check` 检查目录。正式派发还会核对 D1 的受保护记录、Git 清单及工作流身份，详见[注册服务](../registry/activation.md)。

[回归工作流](../.github/workflows/regression.yml) 的合成演练只使用一次性测试盐、本地 Git、模拟 OIDC 和内存数据库，不授予线上发布权限，不改变正式目录。
