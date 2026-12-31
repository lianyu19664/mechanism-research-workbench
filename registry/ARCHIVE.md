# GitHub 证据归档与恢复

新验收由一个 `BUILD` 作业执行 `lake build`。GitHub Actions 上传 `build-<run>`，保存候选输入、生成的 Lean 项目、编译日志以及核销信息。登记服务通过 D1 结果中的 `kernel.mode` 区分新旧记录。`lake-build` 记录只要求一个作业、一个工件和成功的编译结果，不要求差分测试或审核角色。旧结果保留原先的四个工件和七份收据，按其归档时的格式读取。

## 归档格式

仓库分支为 `submit/evidence-<run>`。归档提交的唯一父提交是该次候选，候选的唯一父提交是运行基线。提交只新增 `evidence/`，其中包含以下文件。

- `manifest.json` 记录 `run`、`task`、`candidate`、`state`、`outcome`、`jobs`、`files`、`d1`。运行号采用十进制字符串，已核销状态为 `CERTIFIED`，成功的作业状态为 `ALL_GREEN`。
- `build-<run>.zip` 保存从 Actions 下载的原始字节。不要重新压缩。清单中的 `files` 以无扩展名的工件名称为键，值包含 `id`、`size_in_bytes` 和 `digest`。

`d1.events` 保存 `RESERVE`、`BOUND`、`PENDING`、`FINAL` 四条登记事件，字段为 `kind`、`detail`、`ts`。`PENDING.report` 对应编译日志摘要。`d1.results` 记录唯一结果的 `id`、`polarity`、`scope` 和 `active`。新清单可以省略 `d1.roles`，兼容空数组。旧清单仍需包含已有的角色记录，工件为 `pack`、`diff`、`kernel`、`receipt` 各一个。

## 登记与恢复

[archive-ack.mjs](archive-ack.mjs) 已集成到 Worker。数据库初始化与升级使用 [archives.sql](archives.sql) 和相应的 [迁移脚本](migrations)。控制端通过认证后调用以下两个接口。

1. 向 `/api/archive-status` 发送 `POST` 请求，正文如 `{"run":"80001"}`。该接口只查看分支和既有登记。
2. 当状态为 `NEEDS_ACK` 时，向 `/api/archive-ack` 发送相同请求。已知预期值时，可同时提交 `result`、`candidate`、`commit`、`manifest_sha256`。返回 `VERIFIED` 后使用 `pin.commit` 构造永久链接。

首次登记要核对 Actions 的运行、作业和工件元数据，并匹配 Git 中的文件与摘要。清单最大 64 KiB，每份 ZIP 最大 8 MiB。Worker 只校验字节，不解包运行。登记完成后，重复确认沿用原有提交和时间，已过期的 Actions 工件不影响既有归档。归档是否完整与结果是否仍然生效分别由 `pin` 和 `active` 标识。

`PIN_MATCH` 表示分支仍指向已登记提交。`REF_NOT_FOUND` 表示尚未读到分支且没有登记。`DIVERGED` 和 `PIN_REF_MISSING` 分别表示分支已改变或丢失，此时保留已登记提交，以其为准恢复引用。控制端可用 [evidence_retry.py](../ops/evidence_retry.py) 根据公开快照重试登记。

## 公开核对

读取 `/api/state?archive=1` 的完整响应后，在仓库根目录运行以下命令。

```sh
python3 -B ops/check_archive.py snapshot.json
```

检查器会区分单内核和历史结果。单内核记录使用 `environment` 关联准入与终局，用 `log` 标识编译日志。历史记录继续使用 `core_hash` 和原有收据。页面的反例列表同时展示新旧证伪结果，回归列表仅展示实际发生过的回放。
