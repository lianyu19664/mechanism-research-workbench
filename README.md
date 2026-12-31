# 机制研究工作台

[在线工作台](https://mech-research-workbench.38bexosol7mxms5a.workers.dev) · [活跃目录](ops/research/FRONT.md) · [保留理由](ops/research/RELEVANCE.md) · [目录索引](control/index.json) · [来源](control/sources.json)

## 形成问题

从 [题卡模板](ops/research/templates/formation.json) 和 [操作说明](ops/FORMATION.md) 开始。把原句、可观测的操作解释、正式问题分别记录。先确定量词、控制权、合法行动、终点和省略的条件。外部胜率、脱离规则仍成立的算术和经验假设不能直接进入独立求证。

[两级预筛](ops/PROBES.md) 先枚举有限边界，核对非退化实例、等号及删掉核心规则的反例。随后在锁定 Lean 环境展开定义并短搜矛盾和相反目标。无工具链时可以先看静态结果。新题正式冻结需要通过第二级。依赖选择见 [Mathlib 与 Batteries](control/toolchain/README.md)。

零命题是合法就绪状态。首次立项按需新建输入目录。每轮同一父想法最多两项，跨全部父想法合计最多两项进入一分钟人工复核。只有通过[独立人类签收](ops/FORMATION.md#唯一的人类决策)的题面才能登记 KEEP。研究者确认结论将改变的外部系统、决策和具体行为。工作台只使用签收公钥，不持有签名私钥。

下面的命令可从空目录开始运行。预筛的证据必须由当前模型生成并写入题卡。缺失或被修改的签收会阻止冻结。

```sh
python3 -m pip install --require-hashes -r control/toolchain/requirements.txt
python3 -B ops/formation.py --require-lean --show-lean
python3 -B ops/catalog.py --print-digests
python3 -B ops/catalog.py
python3 -B ops/catalog.py --check
```

目录生成器同时更新两个研究索引、正式题面、绑定与路线。工作台初始无任务，空目录不需要 Lean 安装或签收公钥，也不生成任务、预算或文件固定记录。

## 提交与验收

[调度说明](registry/activation.md) 记录根预算、队列及依赖。GitHub 保存主分支和候选提交，Cloudflare Worker 与 D1 绑定基线、任务、租约和结果。使用 `ops.submit.push(branch, folder, base, phase=...)` 建立新的 submit 分支。

- ADMIT 只交冻结的 Model.lean 和 Admission.lean，禁止携带 Proof.lean。
- 当前基线的准入生效后，PROVE、REFUTE 和 REPLAY 才接受并要求 Proof.lean。提交声明必须与 [义务](control/obligations.json) 完全匹配。
- 可选附件为 proposal.json、audits.json、vectors.json。提案分数只能登记线索。候选不能更改模型、导入模块或使用证明占位符。

[验收工作流](.github/workflows/verify.yml) 每阶段只运行一个 BUILD 作业，使用锁定 Lean 执行一次 `lake build Solution`。组合题在同一构建中检查组合声明。Worker 在 GitHub 确认成功后登记当前版本的结果。[证据格式](registry/ARCHIVE.md) 也说明了历史数据的读取方法。

## 核对线上目录

```sh
curl --fail --silent --show-error 'https://mech-research-workbench.38bexosol7mxms5a.workers.dev/api/state?archive=1' |
  python3 -B ops/check_archive.py --index control/index.json --baseline "$(git rev-parse HEAD)"
node ops/check-ui.mjs --all-evidence --preview
```

第二项使用 Node.js 22 和 Chrome。研究用的 [有限状态支付下界](ops/research/DUAL.md) 及可选的 `python3 -B control/diff.py` 投影检查不参与验收。
