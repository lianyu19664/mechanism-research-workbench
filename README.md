# 交易机制研究工作台

[在线工作台](https://mech-research-workbench.38bexosol7mxms5a.workers.dev) · [实时状态](https://mech-research-workbench.38bexosol7mxms5a.workers.dev/api/state) · [活跃目录](ops/research/FRONT.md) · [准入依据](ops/research/RELEVANCE.md) · [哥德巴赫研究台对标](ops/research/GOLDBACH.md)

工作台从公开交易规则出发，在相同输入上回放两套机制，找出首次分歧，生成 Lean 4 命题、子问题和可检验的合成关系。GitHub 保存输入、正式目录与构建证据，Cloudflare Worker 和 D1 展示研究进度、预算及裁决。

## 查看选题池

本地用 Python 3.11、Git 和项目已有的依赖。Lean 只在 GitHub Actions 上运行。

```sh
python3 -m pip install --require-hashes -r control/toolchain/requirements.txt
python3 -B ops/catalog.py --check
python3 -B ops/formation.py pool
python3 -B ops/formation.py pool --direction 交易所收益
```

[规则记录](ops/research/markets.json)覆盖加密期权手续费、订单簿即时成交、传统期权价差、做市激励。可用 `--source 文件.json` 加载新的公开规则记录，用 `--direction` 匹配来源、机制或关键词。按[三角色与两次冻结](ops/FORMATION.md)形成草稿。预览不会推送代码或领取租约。

## 无人值守发布

从干净的主干执行。发布者须为仓库所有者，已为 Git 配置 SSH，并通过 GitHub CLI 认证。下列命令会向 GitHub 推送、触发 Actions 并写入生产 D1。

```sh
python3 -B ops/submit.py explore
```

默认一轮一题。可指定 `--rounds N`、`--direction` 或 `--source`。每轮重新读取正式目录和 D1 预算，跳过已冻结的命题及无法分配资源的根。候选用尽时正常退出。发布失败时保留接收过的运行号并停下，避免重复派单。

1. 在独立仓库按角色提交，上传草稿分支。受保护的 [formation](.github/workflows/formation.yml) 重算探针，通过 OIDC 登记未来树。
2. 在发布副本应用工件，核对树和目录，快进主干。将准入见证放在单独的提交分支。
3. [activate](.github/workflows/activate.yml) 用 OIDC 安装该版本并派发 ADMIT。Worker 等 GitHub 确认 [BUILD](.github/workflows/verify.yml) 成功后写入 D1。启动器再核对当前基线、候选提交及在线准入记录。详见[发布约定](registry/activation.md)。

## 如何读结论

ADMIT 只检查准入义务。组合题先验 `子题一 → 子题二 → 原目标`，子题仍待证明。正式求解通过 `ops.submit.push(branch, folder, base, phase=...)` 建立提交分支。ADMIT 提交冻结的 Model.lean 和 Admission.lean。PROVE、REFUTE 和 REPLAY 还须附 Proof.lean。组合题可只交全部叶子及其余非结论义务，由控制器在同一次构建中合成原目标。所有目标以[冻结义务](control/obligations.json)为准。

[探针](ops/PROBES.md)提供有限样本与结构证据。正式证明由 Lean 4.37.0 的一个 BUILD 执行一次 `lake build Solution`，并检查每个目标实际依赖的公理。[依赖锁](control/toolchain/README.md)控制 Mathlib 和 Batteries。历史结果见[归档说明](registry/ARCHIVE.md)。

## 核对

[回归工作流](.github/workflows/regression.yml) 在隔离仓库测试真实 Lean 和内存数据库，不授予发布权限。浏览器核对使用 Node.js 22 与 Chrome。

```sh
curl --fail --silent --show-error 'https://mech-research-workbench.38bexosol7mxms5a.workers.dev/api/state' |
  python3 -B ops/check_archive.py --index control/index.json --baseline "$(git rev-parse HEAD)"
node ops/check-ui.mjs --all-evidence --preview
```
