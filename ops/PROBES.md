# Lean 声明与机制证伪

[形成入口](FORMATION.md) 使用 `ops/probes.py`。下列命令分别执行纯语法检查和原生诊断。第二条需要仓库锁定的 Lean 4.37.0。GitHub Actions [回归工作流](../.github/workflows/regression.yml) 会安装并校验工具链，直接运行全部实测。

```sh
python3 -B ops/probes.py ops/fixtures/probes/SignalControl.lean
python3 -B ops/probes.py ops/fixtures/probes/SignalControl.lean --target SignalControl.P1
```

信号夹具是负对照。原生诊断会报告策略读取了缺乏事前观测来源的字段，前提把该字段与结果联合约束，对照又被压缩为固定行动。返回非零表示该目标被淘汰。单独调用原生诊断不能产生目录准入记录。

## 检查对象

候选只允许锁定导入、命名空间、纯定义与缩写。控制端在写入临时模型前先扫描危险命令，再用固定的 Lean 解析器验证每个声明。编译模型时不导入控制器。临时工程中的受信检查模块读取 `Lean.Environment` 和 `ConstantInfo`，从 Prop 定义体遍历 `Expr`，保留量词顺序、策略参数与依赖、引用闭包、`Lean.collectAxioms` 的实际结果、自然数减法和除法守卫。信息流判断限于能从结构中确认的读操作，不能替代对现实信息来源的调查。

每个方向都用 40000 心跳，在固定导入下尝试 `decide`、`simp` 和 `omega`。控制端只认经内核检查的成功证明。预期方向已解决时转为引理，反向成立时淘汰。还会展开局部定义，在相同外层量词下分别尝试合取分支，防止初等需求搭载无关难题。未命中只说明这次短搜未解。

## 完整机制重演

首批受信执行器是 `queue-v1` 和 `queue-refusal-v1`，用于验证有限容量队列中的两种相反策略。可复现的建模输入见 [world_fixture](check_replay.py)，完整研究数据见 [research](check_formation.py)。测试定义与线上活跃目录互相独立。不同领域需要在可信基线上增加独立参考实现和对应的 Lean 公式核对，未知实现直接拒绝。草稿不能提供可执行脚本。

每个公开点为 `[容量, 初始占用, 到达量列表]`。执行器在每步选择尽量接纳或全部拒绝，轨迹含初态。控制端核对模型是否实现相同轨迹，核对峰值和可行动作，并记录首次状态分歧。默认目标形如

```lean
∀ (cap seed : Nat) (xs : List Nat), legal cap seed xs →
  good cap seed xs (trace cap seed xs false)
```

控制端用定义相等核对目标、前提、终点、准入和否定。合法点须覆盖容量以下、等于容量和超出容量的情况，至少有两个不同峰值。REFUTE 对全称命题只需一个合法反例。设置 `strategies` 为 2 时目标先量化 `∃ a : Fin 2`，否定须对每个策略分别找到合法失败点。有限测试无法证明全域正确。

可选 `margin` 对应参数化 `goodWithin`，按正负 1 和上下 5% 向上取整后重新演化，若方向失效或原有覆盖缩小就淘汰。协议容量使用相同到达流核对触顶前后的峰值变化，候选无权将自选常数标成协议参数。保留样本使用独立盐、轮次冻结摘要和公开生成器动态产生，只公开承诺与样本数。正式重算缺盐即失败。测试盐只允许显式标注的本地测试路径。

形成期的轨迹核对只服务于研究筛选。证明验收仍由单个 BUILD 作业执行一次 `lake build Solution`。
