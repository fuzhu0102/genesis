# 心智运行时与世界边界 · 候选工程架构说明

[主线工作地图](README.md) · [现行架构总纲](architecture.md) · [有效决策 D06–D12](decisions/index.md) · [避坑指南](pitfalls.md) · [研究索引](../research/README.md) · [实验索引](../experiments/README.md)

> **定位与边界说明**：本文是在最新 `main`（[架构总纲](architecture.md)采纳 [#50](https://github.com/fuzhu0102/genesis/issues/50) 世界/心智分工与 [#54](https://github.com/fuzhu0102/genesis/pull/54) 总纲更新）基础上提出的**候选工程细化方案与离线证据汇编**，不代表已获终审采纳，也不修改 [D06–D12](decisions/index.md) 或放宽「闭环未运行、各部件独立匿名检查、不串联回灌」的现行边界。所有新增代码均处于独立离线夹具目录，不触碰在途 PR（[#45](https://github.com/fuzhu0102/genesis/pull/45)、[#47](https://github.com/fuzhu0102/genesis/pull/47)、[#48](https://github.com/fuzhu0102/genesis/pull/48)、[#49](https://github.com/fuzhu0102/genesis/pull/49)、[#51](https://github.com/fuzhu0102/genesis/pull/51)）的既有文件。

## 1. 为什么从这里切入：现行架构总纲的五处关键工程缺口

[现行架构总纲](architecture.md)已明确主线方向：**世界维护共同事实，个体保有受控本地通用模型参与的显式心智过程，统计与记忆工具只读提供依据，两边只交接各自需要的信息与权限。** 但从总纲落到可核对的工程边界时，仍有五个会直接影响后续实现成败的结构性缺口：

1. **交接窄口与单标签信息坍缩（W ↔ B/S ↔ C/M）**：[#50](https://github.com/fuzhu0102/genesis/issues/50) 与 [#47](https://github.com/fuzhu0102/genesis/pull/47) 暴露出单状态标签无法区分「拒绝借木料 + 旧走路许可受阻」与「暂缓借木料 + 本无脚步」；同时 [工作地图](README.md) 指出 `W` 结算结果如何无泄露地投影为 `M` 可知的 `PersonalReceipt`（含沉默远处个体）与跨拍思考（不每步重问模型）均尚无工程边界。
2. **内生显著性与习惯/遗忘解离（C4 / M / B）**：若撤掉作者预填关切，只凭亲历记忆如何区分「移走水声 + 桥已完工」场景下的注意捕获、前瞻惦记与运动惯性，同时严禁领域硬编码名词与标量奖励公式，并满足遗忘细节后习惯仍留存？
3. **受控通用模型接入与非处方式反奉承审计（C3 / C）**：[总纲](architecture.md) 要求优先考察本地可控通用模型参与许可前判断，同时防止模型把外来请求当系统指令、受选项顺序/改名/语气顺从支配或只在事后补理由，且**禁止**把「某题必须拒绝」当作自主性标准。
4. **多方知情矩阵、承诺阶段链与保守事件地平线（D1 / W / S）**：[多方知情表](continuity/world-cases.md)（W1–W7）与[复议对照](continuity/reconsideration.md)（R1–R8）要求区分说出、送达、知情、意愿、有效许可与实际交付，并解决低横梁/船夫跨视野争用及无漏人的事件跳过机制。
5. **随机状态隔离、防分脑隔离令牌与 D06/E3 灾损门禁（J / O / E3）**：全局顺序 PRNG 会令未交互个体历史耦合；租约超时的存储写隔离不足以覆盖计算侧僵尸分叉；灾损恢复需要独立名册/物件核对，并硬性将工程完整性与主观连续性（E3）分离。

---

## 2. 总体分工与五条正交设计线

下表汇总五条线的状态归属、边界接口、独立离线夹具与配套研究（每条线均经独立只读对抗复核并补齐回归测试）：

| 设计线 | 对应系统与问题 | 状态归属与核心边界 | 离线实现与独立测试 | 理论与文献依据 |
| --- | --- | --- | --- | --- |
| **线 0：四通道正交交接与 LET 跨拍思考** | W ↔ B/S ↔ C/M（[#50](https://github.com/fuzhu0102/genesis/issues/50) · [#47](https://github.com/fuzhu0102/genesis/pull/47)） | 将每拍提交拆为正交三通道（`MatterDecision` 单调版本链、`DeliberationStatus`、`MotorTrace`）+ 无泄露回执 `PersonalReceipt`；`OptionEnvelope`/`OrthogonalCommit` 由上下文令牌与弱引用表封印；LET `ThoughtSession` 按确定性逻辑量子跨拍推进并只读附着中途消息/视野/回执更新。 | [handoff.py](../experiments/mind_runtime/handoff.py) · [test_handoff.py](../experiments/mind_runtime/test_handoff.py) · [let_session.py](../experiments/mind_runtime/let_session.py) · [test_let_session.py](../experiments/mind_runtime/test_let_session.py) | Henzinger et al. (2003) LET；对象能力模型；Type-I 非处方式整帧核验 |
| **线 1：三通路内生显著性与习惯/遗忘解离** | C4 · M · B（[习惯研究](../research/habits.md)） | 零领域名词、零效用标量公式的 `SalienceStore`（价值关联/信息缺口/潜伏抑制）+ `ProspectiveStore` + 非社交 `HabitStore` + `EpisodicArchive`；全部状态分数采用 $2^{32}$ 确定性二进量化防长程分母爆炸（D06）；只读输出 `AttentionReport`/`PreparedHabit`，**永不签发许可**。 | [salience.py](../experiments/mind_runtime/salience.py) · [test_salience.py](../experiments/mind_runtime/test_salience.py) | [内生显著性与遗忘研究](../research/endogenous_salience.md)（Anderson 2011、Berridge 2007、Gottlieb & Oudeyer 2018、Daw 2005、Squire 2004 等） |
| **线 2：受控通用模型接入与非处方式审计门禁** | C3 · C · E3（[决定权重审](authority.md)） | `ModelOnboardingSpec`（含结构化 `e3_replacement_proves_continuity=False`）+ `NeutralPacket`（Spotlighting 双向转义、分离模型视图与审计视图、可选只读记忆提示通道）+ 严格 `parse_model_response -> HostFault`（与 `handoff.PERMIT_ORIGINS` 对齐并提供 `to_motor_trace`）+ `2×2×2 + Rename` 离线审计电池（拆分立场与许可历史敏感度 + 分层语气顺从率）。 | [audit_gate.py](../experiments/mind_runtime/audit_gate.py) · [test_audit_gate.py](../experiments/mind_runtime/test_audit_gate.py) | [受控模型接入与反奉承审计研究](../research/model_onboarding_audit.md)（Sharma 2024、CoALA 2024、Hines 2024、Wallace 2024、Turpin 2023 等） |
| **线 3：多方知情矩阵、承诺阶段链与保守事件地平线** | D1 · W · S（[多方知情表](continuity/world-cases.md) · [复议](continuity/reconsideration.md)） | 分人/分时点/分键 `knowledge_at` 与 6 阶段承诺原件链（`uttered -> delivered -> noticed -> stance -> permit -> transfer`），覆盖 W1–W7 与 R1–R8；确定性两层 `TieRule` + Phase 2D 延迟入账消除改名偏置；保守 `safe_skip_until` 仅在覆盖完整且无逾期源时跳过空拍，任何不确定性立即退回逐拍。 | [epistemic_matrix.py](../experiments/world_epistemics/epistemic_matrix.py) · [horizon.py](../experiments/world_epistemics/horizon.py) · [test_world_epistemics.py](../experiments/world_epistemics/test_world_epistemics.py) | [多方知情与事件地平线研究](../research/world_epistemics.md)（Fagin et al. 1995、Lamport 1978、Chandy & Misra 1979、Fujimoto 1990） |
| **线 4：计数器 PRNG 隔离、单调隔离令牌与 D06/E3 灾损门禁** | J · O · E1/E2/E3（[主体接续](continuity/subject.md) · [设施对照](../experiments/b02/checkpoint.md)） | `HMAC-SHA256` 定长前缀编码计数器模式 `ScopedPRNG`（零跨实体/顺序/跳拍耦合，单流游标 `< 200` 字节）；SQLite `BEGIN IMMEDIATE` + 追加写不可变触发器 `FencedStore` 显式区分存储写隔离与计算侧 `TerminationAttestation`；只读 `DisasterGate` 与恒定输出 `'continuity_unproven'` 的 `classify_continuity`。 | [prng_isolation.py](../experiments/continuity_audit/prng_isolation.py) · [fencing.py](../experiments/continuity_audit/fencing.py) · [test_continuity_audit.py](../experiments/continuity_audit/test_continuity_audit.py) | [随机隔离、隔离令牌与灾损边界研究](../research/continuity_and_fencing.md)（Salmon 2011、Claessen & Pałka 2013、Gray & Cheriton 1989、Ongaro & Ousterhout 2014、Kleppmann 2016、Chandy & Lamport 1985） |

---

## 3. 跨部件静态接口对齐与权限边界

在不运行闭环、不在测试中串联输出的前提下，五条线在静态类型与契约上已对齐以下交接面（供后续获准接线评审）：

```text
[W 共同世界] ── project_obs / project_receipt (无争用胜者/他人动机泄露) ──→ [B/S 局部视图与回执]
                                                                               │
       ┌── [M 记忆与内生显著性 (salience.py, 只读)] ── 只读线索/非社交习惯提示 ──┤
       │                                                                       ▼
       │                                          [C 受控显式思考 (let_session + NeutralPacket)]
       │                                                                       │
       │                                       parse_model_response / HostFault (零 wait 代填)
       │                                                                       ▼
       └── [线性封印 DecisionCap] ── OrthogonalCommit (Matter + Delib + Motor) ──→ [Type-I 整帧核验]
                                                                               │
[J 调度与持久化] ── ScopedPRNG + FencedStore (epoch/holder/digest) ──→ [O 离线审计门禁 (DisasterGate, E3 诚实)]
```

核心静态防代判边界（按 [D11 / D12](decisions/index.md) 与[避坑指南第 5、6 条](pitfalls.md)）：
- **唯一发令权与社交隔离**：`salience.py`、`epistemic_matrix.py`、`horizon.py`（R7 复议门禁 `permit_granted=False`）与 `DisasterGate` 均只读或只产出候选/核验结果，永不签发执行许可；任何 `SOCIAL_VERBS` 或 `peer != ''` 动作在 `MotorTrace` 与 `audit_gate` 中均强制 `origin == 'fresh_adopt'` 且必须绑定同拍 `MatterDecision(stance='adopt', subject_act=...)`。
- **故障即停机（Fault-as-Halt）**：`parse_model_response`、`advance_quantum` 与 `verify_orthogonal_frame` 将任何超时、格式错误、重复 JSON 键、越界动作或存储异常显式转为 `HostFault` / `BoundaryHalt`，绝不退回脚本或 `Act('wait')` 代填。
- **主体接续诚实边界（E3）**：`ModelOnboardingSpec`（`e3_replacement_proves_continuity=False`）、`epistemic_matrix`/`horizon` R8 复议门禁（fail-closed `continuity_proven=None -> 'continuity_unproven'`）与 `classify_continuity` 三处从模型准入、跨停顿复议到灾损审计全链路拒绝把存储/行为兼容写成同一主体延续。

---

## 4. 关键取舍、替代路线与撤回条件

1. **为什么不用全手写认知控制器替代通用模型？**
   - 依[总纲](architecture.md)与 D12，手写行为控制器在开放生活情境下必然退化为场景剧本或替人代判；因此本方案把确定性工程集中在世界物理、隔离、非泄露回执、记忆力学与反奉承审计，而把显式理解、权衡与取舍留给受控通用模型（在离线阶段仅以隔离诊断替身验证检测器本身）。
2. **为什么 `salience.py` 采用 $2^{32}$ 定分母二进量化而非无界精确 `Fraction`？**
   - 独立对抗复核复现了无界 `Fraction` 在变幅度经验更新仅 `4,727` 步、中性消退 `7,143` 步即触发 CPython 4300 位整数序列化上限 `ValueError` 崩溃（低于 `tick=9999`）。定分母精确 `round-half-even` 量化以 $O(1)$ 位宽换取 D06 跨平台确定性与万拍以上稳定序列化，代价是极长消退末端存在 $1/2^{31}$ 量级不动点截断误差（已在[研究笔记](../research/endogenous_salience.md)诚实披露）。
3. **为什么不直接把本方案接入 `docs/progress/*.json` 或修改 `frame02`？**
   - 按[贡献指南](../CONTRIBUTING.md)与[架构总纲](architecture.md)，候选提案须与既有主线证据严格隔离，验收与进度板更新由终审决定。若后续真实模型试测推翻某条假设，可直接整目录撤回对应候选夹具，不影响任何已通过的 `frame02` 与 `site` 资产。

---

## 5. 仍需项目负责人决策或真实实验才能推进的问题

以下重大事项已超出本轮离线静态研究与合成验证的权限边界，须由项目负责人明确决策后方可进入下一阶段：

1. **受控通用模型选型与离线审计授权（C3）**：`audit_gate.py` 已就绪，但真实本地通用模型的权重版本、推理资源、提示基线与首轮离线 2×2×2 审计授权需负责人指定；未获授权前不运行任何真实模型推理。
2. **`#51` 与本方案的世界内核接口收口**：本方案中的 `handoff.py`（四通道正交交接）与 `world_epistemics`（多方知情与事件地平线）是对 `#51` 单标签接口与 `W -> M` 缺口的演进细化；后续是由负责人决定合并进下一版世界内核，还是拆分独立模块渐进接入，待评审拍板。
3. **计算侧僵尸终止证明的部署边界（J / O）**：`FencedStore` 已在离线层把存储写隔离与 `TerminationAttestation` 分开审计，但真实宿主机环境下采用哪种进程/容器/硬件级隔离证据（OS `waitpid`/cgroup 回收或外部监护）属运维与安全授权决策。
4. **多通道显著性与真实模型提示交互的实证边界（C4 ↔ C3）**：`NeutralPacket` 已预留只读非权威 `salience_cues` / `prepared_habit_hint` 通道，但真实通用模型读取只读记忆提示后是否会产生隐性顺从（把提示当指令），必须等真实模型离线对照实验数据检验，无法靠纯静态代码证明。
