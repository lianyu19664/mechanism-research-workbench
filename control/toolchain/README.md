# Lean 单次构建与依赖缓存

GitHub Actions 安装 `lean-toolchain` 指定的工具链，复用 `$RUNNER_TEMP/lean-cache` 中已校验的发布包。每次验收生成一个新的 Lake 工程，执行一次 `lake build Solution`。准入阶段编译 `Admission.lean` 的声明，求解阶段同时编译 `Proof.lean` 的声明。组合题保留组合目标。编译输入中出现 `sorry`、`sorryAx` 或 `admit` 占位符时拒收，合法定理名 `Task.admit` 可以正常声明和引用。普通风格告警不影响构建。

## 为新题选择环境

在 `control/editions/<题号>.json` 顶层指定 `"lean_profile": "mathlib-nat"`，可使用 `Mathlib.Data.Nat.Init`。选择 `batteries-nat` 可单独使用 `Batteries.Data.Nat.Lemmas`。省略该字段时不下载外部包。

控制端按原样保留 `Frozen.lean`，在生成的 `JudgeImports.lean` 中导入冻结模型和选定模块。新模型自身也能在文件开头逐行导入该配置允许的模块。候选证明只需填写冻结声明及其证明体。

## 增加模块或依赖

在 [lean-packages.json](lean-packages.json) 的 `profiles` 下新增配置。`roots` 列出直接依赖的 Lake 包名，`imports` 按顺序列出精确模块名。对新包及其传递依赖，在 `packages` 下登记与当前 Lean 版本兼容的 GitHub 源码包。

- `url` 和 `rev` 指定 GitHub 仓库及 40 位提交号。
- `scope`、`configFile` 对应上游配置。`requires` 列出上游清单中 `inherited` 为 `false` 的包名。
- `sha256` 是 `https://codeload.github.com/<组织>/<仓库>/tar.gz/<rev>` 的压缩包摘要。
- `tree` 是去掉归档顶层目录后，各普通文件的相对路径到文件 SHA-256 的映射经 `control/common.py` 的 `h` 计算的摘要。

`ops/catalog.py` 将新题选定的依赖环境摘要写入 `lean_lock`。已登记的题号保留原有配置。

## 缓存与构建记录

Actions 可缓存 `$RUNNER_TEMP/lean-deps`。其中 `sources` 保存按 SHA-256 命名的源码压缩包，`mathlib` 保存 Mathlib 缓存。控制端在 `lake-manifest.json` 固定提交，并通过 Lake 的 `.lake/package-overrides.json` 使用版本一致的本地源码。导入 Mathlib 时先运行 `lake exe cache get` 拉取所选模块及其依赖。缓存服务不可用时仍会尝试源码构建。候选证明及其编译产物不跨任务缓存。

`stage/cert/` 保存生成的工程输入，`stage/build.out` 保存 Lake 输出，`stage/kernel.json` 记录目标、环境、输入与日志摘要。
