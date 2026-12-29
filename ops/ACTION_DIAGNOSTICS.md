# 单次 Actions 失败诊断

`ops.action_diagnostics.failure_handoff(brief, packet)` 只接收一条 Worker 的 FAILED 或 EXPIRED 记录。它复用 `action_routes.route_run` 的责任划分，不下载、储存或转发原始日志。模块和测试均只依赖 Python 标准库及已有的两个离线模块。运行下列命令只检查合成数据。

```sh
python3 -B ops/check_diagnostics.py
```

## 接入

`Queue(control, diagnostics, emit)` 的签名保持不变。控制端核对本次申请与同步响应的票号、题号、阶段、变体、候选提交和已知运行号后，最多调用一次 `diagnostics(run)`。日志读取失败时保留终态。调用方仍从 `Queue.unit` 取得原始 Worker 回应。失败通知只向 `emit(claim, report)` 发送一个 `kind=diagnostic` 对象。**仅该对象可按 role 分发**。原有票号、进度事件和原始回应仅供控制端，不得转发。绑定错误、未知角色或缺失证据交 JUDGE。

旧版 `diagnostics(run)` 可返回一个失败作业的字符串或字节串。此模式不推测候选片段边界，修复保持 HOLD。结构化模式由控制端先验证仓库、身份、当前基线和运行归属，再将同一次运行的失败作业文本或已解码的 `*-error.json` 对象装入以下字段。

| 字段 | 来源与用途 |
|---|---|
| run、claim、phase、variant、attempt | 逐一匹配 brief。attempt 是 Worker 谱系序号，取 1 或 2 |
| job、run_attempt | 对应 PREPARE、DIFF、KERNEL 或 SEAL 中的唯一失败作业。GitHub 尝试序号固定为 1 |
| text、error | 可选的单作业文本和同一步骤的错误对象。若同时有 FMW_ERROR 与工件，二者须一致。文本上限为 2 MiB |
| head、admission_newlines、proof_newlines | 可选。边界计数只取该候选原始文件中的 LF 数，包含末尾 LF。提供计数时 head 必须匹配 Worker 的候选提交 |
| workflow、listing | 可选，成对提供。对应工作流运行对象和首次运行的完整 jobs 响应。附加核验运行号、工作流、基线、结论与步骤，报告逐作业秒数、向上取整后的总秒数及后续失败步骤数。若 brief 有 ticket，同时核验 display_title |

作为离线接口，`python3 -B ops/action_diagnostics.py` 接受标准输入上的单个 JSON 对象，两个字段为 `brief` 和可选的 `diagnostic`。输入整体上限为 4 MiB。示例只含合成字段。

```json
{
  "brief": {
    "run":"7123", "claim":"ST", "phase":"REFUTE", "variant":"NORMAL", "attempt":1,
    "state":"FAILED", "code":"REFERENCE_REJECTED",
    "jobs":{"PREPARE":"success", "DIFF":"failure", "KERNEL":"skipped", "SEAL":"skipped", "failedStep":"Replay independent references"}
  },
  "diagnostic": {
    "run":"7123", "claim":"ST", "phase":"REFUTE", "variant":"NORMAL", "attempt":1,
    "job":"DIFF", "run_attempt":1,
    "error":{"stage":"diff", "reason":"CANDIDATE_DIFFERENCE", "type":"ValueError", "frames":[["diff.py",169,"reference"],["common.py",8,"require"]]}
  }
}
```

本例输出为 VECTOR_REVIEW，由 R_TRACE 核对 `diff.py` 第 169 行，保留 HOLD。代码不会输出实际向量、异常正文、路径、票号、候选哈希或步骤自由文本。

## 判断依据

- PREPARE、DIFF、KERNEL、SEAL 依次执行。先前作业必须成功，后续作业必须跳过。登记端代码描述失败步骤，首条同阶段 FMW_ERROR 细化具体原因。例如 PIN_MISMATCH 也可能对应候选向量 TEST_CAP。若作业中有多项失败，按步骤编号找最早者，后续上传错误不覆盖原始原因。
- KERNEL 保留 LAKE_REJECTED 后的首个错误位置，并核对 LAKE_STATUS。Solution.lean 首四行为固定前缀。其后按原始 LF 数与连接符定位 Admission.lean、Proof.lean 或生成义务。source.line 与 source.local_line 均从 1 起，column 保留工具原值。controller_source 指向受控 Python 文件内的失败检查，跳过 common.require。日志行号从 1 起算。
- repair 是建议。HOLD 等待复核，预期负控为 NO_REPAIR，第二次失败为 LIMIT_REACHED。只有完成绑定的 NORMAL 首次失败、明确的环境或传输问题、超时或已定位到候选的构建问题才可进入 CHECK_LINEAGE_AND_BUDGET。取消、REPLAY、未知退出码、语义差异和拒绝判决均不会触发自动重试。
- 控制端可用 `repair_review(report, snapshot, baseline=base, ceiling=cost, now=now, previous=previous_plan)` 复核同一基线、精确运行记录、完整 tracking 与已有 planner 的资格、时限、费用和并发限制。存在未确认预留时传入上一份计划。仅给出 REVIEW_ATTEMPT_2 或 HOLD，不发请求，不生成派发体，不修改 D1，也不重跑 Actions。控制端仍须独立核验新的提交、审计及额度。
