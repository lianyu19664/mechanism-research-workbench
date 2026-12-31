# 新题冻结前的命题形成与预筛

把 [题卡模板](research/templates/formation.json) 复制到 `ops/research/cards/<ID>.formation.json`。按全局轮次一次准备各父想法的所有候选。空目录首次立项时创建所需的子目录。新模型、题面、声明义务和可选组合计划分别放进 `control/models`、`control/editions`、`control/obligations.json` 和 `control/plans`。这些文件准备好即可开始筛选，暂时无需证明稿。

```sh
python3 -B ops/formation.py
python3 -B ops/check_formation.py
```

## 在生成 Lean 前固定原意

`intent` 分别保存原句、操作性解释和收窄的正式问句。正式问句应与 edition 的 `question` 完全相同。`dimensions` 按对象、规则、控制权、可用信息、资源、时间、对照和终点填写。对原问增加的假设、去掉的状态或改变的期限写进 `changes`。在 `scope` 写明外部依赖、未建模条件和无法推出的结论。`impact` 指明命题成功或失败会影响哪项选择。

`kind` 可取 STRUCTURAL、EMPIRICAL 或 TOY。经验判断留给数据研究，玩具题停止独立投入。结构题需说明支付或限制的内生来源，`mechanism.source` 取 PAYOFF 或 CONSTRAINT。`anchor` 必须属于题面来源，`action_source` 给出允许行为的具体出处，在 edition 的 `domain.legal_actions` 列全动作。至少保留两个不同选择，包括允许的不操作。独立读者核对后，将题卡与盲译的动作集合、终点、量词与单位逐项对齐。

`contract.polarity` 为 DIRECT 时，证明目标意味着对原问回答 YES，反驳意味着 NO。目标是原问的否定时填写 NEGATED，答案反转。`answer` 表示求解成功后对原问的预期回答。程序核对这一映射以及 `Task.prove` 或 `Task.refute` 的声明类型。

根题的 `edge.kind` 为 ROOT。子题需指明 `edge.parent`，edition 中的 `relation` 必须等于题卡的 `edge.kind`。若父目标为 P、子目标为 L，NECESSARY、SUFFICIENT、EQUIVALENT 分别要求 `edge.bridge` 指向本题 `admit` 中声明类型恰为 `P → L`、`L → P`、`P ↔ L` 的义务。这里 P 和 L 使用完整 Lean 名称，两个定义均须能在冻结模型中引用。预筛核对方向，正式准入时仍须在 Lean 中证明。仅有路线关系时填 ROUTE_ONLY 并写明 `limit`，禁止据此回传父结论。组合计划继续使用已有组合检查。

## 区分领域机制和通用算术

`external_oracle`、`generic_after_replacement` 或 `assumes_result` 有一项为真即失去 KEEP 资格。外生胜率、预测误差上界与上一轮 P1 型标签正确率筛选，即使满分也最多作为辅助引理。程序同时检查常见语言标记、目标与指定 Lean 规则的静态引用、有限模型的删除反例。换名、间接等价、信息泄漏等仍需由独立审读识别。

`mechanism.lean` 是作用于目标的具体规则标识符，同时放进 `probes.inspect`。`relation` 和 `output` 分别对应有限模型中应删的核心关系和可替换的输出变量。`mapping` 说明实际 Lean 规则、有限表达式、输入范围与计量单位之间的联系。

模板的有限部分仅展示语法。保留输入 x，移除约束 y 的预留规则，仅修改 y，要求原先成立的性质失败。打破规则后仍找不到反例时最多合并为辅助结果。把候选结论原样填作规则会被拒绝。整数网格需在比较边界两侧及等号处取值，合法点的观测结果至少有两个不同值。REFUTE 的网格表达所选反例族，`claim` 仍表示未取反的目标。即使反例族中每个点都违反目标，也不能把结论推广成全域逐点失败。

## 先查标准库，再作两次独立阅读

查找 Mathlib、Lean 核心和 Batteries 的标准对象，在 `definitions.lookup` 中列明候选名称和核对结果。`reuse` 取 CORE、MATHLIB 或 BATTERIES，后两者需与实际依赖配置匹配。可直接复用的定义不得另行改写。用 `custom_reason` 解释必要的领域定义。

将 [定义审读模板](research/templates/definitions.md) 和 [盲回译模板](research/templates/blind.md) 分别交给不含作者历史的上下文。以不同上下文代号标记作者与读者。未解决的差异阻止冻结。独立性、动作来源与现实对应依靠实际审读，程序只能比较提交的记录。

需要逐项查看探针时运行下列命令，替换文件名即可。

```sh
python3 -B ops/probes.py control/models/Model.lean \
  --card ops/research/cards/ID.formation.json \
  --edition control/editions/ID.json
```

`probes.premise` 指向非空见证的闭合命题，默认对应模型的 `admissible`。`probes.target` 使用目标完整名称。存在本地 Lean 和 Lake 时，先完成有限枚举，再运行锁定环境下的单次构建。核对 `#check @name` 和 `set_option pp.all true in` 下的 `#print name`，关注量词、隐式参数、数值转换和实例。检查静态提示中的自然数截断、分母及多余的 noncomputable。同一次构建还逐项核对准入和终局声明的命题类型。短预算否定搜索未命中只说明本次未找到反例。

以使用实数的草稿为例，先在 edition 顶层设置 `"lean_profile": "mathlib", "lean_imports": ["Mathlib.Basic.Real.Basic"]`，模型第一行写 `import Mathlib.Basic.Real.Basic`，题卡中的 `definitions.reuse` 写 MATHLIB。安装仓库 `lean-toolchain` 指定版本后在仓库根运行下列命令。预筛自动使用锁定依赖和 `JudgeImports`，无需在仓库根生成 Lake 项目。CI 沿用运行器的 `RUNNER_TEMP` 作为依赖缓存目录。

```sh
python3 -B ops/formation.py --require-lean --show-lean
```

本地未安装工具链时，普通草稿命令可输出 static-only 预览。`CI=true`、`--require-lean` 和目录冻结会要求新题实际完成第二级，失败时不降级。无需为每项单独启动诊断作业。每个模型的展开和两个短探针放在同一次构建中。

## 可复核的证据

在 `mechanism.slice` 给出有序输入名、可求值的 Lean 规则和逐点命题。两者都须列入 `probes.inspect`。例如 `Queue.reserve x` 返回可用容量，`Queue.atThreshold x y` 判定给定输出是否满足要求，主目标应引用这两项。第一级得到相同输入、不同输出的一对点。第二级在同一构建中核对原规则结果和替换结果、逐点命题真值、展开类型和短探针。任一环节缺失都不能参与排名。短探针记录 UNKNOWN 表示搜索未命中。

`assumption_impacts` 按 E1、E2 等编号逐条覆盖外部假设，还须覆盖无 Lean 标识符的 S 项。示例中的 `statement` 需逐字匹配题面，`evidence_point` 必须是实际核验的合法见证、对照或原始点。逐条写明前提失效后什么决策会改变。人类核查外部资料是否真正支持该前提。

```json
{
  "E1": {
    "statement": "同一时刻没有新的抢占请求。",
    "affected": "调度器在读到一个空位后能否启动单项任务。",
    "if_false": "抢占可能先消耗一个空位，启动前必须重查余额。",
    "check": "核对同一队列读写事件的时间戳与锁持有区间。",
    "evidence_point": {"x": 1, "y": 1}
  }
}
```

先执行 `python3 -B ops/formation.py --emit-evidence`。把输出中各题号对应的对象原样写入该题卡的 `evidence`，再运行 `python3 -B ops/formation.py --require-lean --show-lean`。每次筛选都会重新运行，逐项对比有限网格与 Lean 结果。读取已签收题目时还要配置下述公钥。

## 唯一的人类决策

`impact.system` 写具体系统或判断对象，`impact.decision` 写现在如何决策，`impact.change` 写证明或反驳成功后将改变的行为。研究者在冻结前核对一分钟卡、真实操作边界、盲译、替换反例和外部假设。五维得分依次衡量依据、决策影响、可反驳性、推广价值和判定成本。每项 0 至 2，前三项须为正、总分至少 8。相同分数按第一、第三、第二项及题号排序。同一根最多 2 项，全局同轮也最多 2 项。

首轮填 `round=1`，`previous_round=null`。移出未入选草稿后重新预筛，按全局排名顺序处理。下一轮须引用上一轮所有已签收候选组成的摘要。跳号或建立新根不能跳过上一轮。修订已签收的输入须先撤下旧签收并重新核对受影响的轮次。命题集合为空时无须签收。

工作台、GitHub Actions 的仓库变量和 Worker 环境使用同一 `WB_REVIEW_PUBLIC_KEY`，值为研究者 Ed25519 公钥的 SPKI DER 标准 Base64 编码。空值会阻止新题发布。签名通过 OpenSSL 3 验证，密钥由人类研究者在工作台之外保管。以下命令在工作台上导出请求，文件是无尾换行的规范 JSON。请求包含具体外部判断、当前模型、题卡、题面、义务、来源、计划、依赖及排名对应的摘要。

```sh
python3 -B ops/approval.py "$ID" > /tmp/review.json
```

研究者在独立签名环境核对请求和题卡后，仅对该文件的原始字节签收一次。下例中的环境变量指向研究者的本地签名密钥文件。

```sh
openssl pkeyutl -sign -rawin -inkey "$REVIEW_KEY_FILE" -in review.json -out review.sig
```

传回二进制签名。工作台重新生成请求并核对后写入 `ops/research/approvals/<ID>.json`。错误公钥、过期签收、被改写的作用域或不同的候选均不能通过。

```sh
python3 -B ops/approval.py "$ID" --attach /tmp/review.sig
```

将 KEEP 评估写入 `control/value.json`，使用签收输出的 `spec_digest`。依次运行 `python3 -B ops/catalog.py --print-digests`、`python3 -B ops/catalog.py` 和 `python3 -B ops/catalog.py --check`。冻结后，Worker 安装与派发、Actions 领取与提交检查均核对签收。证明验收仍使用单次 `lake build Solution`。

[可选 CI 预筛](../.github/workflows/formation.yml) 可在受信草稿分支手动运行。工作流只读仓库，不派发任务或签收。没有题卡时跳过工具链下载。
