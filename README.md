# 机制研究工作台

[在线工作台](https://mech-research-workbench.38bexosol7mxms5a.workers.dev) · [活跃目录](ops/research/FRONT.md) · [保留理由](ops/research/RELEVANCE.md) · [目录索引](control/index.json) · [来源](control/sources.json)

## 从空目录启动研究

当前多 Agent 自主研究目录已就绪。0 道命题是完整状态，无需先领取证明租约。研究建模 Agent 先固定外部对象、来源、参数化 Lean 世界和缺口，命题研究 Agent 再提出目标，敌对核验 Agent 追加独立样本。确定性程序在受保护环境重算后才生成正式目录。发现阶段的材料保存在独立工作区。

从干净的 `main` 执行以下命令。启动轮次及检查空目录无需在本机安装 Lean。

```sh
python3 -m pip install --require-hashes -r control/toolchain/requirements.txt
python3 -B ops/catalog.py --check
python3 -B ops/formation.py begin ../research-round
```

详见[三角色操作和两次冻结](ops/FORMATION.md)、[Lean 与机制探针](ops/PROBES.md)、[依赖锁](control/toolchain/README.md)。每轮每个根最多两题，所有根合计也最多两题。探索和零入选轮次均可留痕，均不产生新的证明任务或根预算。`KEEP` 由受保护的形成记录派生。

## 证明任务

GitHub 保存版本和证据，Cloudflare Worker 与 D1 绑定基线、任务、租约和结果。[调度说明](registry/activation.md) 记录前驱、根预算和依赖。求解方使用 `ops.submit.push(branch, folder, base, phase=...)` 建立提交分支。

- ADMIT 仅交冻结的 Model.lean 和 Admission.lean。
- 在当前基线取得准入后，PROVE、REFUTE 和 REPLAY 还须提交 Proof.lean。声明必须与[义务](control/obligations.json)完全匹配。
- 可附 proposal.json、audits.json、vectors.json。提案只登记待调查线索。模型、导入和证明完整性继续由控制端检查。

[证明验收](.github/workflows/verify.yml) 每阶段只有一个 BUILD 作业，执行一次 `lake build Solution`。组合题在同一构建内核验组合声明。Worker 在 GitHub 确认成功后登记当前版本的结果。历史证据见[归档说明](registry/ARCHIVE.md)。

## 回归和线上核对

[回归工作流](.github/workflows/regression.yml) 在 GitHub Actions 按 SHA-256 安装 Lean 4.37.0，执行全量测试和临时非空演练。工作流没有发布权限。浏览器核对使用 Node.js 22 与 Chrome。

```sh
node ops/check-ui.mjs --local-empty --all-evidence --preview
curl --fail --silent --show-error 'https://mech-research-workbench.38bexosol7mxms5a.workers.dev/api/state?archive=1' |
  python3 -B ops/check_archive.py --index control/index.json --baseline "$(git rev-parse HEAD)"
node ops/check-ui.mjs --all-evidence --preview
```

研究用的[有限状态支付下界](ops/research/DUAL.md)和可选的 `python3 -B control/diff.py` 投影检查不参与证明验收。
