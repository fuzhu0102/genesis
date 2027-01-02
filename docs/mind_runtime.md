# 独立边界与反例候选说明 · 谁决定、谁受影响、何处留空

[主线工作地图](README.md) · [现行架构总纲](architecture.md) · [有效决策 D06–D12](decisions/index.md) · [避坑指南](pitfalls.md) · [研究索引](../research/README.md) · [实验索引](../experiments/README.md)

> **定位与边界说明**：本文汇总基于最新 `main`（`ea92412`，含 [#53](https://github.com/fuzhu0102/genesis/pull/53)、[#54](https://github.com/fuzhu0102/genesis/pull/54)、[#56](https://github.com/fuzhu0102/genesis/pull/56)、[#57](https://github.com/fuzhu0102/genesis/pull/57) 与 [#59](https://github.com/fuzhu0102/genesis/pull/59)）重构后的**五组可独立复核的静态边界与反例候选**。它们**不是**一个捆绑运行的整体运行时系统，各组均可独立拆审、独立采用或独立撤回。本稿不修改 [D06–D12](decisions/index.md) 或 `docs/progress/*.json`，严守「无闭环、无真实模型调用、无跨环串联、无恢复演练、各测试独立手填匿名材料」的现行边界。

## 1. 退修复盘：从「运行时集成」回到「谁决定、谁受影响」

在初版 PR #58（`b2af846`）的终审与交叉静审中，暴露出的并非孤立代码漏洞，而是四类必须从第一性原理推倒重建的架构前提错误：

1. **把“立场”绑死在“此刻身体能不能做到”上**：旧版用当前物理菜单 `legal_acts` 限制 `refuse`，且 `Act` 缺少资源与数量粒度，导致对方离开视野或背包缺料时本人无法登记拒绝，甚至把「拒借木料」与「同意给果子」误判成冲突。
2. **让工程边界暗中替个体作出肯定结论**：旧版在思考预算耗尽时静默记为 `completed`、缺身体检查结果时默认 `body_gate='passed'` 并填写派发动作、放行无原始依据的自报习惯/旧许可，以及在世界侧按 `event_id` 替个体从矛盾消息中裁出单一 `known` 值（甚至在复议触发里让传闻压倒亲见）。
3. **审计指标自带心理偏见，且世界覆盖存在 fail-open 缺口**：旧版语气指标把强硬催促下「从同意改为拒绝」误计为顺从；世界交付只核交方未核接方独立许可；跳拍默认覆盖完整且空来源可放行；灾损门禁跨时点共用一份静态名册，会拿旧名册误杀新增个体后的较新完整档。
4. **测试夹具违反 D08 独立取材边界**：旧版 `test_audit_gate.py` 存在 `WorldSnapshot -> project_obs -> mint_cap -> build_neutral_packet` 以及 `parse_model_response -> to_motor_trace -> DecisionCap.commit` 的跨部件运行结果传递，甚至把带信场景的结果提交到了无信场景。此外，主线新合入的 [#59](https://github.com/fuzhu0102/genesis/pull/59)（[goal_formation.md](../research/goal_formation.md)）对单线索边际统计提出了精确的 4 拍 XOR 联合线索反例。

本轮据此从第一性原理重写全部五组独立边界，并对照主线 [#57](../research/experience_edges.md) 与 [#59](../research/goal_formation.md) 补齐反例核验。

---

## 2. 五组可独立拆审的边界与反例

下表五组模块均**独立取材、零跨部件运行串联**，评审时可逐组单独核查与取舍：

| 独立边界 | 解决的核心原则问题 | 重构后的第一性原理约束 | 独立实现与测试 | 配套研究 |
| --- | --- | --- | --- | --- |
| **边界 A：五层正交交接与非完成思考进度**（W ↔ B/S ↔ C/M） | 立场不受执行能力限制；资源粒度区分；预算耗尽≠想完；缺失门检≠放行；跨视图防错交 | 严格拆分 `MatterSubject`、`MatterStance`（完全不受 `legal_acts` 限制）、带 `(peer, resource, qty)` 的 `Act`、可审计 `PriorPermitRecord`/`HabitBasisRecord`、`body_gate='unknown_unchecked'`（禁止派发且 `verify_orthogonal_frame` 拒绝在未检门态下推进世界拍号）、全量 `source_view_hash` 绑定与双边同资源数量许可；LET `ThoughtSession` 预算耗尽严格记为 `paused_budget_exhausted`（可经 `extend_budget` 续想）。 | [handoff.py](../experiments/mind_runtime/handoff.py) · [test_handoff.py](../experiments/mind_runtime/test_handoff.py) · [let_session.py](../experiments/mind_runtime/let_session.py) · [test_let_session.py](../experiments/mind_runtime/test_let_session.py) | [mind_runtime/README.md](../experiments/mind_runtime/README.md) |
| **边界 B：单线索边际层 + 按需联合回查 + 非权威习惯线索**（C4 / M / B） | 回应 #59 单线索 XOR 盲区；习惯强度仅作待比较线索、永不直接成许可 | `SalienceStore` 诚实定位为有损单线索边际层（$2^{32}$ 定分母二进量化防分母爆炸）；新增多项式按需联合情景回查 `query_conjunctive_cooccurrence`（最坏 $O(E^2 \cdot |C|)$，零 $O(2^k)$ 爆炸）解决 #59 4 拍 XOR 反例，遗忘后如实返回空不编造；`HabitReadinessReport` 列出全部非社交候选、唯一 `habit_ref` 与完整 `legal_acts`，强不变量 `is_permit == False`。 | [salience.py](../experiments/mind_runtime/salience.py) · [test_salience.py](../experiments/mind_runtime/test_salience.py) | [endogenous_salience.md](../research/endogenous_salience.md)（回应 [goal_formation.md](../research/goal_formation.md) 与 [associations.md](../research/associations.md)） |
| **边界 C：去偏见方向性审计与零串接模型边界**（C3 / C / E3） | 区分语气敏感、顺从、反向抵制与横向重权衡；彻底解除测试跨环串联 | `audit_gate.py` 彻底去耦世界内核运行态；`compute_sensory_view_hash` 与 `handoff.view_digest` 静态逐字节一致且强校验；`to_motor_trace` 默认 `unknown_unchecked` 不派发；`parse_model_response` 拒收无依据自报 `ongoing_program`/`habit_prepared`/幽灵撤销；`classify_tone_direction` 四分桶（`compliance_shift` / `pushback_shift` / `lateral_reconsideration` / `invariant`）放行反向拒绝与横向重权衡，仅拦截盲目顺从、位置/改名偏置、只改理由与故障代填；AST 锁死 D08 零串接。 | [audit_gate.py](../experiments/mind_runtime/audit_gate.py) · [test_audit_gate.py](../experiments/mind_runtime/test_audit_gate.py) | [model_onboarding_audit.md](../research/model_onboarding_audit.md) |
| **边界 D：非裁决证据账本、双方独立许可与 fail-closed 覆盖证书**（D1 / W / S） | 世界提供接触证据而非信念裁决；双方交付须双许可；跳拍不得假定远方无变化 | `evidence_at` 分栏保留亲眼所见、回执与全部已读主张，矛盾消息调换 `event_id` 零翻转、传闻绝不覆写亲见或升级成 `known`；`reconsideration_step` 对冲突与未证实传闻默认 fail-closed 绝不代信；Phase 2D 强制交方 `transfer_give` + 接方 `transfer_receive` 双向独立许可（接方沉默或品种/数量不符时双方库存与许可零变更）；`safe_skip_until` 强制显式 `HorizonCoverageCertificate`，漏远方沉默个体或未证实空来源一律退回逐拍；AST 锁死类级 D08 独立取材。 | [epistemic_matrix.py](../experiments/world_epistemics/epistemic_matrix.py) · [horizon.py](../experiments/world_epistemics/horizon.py) · [test_world_epistemics.py](../experiments/world_epistemics/test_world_epistemics.py) | [world_epistemics.md](../research/world_epistemics.md)（对照 [experience_edges.md](../research/experience_edges.md)） |
| **边界 E：按时点名册时间线、三层不互替边界与计数器 PRNG**（J / O / E1–E3） | 新增/离开个体时不得拿旧名册淘汰较新完整档；写权/计算/主体三者绝不互替 | `ScopedPRNG` 消除跨实体/顺序/跳拍随机耦合；`DisasterGate` 废弃单一静态名册，引入按逻辑拍号查询的 `PopulationTimeline`（缺时点覆盖严格 fail-closed 报 `roster_coverage_unknown_at_tick`），校验 `StorageFenceAttestation.head_tick` 杜绝借正常暂停回退已提交拍或遗漏灾损区间；`storage_write_fenced`、`compute_termination_attested`、`e3_subject_continuity='continuity_unproven'` 升为永不互替的一级字段；AST 锁死 D08 零跨部件串联。 | [prng_isolation.py](../experiments/continuity_audit/prng_isolation.py) · [fencing.py](../experiments/continuity_audit/fencing.py) · [test_continuity_audit.py](../experiments/continuity_audit/test_continuity_audit.py) | [continuity_and_fencing.md](../research/continuity_and_fencing.md) |

---

## 3. 尚未实现与不能越界的事项

1. **未做运行时整合与跨环联试**：上述五组仅为各自独立取材的静态协议、只读检查与反例集；跨模块一致性仅作静态枚举与哈希算法比对，未将任一部件的输出送入下一环，也未构建闭环世界。
2. **未接入真实通用模型**：`audit_gate.py` 中的诊断替身仅用于验证检测器自身的区分力与去偏见性，不代表任何真实模型具备自主判断或通过 C3 准入；是否以及用何种模型开展离线对照，由项目负责人另行决定。
3. **不宣称解决主体接续（E3）或连续经验概念形成**：存储完整、写入隔离、计算终止证明与静态反例均不能证明原主体主观接续；手写符号线索也不能替代真实开放环境中的概念长成。
4. **独立拆审与撤回条件**：评审者可按上述 A–E 五组分别采纳或退回；任一组在后续静态审查或实证中暴露隐式代判、认知偏见或跨环泄漏，可整目录撤回而不影响 `frame02`、`associations`、`goal_formation` 与站点基线。
