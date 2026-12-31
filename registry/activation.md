# 线索与限定范围的新命题

新命题用新编号登记。BA、WQ、LP 保留原来的题面文件、索引条目和 `live: false`。从已核销成果发现的线索留在 D1，无需补造原题面。每条线索可关联一个直接研究的正式版本。既有主张的编号、题面摘要、语义、根、派发方向、父依赖与额度不得改写。后续调整需新编号。

## 编译任务

当前目录的 `jobs` 只含 `BUILD`。每个阶段执行一次 `lake build Solution`。Worker 在收到编译摘要后等待 GitHub Actions 报告唯一作业成功。新记录使用 `kernel.mode = "lake-build"`，不要求旧版差分清单或七份角色收据。

## 目录约定

为每个正式版本添加完整的可执行目录条目，独立固定题面、前提、语义摘要、来源、模型、绑定、路线、范围、验收方向和预算。在普通 DIRECT 条目基础上使用以下字段。下表只说明差异，不能替代完整条目。

| 字段 | 已有线索 | 新发现线索 |
|---|---|---|
| `id` | 例如 `BA-FAIR` | 自选未使用的新编号 |
| `formalizes` | `BA`、`WQ` 或 `LP` | D1 原线索编号 |
| `lead_digest` | 由原索引中的 `spec_digest` 确定 | 必填，使用原线索 `spec_digest` |
| `root` | 如 `ROOT-BA` | 原线索已经占用的根 |
| `live` | `true` | `true` |
| `parent`、`requires`、`relation` | 均为空 | 均为空 |
| `goal` | `PROVE` 或 `REFUTE` | `PROVE` 或 `REFUTE` |

新发现线索的 `lead_digest` 是完整提案按 Worker 的 `canonical` 规则序列化后计算的 SHA-256。对象键排序，UTF-8，不添加空格或换行。可从公开状态的原节点 `spec_digest` 核对。新命题自己的 `spec_digest` 仍是固定题面文件的字节摘要。新模型及实现按当前的单作业流程准入和核验。

## 事务和公开解释

原有控制器身份、主分支、前驱、清单、在途租约检查保持生效。从旧版升级时先执行 [lake_build.sql](migrations/lake_build.sql)，它替换核销和归档触发器，保留历史数据。新建库使用当前的 schema.sql 与 archives.sql。升级在一个 D1 批次内执行 17 条语句，首次安装为 16 条。目录、路径、提案和重放用 `json_each` 批量读取。清单最多 1,500 个文件，原请求体长度上限仍为 400,000。每次成果晋升仍最多包含四个提案。

首次关联要求线索尚在按顺序等待准入，没有尝试、租约、准入记录或结论。新发现线索还须有活跃、已核销的来源成果。关联从原节点指向新节点，边为 `FORMALIZES`、`ROUTE_ONLY`，证书记录原题面和新题面的两个摘要。该边只表达来源关系。已绑定的源编号不能再次改指。原节点标记 `LINKED`，队列项关闭为 `DONE`，不写入准入或结论。新节点从 `READY` 和 `QUEUED / ADMIT` 开始，直接使用原根的额度、已耗、在途、截止时间和停机条件。

公开状态在原节点返回 `formal_id` 和实时派生的 `formal_stage`。只有新节点发布限定范围的结论，原节点不计作证明或反例。普通父子关系继续按规定的有效结果方向放行。已核销回归继续按根重放。切换基线后，旧准入、旧收据和结果保留。只有尚未结束、正在排队等待求解且准入属于旧基线的条目转回 `ADMIT` 阶段。原有 `REPAIR`、`OPEN`、`CONFLICT`、`DONE` 条目不会重新排队。已有记录可查。原工作流仍要求新求解和新重放在当前基线上持有有效准入。

## 批量安装和平台限制

安装仅从主分支取得提交、递归目录和索引对象，共三次外部读取。D1 读取一次已安装控制记录，再调用一次 `batch()`。同一事务先写入基线及其完整策略，再由各语句按 SHA 查找该策略，避免在每个语句中重复传输整个目录。文件只绑定一次，按 UTF-8 字节顺序排序，以便与固定路径查询重新计算的摘要一致。序列化后的策略最多 1,900,000 字节，给同一行的其他字段保留空间。超过上限时在安装前返回 `POLICY_LIMIT`。

[Cloudflare D1 限制](https://developers.cloudflare.com/d1/platform/limits/)对每条语句分别限制为 100 个绑定参数、100,000 字节 SQL，字符串、BLOB 或数据行最多 2,000,000 字节。每次 `batch()` 计一次数据库查询。[D1 批次事务文档](https://developers.cloudflare.com/d1/worker-api/d1-database/#batch)说明任一语句失败会回滚整批。[JSON 函数说明](https://developers.cloudflare.com/d1/sql-api/query-json/)给出 `json_each` 的行展开约定。[Workers 限制](https://developers.cloudflare.com/workers/platform/limits/)列出免费方案每请求最多 50 个外部子请求。测试对安装使用更保守的 D1 调用与外部调用合计上限 50。真实 CPU、网络、D1 运行时和账户额度仍需部署端核查。

## 同批推进和预算

`/api/state` 保留最近 45 条 `runs`。新增 `tracking` 返回当前基线全部 NORMAL 尝试和所有未结租约，含阶段、尝试序号、额度和状态，不含任务票据、候选分支、签名或种子。`catalog` 只发布规划所需的索引字段。`nodes` 增加 `admitted` 和 `admission_current`，`budgets` 增加 `blocked` 和 `hard_end`。快照中的图、队列、结果、跟踪记录和时间来自同一读批次。如果其间基线发生变化，返回 `SNAPSHOT_MOVED`，须重新获取快照。

普通依赖只有在实际生效的父结果与题号、语义、根、方向和目录关系一致时才开放。安装时重新计算尚未派发的普通依赖，核销时只放行等待该结果的子题。子题与原题共享根。线索关联边仅说明出处。绝不能把 `LINKED` 或准入作为解题结论。

每个已派发的 NORMAL 准入、每个已准入且排队待求解的命题，都至少保留 4,000 token 和 3,600 运行秒供后续核验。同一根内，每次派发均在插入任务的 D1 批次内重新检查其他命题的合计预留。求解租约生效时，用该任务实际保留额替换自己的预留。在途求解不再重复预留。原有触发器继续执行并发、根截止、已耗、持有和停止检查。预留纪律适用于经 Worker 进入的请求。

可离线调用 `ops/planner.py`，输入由控制端提供。它不联网、不读取密钥、不领取租约。旧版快照缺少 `catalog` 时，需在快照路径后传入同基线的 `control/index.json`。新版快照也可同时传入该索引做一致性检查。

```sh
python3 -B ops/planner.py snapshot-a.json \
  --ceilings '{"BA-FAIR":{"ADMIT":12000,"REFUTE":14000}}' > wave-a.json
python3 -B ops/planner.py snapshot-b.json --previous wave-a.json > wave-b.json
```

示例额度只演示格式。以实际目录中的 `goal` 和提交材料为准。按阶段传入的整数额度应覆盖该阶段提交文件字节与单独预留的推理余量。可调用 `envelope(submission_bytes, allowance)` 计算。允许范围为 2,000 到 40,000 token。只给一个整数时仅适用于当前阶段。省略整个额度表按 40,000 进行容量估算，不能由此得出实际耗用。已知求解额度超过最低预留时，规划器采用更高值，控制端在后续刷新应保留该报价。

- `selection` 是该批可供控制端复核的候选。可传入 `--descriptors`，内容为每个入选任务一条的 JSON 数组。每条包含 `claim`、`baseline`、`phase`、`token_ceiling`、`branch` 和 `head`。可额外给出 `attempt`、`submission_bytes` 与 `allowance`。校验后输出的 `queue_bodies` 与 `ops.orchestrator.Queue.run` 的输入一致。工具不会提交任何请求。
- `conditional_unlocks` 仅预测方向匹配时可能出现的后继。收到新的已核销结果且队列已经开放后，才能在下一次 `advance` 中入选。不能将这部分拼入当前任务列表。
- `--previous` 视上一批入选任务为已尝试提交。相同基线、题号、阶段和尝试序号出现在跟踪记录后，改用 D1 账面值。尚未确认的请求进入 `unconfirmed`，继续占并行位及额度。仅对确认未产生租约的任务传入 `--denied '["BA-FAIR"]'`。失联或超时本身不能解除保留。基线变更后须先核对旧批再重新规划。
- `projected_roots` 的 `tokens`、`cpu` 已扣除实际核销、持有、未确认请求与本批计划。`free_tokens`、`free_cpu` 再扣除后续核验预留。若求解额度小于原最低预留，`parallel_buffer` 暂时保留其差额，防止同批其他请求先抵达数据库时借用尚未释放的额度。
- 历史不完整而无法推定首次租约时间时暂缓该根。持有额与可见任务不一致、两次未获增益、停机、过期、准入不再生效、重试来源不明确、原始线索尚未形式化时均不派发。控制端必须在实际执行前重新核对快照与分支。

## 离线检查

测试使用 Node.js 22 的 `node:sqlite`、Python 3 标准库、原始 `registry/schema.sql` 和合成材料。网络请求在测试中禁用。

```sh
node --test registry/activation.test.mjs
python3 -B -m unittest discover -s ops -p test_planner.py -v
```

覆盖已知线索、新发现线索、安装回滚、重复安装、错误方向、历史保留、跨基线处理、根预算边界、共享额度、60 个回归记录、64 个正式版本与 64 个依赖修订、1,500 个固定文件、截断运行列表和规划器直接读取 Worker 快照。合成测试不执行参考程序、Lean、研究工作流或远端派发。
