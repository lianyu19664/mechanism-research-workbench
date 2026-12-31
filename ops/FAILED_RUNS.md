# 单次失败运行接收器

`ops/failed_run.py` 独立于派发器和形成服务。每次只接收一个明确的运行号、题号和该次运行的基线 SHA。票号从标准输入读取，应取自独立保存的派发记录，不放入命令行。程序不读凭据、分支、源码或本地配置，不派发、不重跑、不写云端。

## 离线示例

在仓库根目录运行。两个样例中的运行号、票号、时间、日志和提交均为合成数据。

```sh
python3 -B ops/check_failed_run.py
python3 -B ops/failed_run.py 80041 --claim ST --baseline 1111111111111111111111111111111111111111 --handoff-only < ops/fixtures/failed-run.json
python3 -B ops/failed_run.py 80039 --claim ST --baseline 1111111111111111111111111111111111111111 < ops/fixtures/failed-run-history.json
```

第一个样例的错误位置从 Solution.lean 第 9 行映射到 Proof.lean 第 2 行。只把以下对象交给该题对应的处理者。完整诊断留给协调端。

```json
{"claim":"ST","phase":"REFUTE","role":"solver","file":"Proof.lean","line":2,"column":6,"category":"TYPE_MISMATCH"}
```

第二个样例中的 DIFF 首因是 MODEL_MISMATCH。历史运行只给协调端核对，修复为 HOLD，handoff 为 null。任何诊断都不能用作立项、核销或经济结论。

## 输入与来源

默认模式只读标准输入。要求一个 JSON 对象，大小最多 16 MiB，拒绝重名键和非有限数。字段均为解码后的对象或标明的数据类型，程序不会打开 JSON 内的路径或链接。

| 字段 | 取值与核对 |
|---|---|
| ticket | 业务方独立保存的票号，格式为大写 T 后跟 32 位小写十六进制。与 GitHub 的 display_title 完整比对。公开状态不披露票号，如本地记录带票号则也须一致 |
| state | 公开的 /api/state 响应。推荐完整归档形式。按运行号唯一查找失败记录，核对题号、该次基线、变体、时间、登记序号和结果缺失 |
| workflow | 仓库 Actions 单次运行的 JSON。核对运行号、仓库名和 ID、公开属性、发起者、主分支、基线、事件、工作流、终态及首次尝试 |
| listing | 同次运行 attempts/1/jobs 的完整响应。当前流程只有 BUILD 一项作业，历史流程保留原有四项作业。逐项核对运行、分支、基线和状态。按步骤编号确定首因 |
| brief | 可选。该次 Worker 终态的本地记录。核对 ticket、run、claim、phase、variant、attempt、state、code、head、jobs。jobs 可为 JSON 字符串 |
| diagnostic | 可选。单个失败作业的本地记录。必须有 claim、run、phase、variant、attempt、job、job_id、run_attempt 和 text 或 error。text 是上限 2 MiB 的单作业日志，error 是相应阶段的已解码错误对象。使用原始候选的 admission_newlines、proof_newlines 时必须同时提供与 brief 匹配的 head。换行计数包含末尾 LF |
| ceiling、previous | 可选。该题当前阶段的令牌上限或分阶段报价，以及前一次完整规划。给出上限时调用既有离线 planner 复核本次第二次申请的资格、保留额、时限和窗口。若有尚未确认的申请，必须传入上一计划以免漏计 |

加 `--public` 才会联网。此时标准输入只传 ticket 和上述可选字段，禁止混入 state、workflow 或 listing。程序固定读取 GitHub 指定仓库和运行号下的运行元数据、首次作业列表，以及 Worker 的公开 `/api/state?archive=1`。最多三次 HTTPS GET，不读日志下载地址、不跟随重定向、不自动重试。匿名限流返回 PUBLIC_RATE_LIMIT，不能获取元数据时可用已保存的本地 JSON。离线模式核对字段一致性，不能独立证明本地响应、诊断日志或行数计数的真实性。

## 状态和隔离

退出码 0 表示完成诊断，2 表示资料被拒绝或无法取得。默认输出包含协调端 report、repair、handoff，输入冲突时无 report。仅 `--handoff-only` 的输出适合交给本题的 solver 或 admission。该模式只打印最小的文件位置和错误类别，证据不足时打印 null。它不会输出运行链接、原始异常、其他题目、票号、提交、审计记录或测试值。

- CURRENT 与 HISTORICAL 区分该次基线与当前公开基线是否相同。即使为历史运行，输入的基线也必须与该次公开记录、工作流和所有作业完全一致。
- 只有 NORMAL 首次失败、当前待修复、谱系唯一、错误类型和候选位置可核对时才生成处理者消息。负控、身份冲突、作业异常、第二次失败、缺失绑定或无法定位时不会交给 solver。
- HOLD、NO_REPAIR 和 LIMIT_REACHED 均不允许追加请求。CHECK_LINEAGE_AND_BUDGET 等待完整额度复核，REVIEW_ATTEMPT_2 仅代表给定快照和报价通过离线复核。任何状态都不会自动发起任务。
