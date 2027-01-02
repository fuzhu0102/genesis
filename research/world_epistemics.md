# 共享世界中的证据接触账本、双向许可裁定与 fail-closed 保守因果视界

[主线工作地图](../docs/README.md) · [研究索引](README.md) · [现行架构总纲](../docs/architecture.md) · [有效决策](../docs/decisions/index.md) · [经历边沿对照 #57](experience_edges.md) · [独立检查](../experiments/world_epistemics/README.md)

> **证据口径声明**：本文严格区分三类内容——（1）已核实书目与标准定义的**文献引用**（未复现原论文实验或完整形式化证明）；（2）面向本仓库设计边界（[D06–D12](../docs/decisions/index.md)）并与 [经历边沿对照 #57](experience_edges.md) 互相对照的**第一性原理工程推导**；（3）基于纯 CPython 标准库与严格 D08 独立匿名合成夹具的**离线复现**（[epistemic_matrix.py](../experiments/world_epistemics/epistemic_matrix.py)、[horizon.py](../experiments/world_epistemics/horizon.py)、[test_world_epistemics.py](../experiments/world_epistemics/test_world_epistemics.py)）。**行为一致或测试通过不证明主体接续或主观体验，本文也不授予启动闭环或接入身份的权限。**

## 要解决什么问题，哪些反例推翻了朴素做法

[主线工作地图](../docs/README.md) 的 **D1**、[多方事实对照 W1–W7](../docs/continuity/world-cases.md)、[显式复议 R1–R8](../docs/continuity/reconsideration.md)、[睡眠夜间溢水反例](b02/sleep.md) 与 [经历边沿对照 #57](experience_edges.md) 共同暴露了共享世界设计中最容易越界的三类根本缺陷：

1. **世界越权替个体决定“相信什么”**：若把直接感官观察与已读他人消息混成单一 `known` 值，并用时间戳或 `event_id` 字典序裁出唯一胜者，就会发生两重越界——（a）本人亲眼看见 `wood=0`，随后读到他人声称 `wood=10` 的消息，旧账本竟让传闻覆盖了亲见；（b）同拍读到甲说 `wood=1`、丙说 `wood=0` 两条矛盾消息，调换两条记录的 `event_id` 竟会直接反转系统宣称的“已知值”。这正违背 [experience_edges.md 第一节](experience_edges.md#一听到三次就是三份证据吗) 的核心结论：设施只核对每条陈述的原件与派生，原件可以多个、未知或互相矛盾，**是否采信只能留给本人**。
2. **单方许可强塞实物交付**：旧版只核验交方（乙）许可就把木料记入接方（甲）名下，跳过接方发令与独立接收许可。这违背 [现行架构总纲](../docs/architecture.md)「涉及双方的交付须分别核对有效许可」与 [D07](../docs/decisions/index.md)：交方愿意给果子、接方沉默或只许可收木料时，既不能入账，也不能静默消耗交方许可。
3. **默认覆盖完整与空清单放行跳拍**：若时间跳拍优化默认 `coverage_complete=True` 或允许空来源 `sources=()` 直接跳拍，就暗中假设“未出现在来源表里的远方未发令个体（如船夫丙）不会发生变化”。这与 [sleep.md](b02/sleep.md) 的夜间溢水/无人观察独立排水装置反例、以及 [experience_edges.md 第四节](experience_edges.md#四两人都在想事谁先算完谁先看信)「已确认的空清单才允许空输入」直接矛盾。

## 文献依据与第一性原理重构

以下引用均核实了原始作者、期刊/出版社、卷期页码或 ISBN 及 DOI，用以锚定工程抽象的理论来源与适用边界，而非宣称对原论文作经验复现。

### 1. 从 S5 认知逻辑到非裁决式“证据接触账本”（D1、W4、R3、#57）

- **文献依据**：Fagin, Halpern, Moses 与 Vardi（1995）在 *Reasoning About Knowledge* 中以**解释系统（Interpreted Systems）**把全局状态 $r(m) = (s_e, s_1, \dots, s_n)$ 与个体局部状态 $r_i(m)$ 严格分离，刻画为何环境事实 $s_e$ 或他方状态 $s_j$ 不能直接构成个体 $i$ 的局部可知内容。[1]
- **为何必须突破 S5 真理性公理并改为证据接触账本**：经典 S5 逻辑满足 $K_i \varphi \to \varphi$，只适合描述无误差的直接局部状态观测，**不能把读到他人消息直接升级为客观事实**。结合 [experience_edges.md](experience_edges.md#一听到三次就是三份证据吗) 引用的逐陈述来源追溯原则，[epistemic_matrix.py](../experiments/world_epistemics/epistemic_matrix.py) 的 `evidence_at`（别名 `knowledge_at`）将系统 W/S 的职责严格收敛为**非裁决式接触账本（`EpistemicExposure`）**：
  - 严格分栏保留 `direct_observations`（本人亲眼所见）、`personal_receipts`（本人亲历回执）与 `received_claims`（本人已读的全部外来消息主张，逐条携带 `speaker`、`msg_id`、`sent_tick`、`delivered_tick`、`read_tick`、`claim_value`、`origin_provenance`）。
  - `exposure_status` 只输出结构化接触态：`no_exposure`、`direct_uncontested`、`claims_only_unverified`（哪怕多名说话人一致，只要没有直接亲历，`consensus_value` 一律为 `UNKNOWN`）、`conflicting_evidence`（多条消息互相矛盾，或消息与直接观察冲突时，`consensus_value` 一律为 `UNKNOWN`，`latest_direct_value` 仍完整保留亲见而不被传闻覆写）。
  - 规范排序严格把语义原件字段（`read_tick`、`delivered_tick`、`sent_tick`、`speaker`、`msg_id`、`claim_value`、`origin_provenance`）置于 `event_id` 之前，确保调换同拍两条矛盾消息的 `event_id` **零反转、零裁决**。
  - 同时，`commitment_stages_at` 保持 D1 六段原件分离（`spoken`、`delivered`、`read_by_recipient`、`matter_stance`、`fresh_permit`、`physical_transfer`），防倒签许可（要求 `at_tick >= permit.tick`）、隔离重复 `msg_id`/`permit_id`、强制校验 `resource_id` 与按 `(revision, tick, event_id)` 排序的表态。

### 2. 因果偏序、双向许可交付与跨簇改名不变性（W1–W6、#57 第三节）

- **文献依据**：Lamport（1978）定义了分布式事件「先于发生（happened-before, $\to$）」偏序关系与并发事件（$a \parallel b$），并指出将偏序扩展为全序需要显式确定性的平手打破规则。[2]
- **第一性原理重构**：
  - **双向独立许可（Problem 4A）**：[horizon.py](../experiments/world_epistemics/horizon.py) 的 `resolve_bridge_slot` 彻底移除单方 `transfer_resource`，改为交方 `transfer_give`（绑交方自己的 `PermitRecord(..., action="transfer_give", counterparty=receiver)`）与接方 `transfer_receive`（绑接方自己的 `PermitRecord(..., action="transfer_receive", counterparty=giver)`）双端匹配。接方未发令、许可失效或对象/品种/数量不符时，返回 `blocked_missing_counterparty_permit` 或 `blocked_counterparty_mismatch`，**双方库存与未成交方许可余量全部原封不动**。
  - **全阶段 `TieRule` 与延迟入账**：不仅桥孔冲突（W1），同船竞租（Phase 2B）、共享许可过闸（Phase 2C）与双向交付争用簇（Phase 2D）全部经显式 `TieRule` 仲裁；Phase 2D 将收款暂存 `incoming_credits`，待全部簇仲裁结束后统一入账，保证同拍转出严格只消耗拍初库存，消除上游改名（`e_b` vs `e_0`）导致的跨簇偏置。
  - **撤回与幂等（W5 / #57 第三节）**：与 [experience_edges.md 第三节](experience_edges.md#三本人喊停时哪一步还来得及撤) 对齐，区分发令呈交、核验结算、撤回生效顺序与不可逆已付代价；`(actor, op_id)` 采用无分隔符碰撞的规范 JSON 载荷指纹，同号同内容仅查询（未决保持 `pending_unknown`），同号异内容报 `op_id_conflict`。

### 3. 保守并行离散事件仿真（PDES）与 fail-closed 覆盖证书（`world-cases.md`、`sleep.md`、#57 第四节）

- **文献依据**：Chandy 与 Misra（1979）[3]、Misra（1986）[4] 及 Fujimoto（1990）[5] 建立的**保守前瞻界（conservative lookahead）**要求在推进时间前证实所有可能影响未来状态的上游通道均已给出下界；与之相对，Jefferson（1985）的 *Virtual Time* / Time Warp 依赖事后回滚与反消息消除迟到事件（straggler）。[6]
- **为何禁止乐观回滚且必须 fail-closed 认证覆盖**：
  - 按 [D06](../docs/decisions/index.md) 与 [sleep.md](b02/sleep.md)，世界只有一条活动历史，不得靠回滚经历或抹去甲盘前见过的干湿木料来事后修补。
  - 进一步呼应 [experience_edges.md 第四节](experience_edges.md#四两人都在想事谁先算完谁先看信)「已确认的空清单才允许空输入」，[horizon.py](../experiments/world_epistemics/horizon.py) 彻底移除 `coverage_complete=True` 默认值，要求 `safe_skip_until` 接收显式 **`HorizonCoverageCertificate`**（权威全员名册 `world_roster`、本次已覆盖集合 `covered_entities`、`environment_clocks_covered`、`in_flight_channels_covered`、以及默认 `False` 的 `zero_pending_sources_attested`）：
    1. 任何**已逾期因果源**（`earliest_tick <= now_tick`）最先在 `now_tick` 截停；
    2. 未交证书、名册为空、任一远方沉默未发令个体不在 `covered_entities`、环境时钟或传输通道未覆盖、或空来源 `sources=()` 未显式证实 `zero_pending_sources_attested=True`，一律 fail-closed 退回逐拍；
    3. 任一源范围不明（`scope_id` 为 `None` 或空白）或最早时刻不明（`earliest_tick is None`），同样全局退回逐拍；
    4. 仅当全部来源（含无人观察的环境溢水、独立排水装置、S3 内部装备耗尽、在途消息、许可到期与待生效撤回）均已覆盖、已证实、有范围且有界时，才推进至 $\min(\text{target\_tick}, \min_s \text{earliest\_tick}(s))$。

## 离线复现结果与开销对照（保守视界 vs 逐拍参照）

全部 45 项严格 D08 独立匿名合成测试已在 Windows x64 的 `CPython 3.12.10` 与 `CPython 3.14.3` 上通过（详见 [实验说明与复查命令](../experiments/world_epistemics/README.md)）。`compare_horizon_vs_tick_by_tick` 以保守条件 `horizon_steps < span` 且 `horizon_source_checks < span` 且全程无退回判定 `saves_work=True`，以下全部数字均由单元测试直接断言复现：

| 对照场景 | 覆盖证书 | 跨度 | 逐拍步数 | 视界停靠数 | 视界源检查数 | 工程结论 |
| --- | --- | ---: | ---: | ---: | ---: | --- |
| 夜间先溢水 `Basin(30, 50, 80)` | 全员覆盖（含下游丙） | 80 拍 | 81 | 4（0, 30, 50, 80） | 3 | 甲见湿、天亮湿，省工且无因果偏差 |
| 检查后才溢水 `Basin(65, 50, 80)` | 全员覆盖（含下游丙） | 80 拍 | 81 | 4（0, 50, 65, 80） | 3 | 甲见干、天亮湿（天亮懒算在此失败） |
| 夜间溢水（漏覆盖下游丙） | 缺 `e_c_downstream` | 80 拍 | 81 | **81（全程退回）** | 80 | **拒绝跳拍**，暴露未覆盖沉默个体 |
| 无人观察独立排水（溢水 t=42，无甲） | 全员覆盖 | 80 拍 | 81 | 3（0, 42, 80） | 2 | 排水准时在 t=42 触发（懒算错推至 t=80） |
| 稀疏单源 `Sparse100`（源在 t=120） | `zero_pending=False` | 100 拍 | 100 | 1 | 1 | 显著省工（`saves_work=True`） |
| 双事件 `Mid2of80`（t=30, 50） | `zero_pending=True` | 80 拍 | 80 | 3 | 3 | 显著省工（`saves_work=True`） |
| 双事件 `Mid2of80`（未证实零待定） | `zero_pending=False` | 80 拍 | 80 | 32（t=50 后退回） | 3 | **不省工**（空清单未证实即停止跳拍） |
| 密集每拍触发 `Dense10`（10 源 t=1..10） | `zero_pending=True` | 10 拍 | 10 | 10 | **55** | **不省工**（线性扫边界比逐拍更贵） |
| 含未知边界 `Unk20`（1 未知 + 1 在 t=15） | `zero_pending=True` | 20 拍 | 20 | 20（t=15 退休逾期源） | **36** | **不省工**（退回逐拍且边界轮询增耗） |
| 源数过重 `Heavy12`（12 源跨 10 拍） | `zero_pending=True` | 10 拍 | 10 | 2 | **23** | **不省工**（检查数 `23 >= 10`） |

**与更简单方案的对照**：当事件稀疏且能独立签发完备覆盖证书时，保守视界将 80–100 拍压至 1–4 次停靠；一旦漏覆盖任何个体、空清单未证实零待定源、存在未知下界或源数密集导致 `horizon_source_checks >= span`，应直接停用跳拍探测并退回简单逐拍参照。

## 仍无法排除的解释与撤回条件

1. **主体接续仍未证明（`continuity_unproven`）**：即使证据接触账本、双向许可、独立名册守恒与保守视界全部通过，持有完整档案与合法许可的接替者仍可交出逐字节相同的通过记录（[subject.md](../docs/continuity/subject.md)、R8、S5）。所有入口对 `continuity_proven` 均采 fail-closed 默认 `None` 并在遮蔽时输出 `continuity_unproven`——这只是诚实暴露缺口，不构成主体同一性的证明。
2. **心智权衡尚未接入**：`evidence_at` 把互相矛盾的消息和亲见原封不动交给个体，不替代心智层（系统 C）评估可信度、处理同源转述（#57）或形成个人关切（[C3/C4](../docs/README.md)）；`reconsideration_step` 永不自铸许可（`permit_granted=False`），只将复议机会与 `execution_eligible` 交还调用边界。
3. **覆盖证书本身的生成责任**：`HorizonCoverageCertificate` 消除了接口层的 fail-open 漏洞，但开放世界里如何通过静态注册表不变式防止调度器遗漏新建因果源，仍需在未来世界内核集成阶段另行验证。
4. **撤回条件**：若后续集成中出现（a）未注册隐式耦合先于视界改变可见状态、（b）双向交付在扩展新动作时重新引入单方强塞或改名偏置、（c）`EntityOutcome` 泄露隐藏对手身份、或（d）目标负载下边界追踪净成本持续高于逐拍参照，应撤回相应优化并退回逐事件参照。

## Sources

[1] Fagin, R., Halpern, J. Y., Moses, Y., & Vardi, M. Y. (1995). *Reasoning About Knowledge*. The MIT Press (Bradford Books). ISBN 978-0262061629 (hc) / 978-0262562003 (pb). https://doi.org/10.7551/mitpress/5803.001.0001
[2] Lamport, L. (1978). Time, Clocks, and the Ordering of Events in a Distributed System. *Communications of the ACM*, 21(7), 558–565. https://doi.org/10.1145/359545.359563
[3] Chandy, K. M., & Misra, J. (1979). Distributed Simulation: A Case Study in Design and Verification of Distributed Programs. *IEEE Transactions on Software Engineering*, SE-5(5), 440–452. https://doi.org/10.1109/TSE.1979.230182
[4] Misra, J. (1986). Distributed Discrete-Event Simulation. *ACM Computing Surveys*, 18(1), 39–65. https://doi.org/10.1145/6462.6485
[5] Fujimoto, R. M. (1990). Parallel Discrete Event Simulation. *Communications of the ACM*, 33(10), 30–53. https://doi.org/10.1145/84537.84545
[6] Jefferson, D. R. (1985). Virtual Time. *ACM Transactions on Programming Languages and Systems (TOPLAS)*, 7(3), 404–425. https://doi.org/10.1145/3916.3988
