# 工作台约定

- 现行入口为 [README](README.md)、[命题形成](ops/FORMATION.md)、[机制探针](ops/PROBES.md) 和 [发布](registry/activation.md)。忽略废弃设计及历史归档。不得改动仓外备份。
- 保持研究建模、命题研究、敌对核验三个权限域。先冻结来源、机制与缺口，再按受保护的重算结果冻结目录。核心程序为 `ops/formation.py`、`ops/probes.py` 和 `ops/catalog.py`。
- 用 `python3 -B ops/formation.py pool` 查看候选，用 `python3 -B ops/catalog.py --check` 核对目录。仅在获授权的生产轮次运行 `python3 -B ops/submit.py explore`。
- Lean 4.37.0 和受控的 Mathlib、Batteries 仅在 GitHub Actions 编译。每个正式任务只有一个 BUILD。禁止占位证明、额外公理与元编程绕过。ADMIT 与 PROVE、REFUTE、REPLAY 分离。
- GitHub 主干只允许快进。Cloudflare Worker 与 D1 记录真实进度，不写测试数据、不删生产表。密钥留在工作区外，避免将敏感字串写入仓库、参数或日志。
- 不增设人工逐题审批、主观评分、第二内核、自定义形式语言或额外存储。新增检查要有可复现的故障依据。
