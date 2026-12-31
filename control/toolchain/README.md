# Lean 单次构建与依赖缓存

GitHub Actions 安装 `lean-toolchain` 指定的工具链，复用 `$RUNNER_TEMP/lean-cache` 中已校验的发布包。每次验收生成一个新的 Lake 工程，执行一次 `lake build Solution`。准入阶段编译 `Admission.lean` 的声明，求解阶段同时编译 `Proof.lean` 的声明。组合题保留组合目标。编译输入中出现 `sorry`、`sorryAx` 或 `admit` 占位符时拒收，合法定理名 `Task.admit` 可以正常声明和引用。普通风格告警不影响构建。

## 为新题选择环境

在 `control/editions/<题号>.json` 顶层选 `mathlib` 或 `batteries`，用 `lean_imports` 列出实际需要的完整模块名。例如研究有限分布与凸函数时可以使用以下片段。

```json
{
  "lean_profile": "mathlib",
  "lean_imports": [
    "Mathlib.Basic.Real.Basic",
    "Mathlib.Data.Rat.Defs",
    "Mathlib.Algebra.BigOperators.Group.Finset.Basic",
    "Mathlib.Order.CompleteLattice.Basic",
    "Mathlib.Analysis.Convex.Function",
    "Mathlib.Probability.ProbabilityMassFunction.Basic",
    "Batteries.Data.Nat.Lemmas"
  ]
}
```

`mathlib` 已锁定 Batteries 传递依赖，可以同时选择两者的标准模块。只需 Batteries 时可用 `{"lean_profile":"batteries","lean_imports":["Batteries.Data.Nat.Lemmas"]}`。清单限 1 至 64 项，每项不超过 256 个字符。按点分段匹配锁文件内的 `prefixes`。不接受通配符、顶层全量导入、重复项或未配置的前缀。构建前会在解包后的锁定源码中核对模块文件。

旧选项 `mathlib-nat` 固定导入 `Mathlib.Data.Nat.Init`，`batteries-nat` 固定导入 `Batteries.Data.Nat.Lemmas`。这两项保持原有环境摘要，不附加 `lean_imports`。两个字段都省略时不下载外部包。

控制端按原样保留 `Frozen.lean`，在生成的 `JudgeImports.lean` 中导入冻结模型和选定模块。模型自身要使用某个模块时，在文件开头按行写出 `import`。这里只允许 `Init` 和本题清单中的确切模块。候选证明沿用冻结声明，不能增加导入。具体模块及其顺序计入环境摘要，变更清单需要重新冻结题面。

运行 `python3 -B control/tests/test_lean_deps.py` 可离线检查允许的前缀、拒绝路径、精确导入和锁定结果。

## 增加模块或依赖

在 [lean-packages.json](lean-packages.json) 的 `profiles` 下配置 `roots` 列出直接依赖的 Lake 包名。固定配置使用 `imports` 列出精确模块名，可选配置使用 `prefixes` 限定允许选择的模块范围。两者互斥。若扩展到其他包，还需在 `lean_deps.py` 登记模块名与源码目录的对应关系，并在 `packages` 下登记与当前 Lean 版本兼容的 GitHub 源码包及其传递依赖。

- `url` 和 `rev` 指定 GitHub 仓库及 40 位提交号。
- `scope`、`configFile` 对应上游配置。`requires` 列出上游清单中 `inherited` 为 `false` 的包名。
- `sha256` 是 `https://codeload.github.com/<组织>/<仓库>/tar.gz/<rev>` 的压缩包摘要。
- `tree` 是去掉归档顶层目录后，各普通文件的相对路径到文件 SHA-256 的映射经 `control/common.py` 的 `h` 计算的摘要。

`ops/catalog.py` 将新题选定的依赖环境摘要写入 `lean_lock`。已登记的题号保留原有配置。

## 缓存与构建记录

Actions 可缓存 `$RUNNER_TEMP/lean-deps`。其中 `sources` 保存按 SHA-256 命名的源码压缩包，`mathlib` 保存 Mathlib 缓存。控制端在 `lake-manifest.json` 固定提交，并通过 Lake 的 `.lake/package-overrides.json` 使用版本一致的本地源码。导入 Mathlib 时先运行 `lake exe cache get` 拉取所选模块及其依赖。缓存服务不可用时仍会尝试源码构建。候选证明及其编译产物不跨任务缓存。

`stage/cert/` 保存生成的工程输入，`stage/build.out` 保存 Lake 输出，`stage/kernel.json` 记录目标、环境、输入与日志摘要。
