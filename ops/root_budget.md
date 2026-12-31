# 有限根预算和批次选择

`ops/root_budget.py` 依赖同目录的 `planner.py`、`submit.py`、`control/submission.py` 和 Python 标准库。控制端在 `Queue.run` 之前调用 `prepare`。模块通过传入的控制通道只读取排序，在专属目录维护一次本地检查点。派发、跟踪、候选分支验证和云端核销由控制端负责。每个调度域共用一个检查点。

## 接入

控制端传入刚取得的 `/api/state` 快照，优先使用 `?archive=1` 的完整历史。主分支基线需独立固定。候选文件夹按阶段独立打包。准入（`ADMIT`）仅提交 `Model.lean` 和 `Admission.lean` 两份 Lean 文件，严禁附带 `Proof.lean`。求解（`PROVE`、`REFUTE`）和重放（`REPLAY`）必须再提交 `Proof.lean`。`vectors.json`、`audits.json` 和 `proposal.json` 均可省略。两个阶段均按实际提交的文件字节总数计价。准入时为尚未生成的求解材料预留估计费用。进入求解阶段后按实际材料重新报价。提交工具 `submit.push(..., phase=phase)` 与计价工具均要求显式指定阶段。

```python
from ops.root_budget import measure, prepare

info = measure(folder, allowance, phase=phase)
v = info["token_ceiling"]
quotes = {claim: {phase: [v, v]}}
if phase == "ADMIT":
    quotes[claim][goal] = [v, v]  # 求解阶段的暂估
descriptors = [dict(claim=claim, phase=phase, attempt=attempt,
                    branch=branch, head=head, baseline=baseline, **info)]
batch = prepare(queue, journal, state, quotes, descriptors, baseline=baseline)
requests = batch["queue_bodies"]
```

候选集合由这一批描述符限定，允许同时提供多条。将同根其他在途、待修复和已准入待求解命题的未来开销计入 `quotes`。未结且缺少报价的根停止新增选择。已签出的报价保留在检查点中。每个阶段的单个整数与两个相同的报价等价。显式的单元素数组只保护首次尝试并关闭该阶段的本地修复路径。已承诺的尝试数在同一基线内锁定。实际材料或推理余量变化后重新计价，不能靠调低报价绕过余额限制。

首次尝试须由本次 `prepare` 读取 `rank`。若现有首次请求仍在执行或尚未确认，等待核对后再取得排序。分数按队列优先级乘根权重校验，同分按命题编号升序。只从服务端排序中筛选已备妥、满足依赖、能够负担完整路径的请求，保持相对顺序。返回的 `direction_key` 对整批相同。若需就地检查派发时限，传入批次、仅入选的描述符和当前秒数调用 `bodies(batch, selected_descriptors, now=epoch)`。随后只能将请求体交给现有的 `queue.run(requests)`，不要再次调用 `queue.run_ranked`。同批请求并行，D1 的实际入账顺序可能不同。排序预览不能证明请求已生效。

修复用独立一次 `prepare(..., repair=True)`，按队列优先级降序、编号升序处理。不读取排序，不附方向键。需要同一基线、命题、阶段和 NORMAL 类型下唯一一次已结束的首次 FAILED 或 EXPIRED 记录。两次失败、OPEN、CONFLICT、DONE、LINKED 和重放都不能进入。切换基线后只有 Worker 已明确放回 QUEUED / ADMIT、仍有旧有效准入且尚无结论的任务可按首次重新准入。旧基线的 REPAIR 不会重新开户或额外预扣未来费用。若这次重新准入的首次尝试失败，可以按本基线的记录修复。

## 预算和后继

- `roots[root]` 的 `tokens`、`cpu` 和 `tasks` 是已扣除实际支出、真实租约、未确认请求、原有承诺和此次新增承诺的余额。`committed` 与 `added` 依次给出原承诺和新增承诺的 token、运行秒、尝试数，均包含在上述计算中。不要再扣一次。
- 每次预留 3,600 运行秒及 4,800 墙钟秒，可按步骤加 `margin`。成功或失败时，实际消耗以 D1 为准。每次准入后至少留下 4,000 token 供求解。小于该值的求解在租约入账前不能把差额让给并发任务。完整路径按每个前缀的最高预留量计算，避免重复扣款。
- `blocked`、两次无增益、固定根截止、费用余额、运行秒和明确指定的本地窗口分别把关。根未启动时计划截止按本次规划时刻加 32,400 秒估算，`clock_basis` 区分预计与实际。新基线不得重置已经存在的根预算或截止。按现行策略将 24 个任务保守地解释为每根全部尝试，普通依赖最多五条边，每个父题最多四个普通子题。历史截断时用每个已结任务至少 2,000 token 估计次数上限。出现 `FULL_RUNS_REQUIRED` 时改用完整快照核对。
- 单条后继链可通过 `continuations={parent: child, child: grandchild}` 预留，同时给出各阶段报价。每个后继须已录入同一根的目录，仍在 DEPENDENCY，依赖方向与前题预期结果一致。预留涵盖整条顺序路径，后继不会随父题自动派发。实际核销后在新快照中重新核对整条祖先链、有效证明、队列开通和服务端优先级。已完成的前题不再持有后继预留。未录入目录的后继只能离线估算。
- 当次首次批次中的任何请求在跟踪记录出现后，其排序轮次视为已使用。检查点没有方向键、分支、票据和传输秘密。未确认请求继续占用额度和并发位。仅对确认从未创建租约的命题传入 `denied=[claim]`。网络错误、超时、缺少票据或笼统的 DENIED 标签均不足以释放保留。跨基线恢复需要在旧运行历史中找到精确终态并核对根账，或明确确认未曾创建。不要把整个返回对象写入日志。
- 本地完整路径预算仅协调同一检查点的使用者。D1 仍在真实派发事务中检查可用余额、单题租约、最低后续额度和方向。另一独立控制器看不到这里预留的将来尝试。

## 离线测试

```sh
python3 -B -m unittest -v ops.check_root_budget
```

测试只使用合成元数据和临时本地检查点。没有网络、参考程序、形式验证、工作流或线上写入。
