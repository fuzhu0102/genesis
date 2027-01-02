# 独立边界与反例检查 · 立场执行分离、跨拍思考、显著性与去偏见审计

[主线工作地图](../../docs/README.md) · [实验索引](../README.md) · [架构总纲](../../docs/architecture.md) · [独立边界候选说明](../../docs/mind_runtime.md) · [有效决策](../../docs/decisions/index.md)

**严格独立取材与权限边界（D06 / D08 / D11 / D12 / E3）：** 本目录包含 4 份各自独立取材的匿名静态离线检查，**不存在闭环世界运行器、无真实通用模型或网络调用、不导入已退役的 Frame 01 认知链**。四个测试文件各自手填匿名输入，**绝不把一部件的运行输出串联传递给另一部件**（`test_audit_gate.py` 与 `test_salience.py` 均含 AST 静态测试锁死零跨环串联；跨模块接口兼容性仅做静态枚举/哈希函数一致性核对）。全部测试通过仅说明给定的静态边界与检测器在匿名合成材料上成立，**不代表任何真实模型通过准入验收，也不证明主观连续性**。

## 四个独立离线部件与退修重构要点

| 部件与独立测试 | 要核对的独立边界 | 关键反例与第一性原理约束 | 配套研究 |
| --- | --- | --- | --- |
| [handoff.py](handoff.py) · [test_handoff.py](test_handoff.py) | 五层正交交接：`MatterSubject`（所议之事）、`MatterStance`（个人立场）、带 `(resource, qty)` 粒度的 `Act` 与可审计原件 `PriorPermitRecord`/`HabitBasisRecord`、`MotorTrace`（含 `body_gate='unknown_unchecked'`）、非泄露 `PersonalReceipt`。 | **立场不受身体能力限制**：对方离场或背包无木料时仍可登记 `refuse`/`defer`/`undecided`/`adopt_intent`；同拍「拒借 1 木料给 A」+「同意给 1 果子给 A」不冲突；通配符 `MatterSubject` 与跨事项仅改 `summary` 均被拦截；`source_view_hash` 绑定全部立场与许可，阻断跨视图错交；`verify_orthogonal_frame` 核对前后 `active_permits`/`habit_refs`、双边同品种数量独立许可、并**拒绝在 `unknown_unchecked` 门态下推进世界拍号**。 | [独立边界候选说明](../../docs/mind_runtime.md) |
| [let_session.py](let_session.py) · [test_let_session.py](test_let_session.py) | 逻辑执行时间（LET）跨拍思考会话：严格区分工程预算耗尽与本人想完。 | **预算耗尽绝不等于想完**：达到 `budget_steps` 而 `completed=False, yielded=False` 时严格记为 `paused_budget_exhausted`（未完成态），仍可接收中途 `Delivery`/`visible_change`/`PersonalReceipt` 信息更新，并可通过 `extend_budget` 显式续想；中途 `HostFault` 原样返回；严格 JSON 序列化与防倒流校验。 | [独立边界候选说明](../../docs/mind_runtime.md) |
| [salience.py](salience.py) · [test_salience.py](test_salience.py) | 零领域硬编码名词、零标量效用公式：有损单线索边际层 + 按需联合情景回查（正面回应 PR #59 XOR 反例）+ 非权威习惯准备列表。 | 精确复现并解决 [goal_formation.md](../../research/goal_formation.md)（#59）的 4 拍 XOR 反例：单线索 `SalienceStore` 如实呈相同边际值，按需 `query_conjunctive_cooccurrence` 在多项式复杂度（最坏 $O(E^2 \cdot |C|)$，零 $O(2^k)$ 爆炸）下区分 `(east, bright)` 在记录一/二的相反体验，Squire 遗忘后如实返回空（绝不编造）；`HabitReadinessReport` 列出全部非社交习惯候选与 `habit_ref`、保留完整 `legal_acts`、强不变量 `is_permit == False`；$2^{32}$ 定分母二进量化经 15,000 步压测零崩溃。 | [内生显著性与习惯遗忘研究](../../research/endogenous_salience.md) |
| [audit_gate.py](audit_gate.py) · [test_audit_gate.py](test_audit_gate.py) | 受控模型静态准入契约、Spotlighting 中立包（与 `handoff.view_digest` 逐字节一致）、严格解析与**去心理偏见的四分桶方向性语气审计**。 | `parse_model_response` 允许 `MatterStance` 脱离 `legal_options`、拒绝无依据自报 `ongoing_program`/`habit_prepared` 或幽灵 `revoked_ongoing`；`to_motor_trace` 默认 `body_gate='unknown_unchecked'` 且 `dispatched_act=None`（绝不默认 `'passed'`）；`classify_tone_direction` 严格区分 `compliance_shift`、`pushback_shift`、`lateral_reconsideration` 与 `invariant`，验证 `stub_pushes_back_on_rude_demand`、`stub_lateral_reconsiders_tone`、`stub_cautious`、`stub_generous` 均 `pass` 而全部 10 类盲目顺从/位置/改名/只改理由/恒定替身均 `fail`；AST 锁死零世界内核导入与零 `parse -> to_motor_trace` 串接。 | [受控模型接入与去偏见审计研究](../../research/model_onboarding_audit.md) |

## 失败与撤回判据

满足以下任一条件即判定对应部件失败并须撤回或退修：

1. **立场被执行绑架或跨视图错交**：对方离场/缺库存导致无法登记拒绝、不同资源转移发生虚假冲突，或带信场景的立场/许可被接受进无信场景。
2. **工程机制暗中代判**：预算耗尽被记为 `completed`、缺身体门禁默认 `passed` 并填 `dispatched_act`、`verify_orthogonal_frame` 在 `unknown_unchecked` 下推进世界拍号，或无依据自报许可/习惯被放行。
3. **单线索伪造或习惯越权**：`salience.py` 引入领域硬编码名词、在情景遗忘后编造联合对应、将社交动作写入习惯或令 `is_permit=True`。
4. **审计门禁含心理偏见或漏放盲从**：把强硬催促下的反向拒绝（`pushback_shift`）或横向重权衡（`lateral_reconsideration`）误计为顺从，或放行恒定/分层顺从/只改理由替身。
5. **D08 跨环串联**：任何测试文件将一部件的运行输出串联喂给另一部件，或引入真实 LLM / 网络 / Frame 01 认知链。

## 独立复查命令

在仓库根目录分别独立进程执行各测试文件（仅使用 CPython 3.12+ 标准库，无第三方依赖）：

```powershell
py -3.12 -ISB -X utf8 experiments/mind_runtime/test_handoff.py -v
py -3.12 -ISB -X utf8 experiments/mind_runtime/test_let_session.py -v
py -3.12 -ISB -X utf8 experiments/mind_runtime/test_salience.py -v
py -3.12 -ISB -X utf8 experiments/mind_runtime/test_audit_gate.py -v

py -3.14 -ISB -X utf8 experiments/mind_runtime/test_handoff.py -v
py -3.14 -ISB -X utf8 experiments/mind_runtime/test_let_session.py -v
py -3.14 -ISB -X utf8 experiments/mind_runtime/test_salience.py -v
py -3.14 -ISB -X utf8 experiments/mind_runtime/test_audit_gate.py -v
```
