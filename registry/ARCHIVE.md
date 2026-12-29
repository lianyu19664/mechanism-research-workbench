# GitHub 证据归档与恢复

本模块将已核销运行绑定到唯一 Git 提交。Worker 只读取 GitHub，然后把通过核对的结果登记在 D1 的 evidence_archives。写入这张表不会改变研究结论、预算、收据或候选提交。本次交付未部署。

## 接入

1. 在既有 registry/schema.sql 之后应用 archive-ack.sql。新增表和触发器均可重复安装。若已安装初版，再执行一次相同脚本以补上 `evidence_archives_binding_v2` 触发器。旧登记原样保留。
2. 将 archive-ack.mjs 与 registry/worker.mjs 一同打包。若使用单文件构建，将模块正文并入 Worker，去掉 makeArchiveAPI 声明前的 export，省略下面的 import。
3. 在 Worker 现有依赖初始化后装配处理函数。

```js
import {makeArchiveAPI} from './archive-ack.mjs'
const {archiveAck,archiveStatus} = makeArchiveAPI({
  gh,checkRun,sql,one,all,ok,json,hash,canonical,validateHex,RID,CHECKS
})
```

在 route 中已有的 `await controller(req,e)` **之后**加入这两行。使用原有的 POST JSON 接口鉴权。两个处理函数均不接受任意仓库、路径、票号或分支。

```js
if(p==='/api/archive-status')return archiveStatus(e,x)
if(p==='/api/archive-ack')return archiveAck(e,x)
```

两个接口的最小请求体均为 `{"run":"80001"}`，运行号采用不带前导零的十进制字符串。archive-status 返回运行号、题号、阶段、结论、结果号、候选提交、分支、当前提交、登记和有效标记。archive-ack 还接受 `result`、`candidate`、`commit` 和 `manifest_sha256`。前两项绑定结果号和候选提交，后两项分别为归档的 40 位小写 Git SHA 与 64 位小写清单原始字节 SHA-256。提供的预期值必须匹配。独立恢复时，Worker 可直接从固定仓库读取精确引用并核验。

## 恢复顺序

每次新会话先从有效结果取得运行号。逐个查询 archive-status，不能用最近 45 次运行推断完整结果集合。状态查询检查引用、登记和结果身份，不重读 ZIP。若 `active:false`，保留历史记录，停止面向读者的发布。

| 状态 | 控制端处理 |
|---|---|
| NEEDS_ACK | 分支存在且未登记。直接调用 archive-ack 核对原分支，不重建提交。适用于上次推送成功后中断 |
| PIN_MATCH | 分支指向已登记提交。用 pin.commit 构造长期证据链接。需重新核对字节时重复 archive-ack |
| DIVERGED | 当前分支指向其他提交。保留 pin，暂停该运行的归档发布，核对已经登记的对象 |
| PIN_REF_MISSING | 已有登记但找不到引用。先确认读取权限。若需恢复，只能恢复指向原 pin.commit 的引用，再次核验 |
| REF_NOT_FOUND | 当前请求未见分支且无登记。先确认仓库与读取权限。确实没有归档时，原有受限提交端可创建一次性分支。若创建发生冲突，重新读取状态 |
| 其他 HTTP 错误 | 保留已登记内容。传输失败或超时后重读状态，避免盲目重推 |

成功响应为 `{"status":"VERIFIED","branch":"submit/evidence-80001","pin":{...}}`。重复确认同一提交返回原登记时间。VERIFIED 仅表明归档完整性，结果是否仍然生效看 results.active。若结果日后失效，历史归档保留，archive-status 返回 `active:false`。面向读者展示时，链接指向 `/tree/<pin.commit>/evidence`，并只关联仍生效的结果。

如要枚举尚未登记的有效运行，控制端可以使用以下只读查询。

```sql
SELECT s.run,r.id AS result,r.verified_at
FROM results r JOIN subjects s ON s.id=r.task
LEFT JOIN evidence_archives a ON a.run=s.run
WHERE r.active=1 AND s.state='CERTIFIED' AND s.variant='NORMAL' AND a.run IS NULL
ORDER BY r.verified_at,s.run
```

## 核验范围

- 分支固定为 `refs/heads/submit/evidence-<run>`。归档提交须只有一个父提交且等于 subjects.head。该候选也须只有一个父提交且等于本次 subjects.baseline。使用本次历史基线即可，不依赖当前 main。两层根目录条目逐项匹配类型、模式与对象号，只能新增 evidence 子树。拒绝截断树、额外文件、符号链接及可执行文件。使用 [GitHub 精确引用](https://docs.github.com/en/rest/git/refs#get-a-reference)、[提交](https://docs.github.com/en/rest/git/commits#get-a-commit) 和 [树](https://docs.github.com/en/rest/git/trees#get-a-tree) 接口。
- 子树恰好包含 manifest.json 和 pack、diff、kernel、receipt 各一个 `<kind>-<run>.zip`。按约定的清单格式核对 run、task、candidate、d1、state、outcome、jobs、files。d1 核对 RESERVE、BOUND、PENDING、FINAL 四项事件、七个已消费角色与唯一结果。按事件写入顺序检查阶段、运行号、预绑定摘要、报告摘要、结果号和极性。files 以不含 .zip 的工件名为键，值含 id、size_in_bytes、digest。拒绝重复 JSON 键。清单上限 64 KiB，每份 ZIP 上限 8 MiB。逐件解码控制内存，超限停止登记。
- 首次确认依据登记服务的 checkRun、[首次运行的作业列表](https://docs.github.com/en/rest/actions/workflow-jobs#list-jobs-for-a-workflow-run-attempt) 与 [该次 Actions 工件清单](https://docs.github.com/en/rest/actions/artifacts#list-workflow-run-artifacts)。PREPARE、DIFF、KERNEL、SEAL 必须各有一个，均成功且对应同一运行和历史基线。再核对四组工件名称、编号、大小、SHA-256 及可用的运行关联。若首次确认时原始元数据已消失，不会只凭归档自述建立可信登记。GitHub 若仍保留完整元数据即能核对，即使下载链接已经过期。
- 从 [GitHub Blob](https://docs.github.com/en/rest/git/blobs#get-a-blob) 下载数据。每个对象都重算 Git blob 对象号，ZIP 的原始字节另算 SHA-256。保留原始清单及规范化 files 的两个 SHA-256。重验已登记归档时仍核对 D1、Git 对象和全部 ZIP，省去对已过保留期的 Actions 元数据的依赖。ZIP 只作为字节流核验，不解压、不执行。
- 首次核验在写入前后重读引用。使用 [D1 batch](https://developers.cloudflare.com/d1/worker-api/d1-database/#batch) 将条件插入与读取获胜记录放在同一事务。插入语句重新比较候选、结果、活跃状态、事件和七份收据，验证期间的变更会阻止首次登记。若同时验证不同版本，仅首份登记生效，后续请求返回 ARCHIVE_DIVERGED。数据库触发器阻断 UPDATE、DELETE 和替换操作。GitHub 引用与 D1 无跨服务原子事务。若写入之后发现引用变化，返回 ARCHIVE_REF_MOVED_AFTER_PIN 并保留刚登记的提交，下一会话按 DIVERGED 或 PIN_REF_MISSING 恢复。归档登记无法阻止远端分支日后被删除，长期保存仍依赖 GitHub 上的对象可用性。

## 控制端恢复

将 `evidence_retry.py` 与 `action_routes.py` 放在同一目录。传入既有控制端的 `control(action, body) -> (status, decoded_object)`。每次调用 `sweep` 处理一份完整公开快照，不会自行轮询、休眠、创建分支或派发工作流。只会请求已鉴权的 archive-status 与 archive-ack。每个运行在一次检查中至多提交一次确认。

```python
import sqlite3
from contextlib import closing
from evidence_retry import EvidenceRetry

with closing(sqlite3.connect(journal_path)) as db:
    recovery = EvidenceRetry(db, control)
    report = recovery.sweep(public_snapshot, briefs=filtered_briefs, expected=push_receipts)
```

- `journal_path` 为控制端单独保留的 SQLite 文件。重启复用原文件。它只保存公开运行身份、已核对的提交与摘要、重试状态和快照时间。不会记录访问凭证、票号、步骤日志、原始响应、归档内容或完整工件。各控制端进程使用独立连接。
- `public_snapshot` 必须包含 `asof`、`runs` 与完整的活跃 `proofs`。每个活跃结果需要 run、id、claim 和 polarity。旧版精简样例 public-runs.json 仅保留 proof 的 run，可用于诊断分流，无法确认归档。只按运行号匹配，拒绝重复结果号、同一运行改题、阶段回退或更旧的快照。已超出 45 条窗口的活跃结果可以凭完整 proof 恢复。没有运行号的记录只计入 unbound。
- 可选的 `push_receipts` 为对象列表，每个对象包含 run、result、candidate、commit、manifest_sha256。提交端取得预期值时即可调用 `recovery.expect(receipt)` 持久化，供后续会话核对。未提供回执时，第一次读到确定引用后先写入本地 SQLite，再提交确认。响应丢失时下次先查状态，避免重复登记。成功后再读一次状态，确认相同提交和完整 pin 仍然有效，才返回 ARCHIVED。
- 可选的 `filtered_briefs` 为 Worker 的精简终态列表，每项保留 run、claim、phase、variant、state、code、attempt、jobs，成功运行可附 head。也可以对已经核对仓库和身份的工作流数据调用 `attempt_brief(public_run, workflow, jobs_listing)` 取得同形对象。传入首次尝试的完整作业列表。工作流的 `run_attempt` 固定为 1，登记服务的 `attempt` 可以是 1 或 2。
- 负控仅接受 ST 的 REFUTE，精确的失败作业与步骤还须配合全部上游成功、下游跳过。SORRY 对应 KERNEL 的 Check candidate grammar，TAMPER 对应 PREPARE 的 Check immutable tree，STALE 对应 SEAL 的 Request one-time promotion。首次缺少作业证据时返回 AWAIT_FAILED_JOBS，确认后将 EXPECTED_FAILURE 作为本地检查点保留。随后收到相互矛盾的作业记录时清除该检查点，等待重新核对。失败运行不会进入归档确认，也不能由此开放正式闸门。

| 返回状态 | 下一步 |
|---|---|
| IN_FLIGHT、AWAIT_PUBLIC_RUN、WINDOW_GAP | 等待正常控制端带来更新的公开快照。已离开最近运行窗口的任务需要从已绑定的记录另查，禁止只按题号推断 |
| NO_ACTIVE_PROOF、INACTIVE | 不发布，保留既有 pin |
| AWAIT_ARCHIVE | 当前未见归档分支。沿用原有提交端，先核实读取权限和分支状态 |
| TRANSPORT、DEFERRED、暂缺原始工件 | 以 due 的 Unix 秒时间为准。默认从 15 秒开始指数退避，最长 300 秒。无内部定时器 |
| RETRY_LIMIT、ACK_HELD | 默认连续 6 次临时故障后暂停再次确认。明确拒绝会立即暂停。仍可查询已成功登记的结果。问题消除后调用 `recovery.resume(run)`，只清除暂停状态，不清除预期提交或已保存的 pin |
| ARCHIVE_DIVERGED、DIVERGED、PIN_REF_MISSING、其他身份冲突 | 暂停发布并核查原始对象，不能用另一个提交覆盖登记 |
| ARCHIVED | 当前快照中的活跃结果与登记一致。向读者返回结果号和不可变提交链接 |

## 离线验证

```sh
node --check archive-ack.mjs
node --test --test-reporter=spec archive-ack.test.mjs
python3 -B -m unittest check_routes check_evidence
```

测试使用 Node.js 22 的内存 SQLite 和 Python 3.11 的临时 SQLite 文件。测试中的 Git 对象、运行、七个角色、工件字节及记录均为人工构造。未读取生产凭证、私有日志或真实 ZIP。61 项 Node 测试包括原始 registry/schema.sql 的兼容性检查，以及由 Python 直接消费合成 Worker 响应。若缺少原始建表脚本或 Python 模块，相应集成测试会标记为跳过。34 项 Python 测试覆盖诊断分流、事件重放、重启、超时、视窗缺口和负控作业核对。通过这些测试仍需在正式接入时核对部署环境、已有清单格式和实际 API 返回值。
