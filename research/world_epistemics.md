# 共享世界中的多方知情矩阵、并发裁定与保守因果视界

[主线工作地图](../docs/README.md) · [研究索引](README.md) · [现行架构总纲](../docs/architecture.md) · [有效决策](../docs/decisions/index.md) · [独立检查](../experiments/world_epistemics/README.md)

> **证据口径声明**：本文严格区分三类内容——（1）已核实书目与标准定义的**文献引用**（未复现原论文实验或完整形式化证明）；（2）面向本仓库设计边界（[D06–D12](../docs/decisions/index.md)）的**工程推导与适用条件**；（3）基于纯 CPython 标准库与匿名合成夹具的**离线复现**（[epistemic_matrix.py](../experiments/world_epistemics/epistemic_matrix.py)、[horizon.py](../experiments/world_epistemics/horizon.py)、[test_world_epistemics.py](../experiments/world_epistemics/test_world_epistemics.py)）。**行为一致或测试通过不证明主体接续或主观体验，本文也不授予启动闭环或接入身份的权限。**

## 要解决什么问题，哪些反例会推翻朴素做法

[主线工作地图](../docs/README.md) 中的 **D1**、[多方事实对照 W1–W7](../docs/continuity/world-cases.md)、[显式复议 R1–R8](../docs/continuity/reconsideration.md) 与 [睡眠夜间溢水反例](b02/sleep.md) 共同指向同一类结构性错误：**把「世界客观发生了什么」、「某一方何时有原件可知」、「某一方愿不愿意并给出了本次有效许可」以及「何时可以跳过无人观察的时间段」混为一谈。**

三个最小纸面反例足以击穿朴素实现：

1. **六段原件混同反例（D1 / R3）**：甲向乙借木料，乙未交货。若只留单一布尔或文本状态，就无法区分「甲说过但未送达」「已进乙收件箱但乙未读」「乙昨日口头愿意但未给今日许可」「给了许可但木料仍在背包」「木料在交付前已受潮损毁」。把缺失原件默认填成 `False` 或 `0`，会把「未知」伪装成「明确否定」；把世界超支事实或未读收件箱当成本人已知，会在提醒或决策依据里偷泄秘密（W4、R3）。
2. **容器顺序与漏记沉默者反例（W1–W3、W7）**：桥孔空且横梁抬起，甲放梁与丙进船同刻到达；若按输入列表遍历先后结算，交换容器顺序就会改写世界历史（W1）。若审核只读日志中出现过的实体，删去自行取消后租船的丁（W3）或从未相遇的戊（W7），以及拆屋后同时保留完整旧屋与拆出木料（W7），局部通过率仍会报「全对」。
3. **夜间先溢水 vs 检查后溢水反例（`sleep.md`）**：乙睡前在漏点下放接水盆，天亮时两种情形下木料都已浸湿、乙尚未检查且都答「我再想想」。仅改变溢水发生在甲天亮前检查之前还是之后，甲看到的干湿与夜里是否还能另订木料就截然不同。若去掉甲、改为木料浸湿即触发的独立排水装置，或换成 S3 会在备用热源关闭前耗尽的保暖装备，**「等有人来看 / 等天亮再算」的朴素懒计算都会直接破坏历史因果**。

## 文献依据与本仓库设计对应

以下引用均核实了原始作者、期刊/出版社、卷期页码或 ISBN 及 DOI，用以锚定工程抽象的理论来源与适用边界，而非宣称对原论文作经验复现。

### 1. 多主体认知逻辑：客观全局状态 vs 个体局部状态（D1、W4、R3）

- **文献依据**：Fagin, Halpern, Moses 与 Vardi（1995）在 *Reasoning About Knowledge* 中用**解释系统（Interpreted Systems）**把一次运行在时刻 $m$ 的全局状态 $r(m) = (s_e, s_1, \dots, s_n)$ 与个体 $i$ 的局部状态 $r_i(m)$ 显式分开：个体 $i$ 的知识算子 $K_i \varphi$ 由局部状态不可区分关系 $r \sim_i r'$ 刻画，而非直接读取环境状态 $s_e$ 或他人局部状态 $s_j$。[1]
- **工程推导与修正边界**：标准 S5 认知逻辑附带「真理性公理（$K_i \varphi \to \varphi$）」与「逻辑全知」假设，**不能原样照搬到社会交互中**。在创世计划里（[总纲](../docs/architecture.md)、[D07](../docs/decisions/index.md)）：
  - 直接感官读数（`sensory_read`）与本人观测到的执行回执（`receipt_read`）提供局部事实原件；
  - 读到他人消息（`message_read`）只证明「本人在该时刻读到了某 `msg_id` 的主张」，**既不自动等于客观世界为真，也不等于本人同意或授予许可**。
  - 因此 [epistemic_matrix.py](../experiments/world_epistemics/epistemic_matrix.py) 采用显式禁止布尔强转的 `UNKNOWN` 哨兵（`bool(UNKNOWN)` 抛 `TypeError`），`knowledge_at(events, entity, tick, fact_key)` 仅扫描 `event.tick <= tick` 且已通过 `Spoken -> Delivered -> Read` 因果链检验、且未因重复 `msg_id` 被隔离的原件，永远不读 `WorldFactEvent`、不读未读 `MessageDelivered`、不向过去反填；同时用 `commitment_stages_at` 将 D1 的六段原件（`spoken`、`delivered`、`read_by_recipient`、`matter_stance`、`fresh_permit`、`physical_transfer`）拆列，防倒签许可（要求 `at_tick >= permit.tick`）、隔离重复 `permit_id`、强制校验 `resource_id` 与按 `(revision, tick, event_id)` 排序的表态，无原件的格子一律保持 `UNKNOWN`（渲染为空白）。

### 2. 因果偏序、并发冲突与确定性全序扩展（W1–W6）

- **文献依据**：Lamport（1978）在 *Time, Clocks, and the Ordering of Events in a Distributed System* 中定义了严格的「先于发生（happened-before, $\to$）」偏序关系，区分确有因果先后的事件（$a \to b$）与无因果链相连的并发事件（$a \parallel b$），并指出将偏序扩展为全序（$\Rightarrow$）需要显式的平手打破规则（tie-breaker）。[2]
- **工程推导与修正边界**：
  - 在 [horizon.py](../experiments/world_epistemics/horizon.py) 的 `resolve_bridge_slot` 中，**真实因果先后（W2、W5）严格优先于仲裁规则**：船已入孔再落梁、梁已落下再进船、先撤回许可再尝试发货，都由当下实态复核直接裁定，不受实体编号或 `TieRule` 影响。
  - 仅对同刻、前提均成立的互斥候选集（不仅涵盖 W1 的桥孔放梁/进船冲突，也涵盖 Phase-2 的同船竞租、同库存/同许可并发转移与同许可并发过闸），在规范排序（消除容器顺序与实体名称字典序偏置）后统一交由显式 `TieRule` 选出胜方，并严格校验 `permit.action` 与扣减 `remaining_qty`；针对 Lamport 原文用固定进程编号（$P_i < P_j$）打破平手可能引入长期偏斜的局限，额外提供 `round_robin_by_tick` 与 `deterministic_hash` 模式，同时把完整仲裁依据写入仅供审核者查看的 `audit_log`，而在当事人可见的 `EntityOutcome` 中隐藏对手身份（W4）。
  - 对重试与迟到回执（W5），采用 `(actor, op_id)` 幂等键配合无分隔符碰撞的规范 JSON 载荷指纹核对：同号同载荷仅查询原态（未决仍保持 `pending_unknown`），同号异载荷报 `op_id_conflict`，避免重复交付或重复扣费。

### 3. 保守并行离散事件仿真（PDES）vs 乐观回滚：为何创世计划必须选择保守视界

- **文献依据**：并行离散事件仿真存在两条经典同步路线：
  - **保守路线（Conservative PDES / CMB）**：Chandy 与 Misra（1979）[3]、Misra（1986）[4] 以及 Fujimoto（1990）[5] 系统论述了保守同步与**前瞻界（lookahead）**：一个逻辑进程只有在确认所有可能向其发来更早时间戳事件的上游通道均已给出不早于 $T$ 的下界后，才能安全推进到 $T$，从而严格保证不出现局部因果违背（local causality constraint）。
  - **乐观路线（Optimistic PDES / Time Warp）**：Jefferson（1985）的 *Virtual Time* 允许进程先行推进，若事后收到更早的迟到事件（straggler），则通过状态回滚与反消息（anti-message）撤销已执行的历史。[6]
- **为什么创世计划不能用乐观回滚，而必须采用保守视界**：
  - 按 [D06](../docs/decisions/index.md) 与 [多方对照](../docs/continuity/world-cases.md)，**世界只保留一条活动历史，不得靠回滚经历或重发来猜结果**。在 [sleep.md](b02/sleep.md) 的夜间溢水反例中，若系统乐观跳过溢水时刻并让甲在天亮前看到了错误的木料状态、据此作出（或错过）另订木料的选择，事后再用反消息「抹掉」甲的经历，直接违背历史唯一性与主体连续性边界。
  - 因此 [horizon.py](../experiments/world_epistemics/horizon.py) 的 `safe_skip_until(now_tick, target_tick, causal_sources, coverage_complete=...)` 严格实现保守因果视界：
    1. 先检查是否存在任何**已逾期因果源**（`earliest_tick <= now_tick`）——哪怕处于零跨度或不确定性回退场景，也必须先在 `now_tick` 截停处理，绝不越过逾期源推进到 `now_tick + 1`；
    2. 若 `coverage_complete=False`（来源名册未闭合）→ 拒绝跳过，退回逐拍（`now_tick + 1`）；
    3. 若任一来源 `scope_id is None` 或空白（连影响范围都不明）→ 拒绝局部圈定风险，全局退回逐拍；
    4. 若任一来源 `earliest_tick is None`（例如耗尽速率受夜间未知因素影响）→ 即使其他源都有更晚的已知下界，也因该源可能在 `now_tick + 1` 生效而立即退回逐拍；
    5. 仅当全部来源（含 `requires_observer=False` 的环境溢水、独立排水装置、S3 内部耗尽、在途消息、许可到期、待生效撤回）均已覆盖且均有界，才允许推进到 $\min(\text{target\_tick}, \min_s \text{earliest\_tick}(s))$，绝不越过任何更早的因果边界。

## 离线复现结果与开销对照（保守视界 vs 逐拍参照）

全部 44 项独立匿名合成测试已在 Windows x64 的 `CPython 3.12.10` 与 `CPython 3.14.3` 上通过（详见 [实验说明与复查命令](../experiments/world_epistemics/README.md)）。其中，`compare_horizon_vs_tick_by_tick` 以保守条件 `horizon_steps < span` 且 `horizon_source_checks < span` 且全程无退回作为 `saves_work=True` 的判定门限，对「跳过优化是否真的省工」（[world-cases.md](../docs/continuity/world-cases.md#怎样比较优化方案)、[sleep.md](b02/sleep.md#这会怎样影响工程取舍)）的全部实测结果均由单元测试直接断言复现：

| 对照场景 | 时间跨度 | 逐拍参照步数 | 保守视界停靠数 | 保守视界源检查数 | 观察一致性 | 工程结论（是否应启用跳过） |
| --- | ---: | ---: | ---: | ---: | --- | --- |
| 夜间先溢水 `Basin(30, 50, 80)` | 80 拍 | 81 | 4（0, 30, 50, 80） | 3 | 甲见湿、天亮湿（与逐拍一致） | 省工且无因果偏差 |
| 检查后才溢水 `Basin(65, 50, 80)` | 80 拍 | 81 | 4（0, 50, 65, 80） | 3 | 甲见干、天亮湿（与逐拍一致；天亮懒算在此失败） | 省工且保住甲的盘前依据 |
| 无人观察独立排水（溢水 t=42，无甲） | 80 拍 | 81 | 3（0, 42, 80） | 2 | 排水在 t=42 触发（天亮懒算错推至 t=80） | 证明无观察者仍按时生效 |
| 稀疏单源 `Sparse100`（源在 t=120） | 100 拍 | 100 | 1 | 1 | 跳过至 t=100，无多余唤醒 | 显著省工（`saves_work=True`） |
| 双事件 `Mid2of80`（t=30, 50） | 80 拍 | 80 | 3 | 3 | 准确停靠 t=30, 50, 80 | 显著省工（`saves_work=True`） |
| 密集每拍触发 `Dense10`（10 源分落 t=1..10） | 10 拍 | 10 | 10 | **55** | 与逐拍一致 | **不省工**（`saves_work=False`），线性扫边界比逐拍更贵，应保留简单逐拍或改用最小堆索引 |
| 含未知边界 `Unk20`（1 未知源 + 1 已知源在 t=15） | 20 拍 | 20 | 20（全程退回；t=15 优先截停并退休逾期源） | **36** | 与逐拍一致 | **不省工**（`saves_work=False`），存在未知界时应直接停用跳过探测、回到逐拍直至下界恢复 |
| 源数过重 `Heavy12`（12 源跨 10 拍，停 2 次） | 10 拍 | 10 | 2 | **23** | 与逐拍一致 | **不省工**（`saves_work=False`），尽管停靠数 `2 < 10`，但边界检查数 `23 >= 10` 超过逐拍步数 |

**与更简单方案的对照**：当事件稀疏且来源数较少或可用优先队列维护静态定时源时，保守视界能把 80–100 拍压到 1–4 次停靠；但在高密度并发窗口或存在未知边界源时，每拍重复扫描全部源边界反而引入额外 $O(N)$ 检查开销。因此保守视界只能作为**有严格退回门限的可选加速层**，而不能取代逐事件核对作为正确性参照。

## 仍无法排除的解释与撤回条件

1. **主体接续仍未证明（`continuity_unproven`）**：即使 W1–W7、R1–R8、六段原件与独立名册守恒全部通过，一个持有完整旧档、唯一发令权与合法 `Permit` 的接替程序仍可交出逐字节相同的通过记录（[subject.md](../docs/continuity/subject.md)、R8、S5）。因此 [epistemic_matrix.py](../experiments/world_epistemics/epistemic_matrix.py) 与 [horizon.py](../experiments/world_epistemics/horizon.py) 在 `continuity_proven` 缺失或被遮蔽时显式输出 `continuity_unproven` 并拒绝代签——这只是诚实暴露缺口，**不等于找到了识别原决定者的充分判据**。
2. **认知与动机的边界**：`reconsideration_step` 只保证复议机会的显式归属、去重、避险让路与事实不篡改；它不解释乙为什么在乎屋顶、何时愿意重新同意，也不能替代尚未接入的本人推理过程（[C3/C4 缺口](../docs/README.md)）。
3. **有限合成场景与开放世界差距**：当前 `audit_roster_and_objects` 与 `safe_skip_until` 依赖出题者或调度器事先提供完整的独立名册与完整因果源集合。在开放世界里如何防止「漏注册一个新建的因果源」本身就需要单独的注册表不变式与静态检查，有限纸例无法自动外推为全覆盖证明。
4. **撤回条件**：若后续在真实世界内核集成中出现以下任一情形，应撤回或重写对应部件：
   - 出现任何未被 `CausalSource` 覆盖却能提前改变可见状态的隐式耦合；
   - `EntityOutcome` 在扩展动作类型后重新泄露他方私有信息或把物理受阻混写成个人拒绝；
   - 实际负载中绝大多数窗口因动态边界频繁退回，导致边界追踪净成本持续高于简单逐拍参照。

## Sources

[1] Fagin, R., Halpern, J. Y., Moses, Y., & Vardi, M. Y. (1995). *Reasoning About Knowledge*. The MIT Press (Bradford Books). ISBN 978-0262061629 (hc) / 978-0262562003 (pb). https://doi.org/10.7551/mitpress/5803.001.0001
[2] Lamport, L. (1978). Time, Clocks, and the Ordering of Events in a Distributed System. *Communications of the ACM*, 21(7), 558–565. https://doi.org/10.1145/359545.359563
[3] Chandy, K. M., & Misra, J. (1979). Distributed Simulation: A Case Study in Design and Verification of Distributed Programs. *IEEE Transactions on Software Engineering*, SE-5(5), 440–452. https://doi.org/10.1109/TSE.1979.230182
[4] Misra, J. (1986). Distributed Discrete-Event Simulation. *ACM Computing Surveys*, 18(1), 39–65. https://doi.org/10.1145/6462.6485
[5] Fujimoto, R. M. (1990). Parallel Discrete Event Simulation. *Communications of the ACM*, 33(10), 30–53. https://doi.org/10.1145/84537.84545
[6] Jefferson, D. R. (1985). Virtual Time. *ACM Transactions on Programming Languages and Systems (TOPLAS)*, 7(3), 404–425. https://doi.org/10.1145/3916.3988
