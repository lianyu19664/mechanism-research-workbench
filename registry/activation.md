# 目录发布与任务推进

使用 [activate.yml](../.github/workflows/activate.yml) 从仓库所有者派发的 `main` 取得 `id-token: write`。Worker 对 `/api/activate` 验证签名、受众、工作流、环境、提交、所有者和首次运行身份。无参数时只安装当前主干。默认阶段 ADMIT 带 `claim`、`branch` 和 `head` 时还会派发准入并等待 BUILD 回执。安装与 OIDC 使用记录在同一 D1 批次落账。工作流不需要 Cloudflare Token 或 Worker 控制密钥。

求解时先用 `ops.submit.push` 从已准入的当前基线建立独立提交分支，按下文的规划器复核额度。对该基线调用 `ops.submit.workflow('activate', base, claim=claim, branch=branch, head=head, phase=goal, token_ceiling=str(cost))`。此时跳过安装，`goal` 只能取已冻结的 PROVE 或 REFUTE。Worker 在原有的 NORMAL 预留事务中核对准入结果和队列，并绑定 OIDC 运行号与唯一任务。只有该次激活能通过此入口同步该求解。核销仍要求独立的 verify 单 BUILD 全绿，最终核对 `/api/state` 中的基线、提交、运行号、极性和活动结果。

空目录允许单父代码更新。已有命题后，形成发布只能增加经过登记的数据，控制代码和先前题面固定。每次换基线都须核对旧准入是否仍为当前版本，重新准入后才能在新版本求解。完整核对读 `/api/state`，页面预览读 `/api/state?archive=0`。完整状态还须同时满足 `errors` 与 `missing` 为空。

[命题形成](../ops/FORMATION.md) 完成后运行 `python3 -B ops/catalog.py --check`。正式目录只接受 live 且为 KEEP 的条目。主分支、前驱、文件清单、题面摘要和在途租约由 Worker 核对。已有 D1 节点的题面、依赖身份和预算在普通发布中不可改写。常规修订使用新编号。

独立新题使用新的根。父子题共享根并登记 `parent`、`requires` 和 `relation`，派发依赖与逻辑蕴涵分开核对。任务生成的提议只存为附属事件，不建立节点、预算或队列。正式立项须经独立形成轮次，完成受保护机器核验。

新库使用 [schema.sql](schema.sql) 和 [archives.sql](archives.sql)。现有表保留历史格式兼容。每阶段仅运行一个 BUILD 作业，一次执行 `lake build Solution`。

## 空目录与机器证据

`claims` 与 `assessments` 都为空数组时，安装保留基线和文件清单摘要，不为该版本写入 `pinned_paths`。此时 `/api/state` 与 `/api/state?archive=1` 均返回完整状态，`status` 为 `COMPLETE`，`alignedClaims` 为 0。存在旧节点、队列、预算或任务会中止安装。

新增轮次或安装非空目录时，Worker 要求当前可信基线上的形成工作流先向 `/api/formation` 登记未来 Git 树。登记时核对 OIDC、仓库、所有者、主干、运行次数、环境和两个作业，将公开绑定存入既有 `oidc_uses`。不保存身份令牌或保留测试盐。安装时核对运行已成功，前驱、工作流对象、未来树、完整清单和索引摘要完全匹配，旧轮次不变。派发前重新核对受保护绑定、清单和主干父提交，事务内再次确认绑定有效。

目录按形成记录自动产生 KEEP，证明提交和线索没有写入资格。用 `node --test ops/check-worker.mjs ops/check-value.mjs` 可在内存数据库上核对 OIDC、安装、篡改拒绝、派发及空目录状态。

## 同批推进和预算

`/api/state` 保留最近 45 条 `runs`。新增 `tracking` 返回当前基线全部 NORMAL 尝试和所有未结租约，含阶段、尝试序号、额度和状态，不含任务票据、候选分支、签名或种子。`catalog` 只发布规划所需的索引字段。`nodes` 增加 `admitted` 和 `admission_current`，`budgets` 增加 `blocked` 和 `hard_end`。快照中的图、队列、结果、跟踪记录和时间来自同一读批次。如果其间基线发生变化，返回 `SNAPSHOT_MOVED`，须重新获取快照。

普通依赖只有在实际生效的父结果与题号、语义、根、方向和目录关系一致时才开放。安装时重新计算尚未派发的普通依赖，核销时只放行等待该结果的子题。子题与原题共享根。线索关联边仅说明出处。绝不能把 `LINKED` 或准入作为解题结论。

每个已派发的 NORMAL 准入、每个已准入且排队待求解的命题，都至少保留 4,000 token 和 3,600 运行秒供后续核验。同一根内，每次派发均在插入任务的 D1 批次内重新检查其他命题的合计预留。求解租约生效时，用该任务实际保留额替换自己的预留。在途求解不再重复预留。原有触发器继续执行并发、根截止、已耗、持有和停止检查。预留纪律适用于经 Worker 进入的请求。

可离线调用 `ops/planner.py`，输入由控制端提供。它不联网、不读取密钥、不领取租约。旧版快照缺少 `catalog` 时，需在快照路径后传入同基线的 `control/index.json`。新版快照也可同时传入该索引做一致性检查。

```sh
python3 -B ops/planner.py snapshot-a.json \
  --ceilings '{"DEMO":{"ADMIT":12000,"REFUTE":14000}}' > wave-a.json
python3 -B ops/planner.py snapshot-b.json --previous wave-a.json > wave-b.json
```

示例额度只演示格式。以实际目录中的 `goal` 和提交材料为准。按阶段传入的整数额度应覆盖该阶段提交文件字节与单独预留的推理余量。可调用 `envelope(submission_bytes, allowance)` 计算。允许范围为 2,000 到 40,000 token。只给一个整数时仅适用于当前阶段。省略整个额度表按 40,000 进行容量估算，不能由此得出实际耗用。已知求解额度超过最低预留时，规划器采用更高值，控制端在后续刷新应保留该报价。

- `selection` 是该批可供控制端复核的候选。可传入 `--descriptors`，内容为每个入选任务一条的 JSON 数组。每条包含 `claim`、`baseline`、`phase`、`token_ceiling`、`branch` 和 `head`。可额外给出 `attempt`、`submission_bytes` 与 `allowance`。校验后输出的 `queue_bodies` 与 `ops.orchestrator.Queue.run` 的输入一致。工具不会提交任何请求。
- `conditional_unlocks` 仅预测方向匹配时可能出现的后继。收到新的已核销结果且队列已经开放后，才能在下一次 `advance` 中入选。不能将这部分拼入当前任务列表。
- `--previous` 视上一批入选任务为已尝试提交。相同基线、题号、阶段和尝试序号出现在跟踪记录后，改用 D1 账面值。尚未确认的请求进入 `unconfirmed`，继续占并行位及额度。仅对确认未产生租约的任务传入 `--denied '["DEMO"]'`。失联或超时本身不能解除保留。基线变更后须先核对旧批再重新规划。
- `projected_roots` 的 `tokens`、`cpu` 已扣除实际核销、持有、未确认请求与本批计划。`free_tokens`、`free_cpu` 再扣除后续核验预留。若求解额度小于原最低预留，`parallel_buffer` 暂时保留其差额，防止同批其他请求先抵达数据库时借用尚未释放的额度。
- 历史不完整而无法推定首次租约时间时暂缓该根。持有额与可见任务不一致、两次未获增益、停机、过期、准入不再生效、重试来源不明确、原始线索尚未形式化时均不派发。控制端必须在实际执行前重新核对快照与分支。
