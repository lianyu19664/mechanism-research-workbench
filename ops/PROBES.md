# 冻结前的两级证伪

只在本机或 CI 的可信研究草稿中运行。候选提交无权上传探针或选择依赖。调用方式如下，`MODEL`、`CARD`、`EDITION` 分别指向三份草稿。

```sh
python3 -B ops/probes.py "$MODEL"
python3 -B ops/probes.py "$MODEL" --card "$CARD" --edition "$EDITION"
python3 -B ops/probes.py "$MODEL" --card "$CARD" --edition "$EDITION" --require-lean
python3 -B ops/check_probes.py
```

第一行单独报告静态诊断。第二行与题卡筛选调用同一函数。在缺少工具链时保留 `static-only` 标记。第三行要求 Lean 可用，缺少工具链时返回失败。若工具链存在但构建、导入或诊断失败，任何模式均报错。把第二级的 `output` 与题卡逐项对照，核实展开后的量词、实例、强制转换和减法类型。

## 第一级

题卡格式见 [formation.json](research/templates/formation.json) 中的 `probes`。有限模型由作者对同一命题取整数切片，并在题卡中说明切片及规则输出如何映射到目标。脚本不会从 Lean 代码自动推导这层对应关系。以下各项均为 `finite` 的必填字段。

- `domains` 给出每个输入及规则输出的有限整数值。最多 16 个变量，每个变量最多 256 个不同值，笛卡尔积至多 100000 项。
- `assumptions` 保存带名称的约束。用 `drop` 指定要删除的核心关系，`replace` 指定可换值的规则输出变量。将同一输入下的合法点与仅改变输出的反例配对，其余假设均需成立。
- `claim` 描述该切片上检验的原判断。PROVE 要求所有合法点满足判断。REFUTE 选择拟作为反例的参数族，逐一检查能否违反判断。若找到不满足预定方向的点，返回 `refuted`，该标记只否决这项切片或所选反例构造。本地数值脚本无权核销父题。
- `boundary` 是有符号整数，如 `x - 3`。保留其他约束后，网格必须覆盖负、零、正三组。报告优先给出合法且最近的点，并用 `feasible` 标明是否满足核心关系。
- `observe` 给出需要区分的整数观察量，要求至少出现两个不同的合法结果。

表达式允许整数、变量、括号、`+`、`-`、`*`、`//`、`%`、整数比较、`not`、`and`、`or` 和条件表达式。除法和取余要求正分母，除法向下取整。自然数截断需要显式写为 `a-b if a>=b else 0`。不执行字符串代码或用户函数。优先查看 `counterexample`、`original` 和 `sensitivity`。空网格、见证退化和未找到敏感性反例的候选均不能自动晋级。

## 第二级

`target` 和 `premise` 是模型内不同的闭合 Prop 名称。前者为原始命题，后者应陈述全部前提的联合可达性或其他已设计的准入见证。前提探针尝试证明其否定。若只给了一个指定实例，否定仅击破该实例，不足以排除其他实例。PROVE 尝试否定目标，REFUTE 尝试证明原目标。可在 `inspect` 数组补充至多 12 个要展开的定义名。题卡不能传入 Lean 命令或证明脚本。

临时工程复用冻结环境和锁定的源码，必要时调用 Mathlib 缓存。CI 可设 `RUNNER_TEMP` 缓存源码和 Mathlib 依赖。每次运行只执行一次 `lake build Solution`，将 `#check`、`#print`、`pp.all` 以及两个各限 40000 heartbeats 的小探针放在同一个临时模块中。使用 `#version` 核对编译器版本。每项探针尝试展开后的 `decide`、简化及整数算术。对全称声明附加 0 和 1 的小实例。探针报告 `UNKNOWN` 表示短搜索未命中，`pass` 仅表示该草稿通过预筛。最终证明仍由正式任务完成。

## 静态提示与负对照

`CHECK_NONCOMPUTABLE` 提醒作者复核整数及列表等离散定义的计算能力。`NAT_SUBTRACTION` 与 `DIVISION_GUARD` 提醒作者核对截断和分母。分析只检查声明附近可见的类型与保护条件，无法识别所有作用域、函数别名及隐含约束，存在漏报和误报。

[SignalControl.lean](fixtures/probes/SignalControl.lean) 仅作为测试夹具。P1 的布尔正确率预言机仍应被排除出独立研究题。损益函数改为可执行的整数折叠，用 `by decide` 和 `#eval` 覆盖幅度上界为 6、8、9 的三组数值。Lean 的 `decide` 依靠归约，`#eval` 需要可执行实现，两者应分别实测。
