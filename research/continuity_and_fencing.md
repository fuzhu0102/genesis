# 随机状态归属、按时点名册时间线与三层连续性证明边界研究

[主线工作地图](../docs/README.md) · [研究索引](README.md) · [现行架构总纲](../docs/architecture.md) · [设计边界 D06–D12](../docs/decisions/index.md) · [主体接续](../docs/continuity/subject.md) · [离线审计夹具与测试](../experiments/continuity_audit/README.md)

> **证据口径声明**：下文严格区分 **文献引用（Citation）**、**静态合成复现（Static Reproduction）** 与 **工程假设/待验推断（Hypothesis）**。本稿与配套的 [experiments/continuity_audit](../experiments/continuity_audit/README.md) 仅覆盖离线匿名合成检查，各部件测试严格独立取材（D08），不授权运行闭环世界、接入身份、复制活动个体或执行真实恢复。

## 1. 问题定位：J + O + E3 的四处工程与认识论缺口

[现行架构总纲](../docs/architecture.md)将「调度与持久化（J）」定义为**在一致边界保留全员状态、未决进度、在途动作、投递与随机状态**，将「观察与管理（O）」定义为**只读核对可见事实、版本和故障**。[D06 边界](../docs/decisions/index.md)与[第二轮设施对照](../experiments/b02/checkpoint.md)及后续交叉复核暴露出四项必须从第一性原理拆清的问题：

1. **隐蔽的随机流跨实体耦合（违反 D06 与[避坑指南第 7 条](../docs/pitfalls.md)）**：如果世界引擎共享单一顺序伪随机数生成器（例如全局 `random.Random(seed)`），上游实体甲多做一次随机抽取（或调度器调换实体求值顺序），50 格外从未与甲相遇的下游船夫丙的随机序列就会整体错位——在不触发任何交互的情况下改写丙的历史，也使按需/跳拍推迟计算破坏确定性。
2. **三项绝不能互相替代的独立问题（写权隔离 ≠ 计算停止 ≠ 主体接续）**：
   - 旧实例失去写权限（`storage_write_fenced`），
   - 旧实例计算真正停止（`compute_termination_attested`），
   - 主体得到连续接续（`e3_subject_continuity`），
   三者在因果与证据上彼此独立，不能用前一项替代证明后一项。
3. **跨时点共用单一静态名册会反噬 D06 防挑档约束**：在允许实体进入/离开、物件拆分/消耗/新生的世界里，若对不同拍号的所有快照共用一份静态名册（例如 `tick=5` 时的 `{A, B, C}`），当 `tick=7` 新增实体 `D` 后，`tick=8` 的合法完整档包含 `{A, B, C, D}` 会被旧名册误判为非法并淘汰，反而把过时的 `tick=5` 档批准为「最新合法完整档」。
4. **缺时点名册证据必须 fail-closed**：当权威名册日志只覆盖到 `tick=6` 时，无法判断 `tick=8` 快照是否完整合法；此时不得降级拿旧名册去裁决新快照，必须显式拒收并保留「覆盖未知」。

---

## 2. 缺口一：全局顺序 PRNG 的非干涉违例与计数器模式隔离

### 2.1 文献引用

- **Salmon, Moraes, Dror, & Shaw (2011)** 在 SC '11 提出**计数器模式伪随机数生成器（Counter-Based PRNG，如 Philox / Threefry / ARS）**[1]。传统顺序 PRNG 通过递归转移函数 $s_{i+1} = f(s_i)$ 推进状态，天然产生调用顺序耦合；计数器模式改为直接对 `(key, counter)` 施加无状态双射/密码学映射 $r = E_k(c)$，由此获得 $O(1)$ 随机定位、任意顺序求值无关以及极小状态表示。
- **Claessen & Pałka (2013)** 在 Haskell '13 证明了利用密码学哈希/分组密码构造**可分流伪随机数生成器（Splittable PRNG）**的严谨性质：只要将树路径或命名空间做无歧义编码后送入抗碰撞密钥哈希，不同分支流在计算上相互独立[2]。

### 2.2 静态复现与反例对比

在 [prng_isolation.py](../experiments/continuity_audit/prng_isolation.py) 与 [test_continuity_audit.py](../experiments/continuity_audit/test_continuity_audit.py) 中，我们复现了以下对照：

- **反例（`demonstrate_global_prng_coupling`）**：同一 `random.Random(20270102)` 下，上游实体 A 多抽 1 次、将求值顺序从 `(A, C)` 换为 `(C, A)`，或在跳拍前由其他实体抽取，实体 C 的输出立即全部改变。此外，Mersenne Twister 状态序列化（`getstate()`）体积超过 4,000 字节，且无法在不逐拍空转的情况下对齐跳拍。
- **对照实现（`ScopedPRNG`）**：以世界种子派生的 `HMAC-SHA256` 密钥为键，对**定长前缀编码（Length-Prefixed Canonical Framing）**的元组
  $$(\text{domain\_tag},\ \text{scope\_kind},\ \text{scope\_id},\ \text{channel},\ \text{logical\_tick},\ \text{draw\_index},\ \text{sub\_block})$$
  求摘要。
  - **零跨实体干涉**：实体 A 在 `perception` / `recall` 频道额外抽取 0、1、37、250 次，实体 C 的 `uint64`、53 位 IEEE-754 均匀浮点数与无偏区间整数均逐比特一致。
  - **求值顺序无关、跳拍不变与跨版本一致**：逆序评估各实体与区域流、让沉默实体 C 从 tick 0 直跳 tick 100，或在 CPython 3.12 与 3.14 上核对已知答案向量，均逐比特一致。
  - **原子游标推进与边界防护**：`ScopedStream` 先完成计算与参数校验再递增 `draw_index`，校验异常绝不污染游标；`2**64 - 1` 处最后一次合法抽取正常返回并置 `exhausted=True`；长度前缀消除拼接碰撞；单流游标 JSON `< 200` 字节。

### 2.3 工程假设与适用边界

- **适用前提**：所有随机源必须显式归属于 `entity`、`region` 或 `world_event` 并绑定逻辑拍号；调用方不得在同一 `(scope, tick, channel)` 下回退 `draw_index`。
- **不能解决的问题**：计数器 PRNG 只消除**随机源隐式耦合**，不解决多主体同时争用同一共享资源时的顺序裁决（那属于 W 共同结算与固定规则）；也不能替代外部真实随机源的录制与重放。

---

## 3. 缺口二：三项独立证明边界——写权隔离 ≠ 计算停止 ≠ 主体接续

### 3.1 文献引用

- **Gray & Cheriton (1989)** 在 SOSP '89 提出**租约（Leases）**，利用有界时间授权容错，但明确指出其正确性依赖时钟漂移上界与超时前终止假定[3]。
- **Ongaro & Ousterhout (2014)** 在 USENIX ATC '14 的 Raft 论文中将单调递增的**任期号（`currentTerm`）**作为逻辑时钟：任何节点收到更小任期号的请求必须立即拒收，从而阻止失联后恢复的旧主节点污染状态机[4]。
- **Kleppmann (2016)** 在 *How to do distributed locking* 中以经典反例说明为何**仅靠租约锁不安全**：客户端 A 持有租约后遭遇长时间 GC 停顿或 VM 冻结，租约过期后客户端 B 获取锁并写入存储；客户端 A 恢复后不知自己暂停过，继续发出写入覆盖 B 的结果[5]。即便在写入前检查「我是否仍持有锁」，停顿仍可能发生在检查与写入之间的 **TOCTOU** 间隙，因此必须由存储服务端原子校验严格递增的 **Fencing Token**。

### 3.2 创世计划的三层非互替边界

在普通分布式存储中，拦住僵尸写入往往就够了；但在创世计划的 [D06 边界](../docs/decisions/index.md)下（*「只要两个实例可以各自演化，就按不同个体对待……只有一个实例在运行，还不足以证明它承接了原来的过程」*），必须把三件事硬拆成三个并列的一级显式字段，**任何一项都不能推出下一项**：

| 一级字段 | 回答什么问题 | 工程实现与核验依据 | 为什么不能替代下一项 |
| --- | --- | --- | --- |
| **`storage_write_fenced: bool`** | 旧实例是否已失去向共同账本写入的权限？ | `FencedStore` 在 SQLite `BEGIN IMMEDIATE` 事务与单调/追加写不可变触发器下校验 `(epoch, tick, holder_id, acquired_at_tick, lease_ttl_ms, parent_digest)`，`audit_summary()` 重算全链帧摘要；`DisasterGate` 要求独立的 `StorageFenceAttestation` 且无分叉/无 `epoch` 倒退。 | 存储拒收写入**不能阻止**被冻结的旧进程在苏醒后、触达存储前在内存中独立推进若干步未提交计算（计算侧僵尸分叉）。 |
| **`compute_termination_attested: bool`** | 是否存在覆盖至最高已知 `epoch` 的外部独立终止证明，确认旧进程计算已停？ | `FencedStore` 仅在发生至少一次交接、**全部**交接均携带有效 `TerminationAttestation` 且账本无篡改时才置 `True`（建库初期或无证明接管均为 `False`，零 fail-open）；`DisasterGate` 在冷重启与灾损恢复中独立核验覆盖至 `max_known_epoch` 的 `TerminationAttestation`（同进程内存暂停未发生进程终止，恒为 `False`）。 | 即使旧进程确已物理停电且全局只有一个活动实例，也无法排除「新实例只是读完档案的继任者」假说。 |
| **`e3_subject_continuity: Literal['continuity_unproven']`** | 主观连续性或原决定过程是否延续？ | `FencedStore.audit_summary()`、`DisasterAuditDecision` 与 `ContinuityAssessment` 均将其固定为 `'continuity_unproven'`，并附带 `non_substitutable_boundaries` 与具体 `epistemic_factors`（`disaster_loss_gap`、`original_process_continuity_absent`、`substrate_or_model_changed:<id>` 等）。 | 认识论终点：测试通过、哈希一致、唯一实例、甚至同进程暂停均不构成主观同一性证明。 |

### 3.3 静态复现结果

在 [fencing.py](../experiments/continuity_audit/fencing.py) 与 [test_continuity_audit.py](../experiments/continuity_audit/test_continuity_audit.py) 中，两组独立测试（互不传递输出）验证了：
- `FencedStore` 在无证明接管下准确产出 `storage_write_fenced=True`、`compute_termination_attested=False`、`e3_subject_continuity='continuity_unproven'`；在有证明接管下产出 `storage_write_fenced=True`、`compute_termination_attested=True`、`e3_subject_continuity='continuity_unproven'`；在离线篡改 SQLite `holder_id` / `attestation_json` / `parent_digest` 后，前两项均立刻翻转回 `False`。
- `DisasterGate` 完整测试了 `(storage_write_fenced, compute_termination_attested)` 的全部四种组合 `(False, False)`、`(True, False)`、`(False, True)`、`(True, True)`：任一必要工程证明缺失均返回 `verdict='rejected'`，即使两者皆 `True` 时 `e3_subject_continuity` 仍恒定为 `'continuity_unproven'`。

---

## 4. 缺口三与四：按时点权威名册时间线（`PopulationTimeline`）与 D06 灾损门禁

### 4.1 文献引用与动态世界反例

- **Chandy & Lamport (1985)** 指出一致全局快照除各节点局部状态外，必须同时捕获截断时刻的在途信道消息（对应在途动作与待投递消息）[6]。
- [离线首轮 wave01](../experiments/b02/wave01.md) 与 [E1 / E2](../docs/progress/topics.json) 进一步表明，不能让快照自己汇报的实体或物件列表自证完整——必须以独立于快照之外的权威名册核对沉默、未发令、未出场个体与物件去向。
- **为什么单一静态名册会破坏 D06**：假设世界在 `tick=5` 存在实体 `{A, B, C}` 并生成合法完整快照 `s5`，在 `tick=7` 新增实体 `D`（或在 `tick=6` 将 `timber_raw` 拆分为 `plank_01`、`plank_02`、在 `tick=7` 有实体离开）并生成 `tick=8` 的合法完整快照 `s8`。如果门禁对 `s5` 与 `s8` 共用同一份静态名册 `{A, B, C}`：
  - `s8` 因多出 `D` 而被误判为 `incomplete_entity_roster` 并被剔除；
  - 门禁进而将 `latest_valid_tick` 误算为 `5`，**放行过时早档 `s5` 冒充最新合法完整档**！

### 4.2 第一性原理重构：`PopulationTimeline` 与严格 Fail-Closed 门禁

[fencing.py](../experiments/continuity_audit/fencing.py) 彻底移除单一静态名册参数，改为引入按逻辑拍号单调生效的 **`PopulationTimeline(epochs: tuple[PopulationEpoch, ...], covered_through_tick: int)`**：

1. **逐拍精确核对**：核对 `available_snapshots` 中的每一份快照 `snap` 时，必须按 **`snap.tick`** 查询 `timeline.expected_at(snap.tick)` 取得当时生效的 `PopulationEpoch(effective_tick, entities, objects, provenance)`，分别核验该拍全员（含沉默/非活跃个体）与全量物件，防止快照自删实体自洽过关。
2. **缺时点覆盖严格 fail-closed**：只要任意快照的 `snap.tick` 早于 `timeline.earliest_tick` 或超出 `timeline.covered_through_tick`，`expected_at(snap.tick)` 返回 `None`；门禁立即记录 `roster_coverage_unknown_at_tick` 与 `uncovered_ticks` 并返回 `verdict='rejected'`——**绝不拿旧拍名册淘汰新拍快照，绝不默许旧档冒充最新完整档**。确需表达「窗口内人口与物件冻结不变」时，亦必须通过 `PopulationTimeline.frozen_window(start_tick, covered_through_tick, ...)` 明示有限覆盖区间与来源。
3. **D06 全部硬规则联立校验**：
   - **禁止按结局挑档**：动态增人后 `s8` 按 tick-8 名册合法完整，挑早档 `s5` 触发 `cherry_picking_earlier_snapshot`；若更新的快照确已损坏（`complete=False` 或摘要校验失败）且已被不可恢复证明核查，则最新合法完整档 `s8` 可通过工程审计。
   - **禁止损毁、存储头领先或高 `epoch` 残留伪装正常暂停**：`normal_pause_resume` 下严格要求 `StorageFenceAttestation.head_tick == candidate.tick`（若 `head_tick > candidate.tick` 立即以 `storage_head_ahead_of_candidate` + `lossy_disguised_as_normal_pause` 拒收），且出现更高 `tick` 或更高 `epoch`（含同拍高 `epoch` 损坏快照）、同拍未消解制品或任何 `IrreversibilityAttestation` 均拒收；冷重启缺少 `predecessor_termination` 拒收；同进程连续暂停附带 `predecessor_termination` 或更换模型均判矛盾拒收。
   - **禁止局部回退、混拍、跨世界拼接、分叉与 `epoch` 倒退**：逐一拦截 `partial_rollback_forbidden`、`mixed_tick_entity_state`、`inconsistent_world_seed_across_snapshots`、`divergent_history_at_same_tick`、`non_monotonic_epoch_across_snapshots`；同拍分叉或跨拍 `epoch` 倒退同时将 `storage_write_fenced` 强制置 `False`。
   - **灾损证明完整覆盖**：要求强类型 `IrreversibilityAttestation` 满足 `lost_from_tick > candidate.tick` 且 `lost_from_tick >= max(max_known_tick, sfa.head_tick)`，覆盖所有 `(tick, epoch) >= (candidate.tick, candidate.epoch)` 或更高 `epoch` 的非候选制品，并携带无冲突且覆盖至 `max_known_epoch` 的强类型 `TerminationAttestation`（若冲突则 `compute_termination_attested=False`）与 `StorageFenceAttestation`。

---

## 5. 失败与撤回判据及仍未解决的问题

### 5.1 什么结果会推翻本方案

- 若在相同逻辑拍下发现任一实体随机抽样、实体排序或暂停位置会改变另一独立实体的随机流，撤回 `ScopedPRNG`。
- 若 `FencedStore` 接受过时/伪造 `epoch` 或篡改租约元数据、未能检出离线账本/证明篡改，或把无终止证明的接管/未交接初态标为 `compute_termination_attested=True`，撤回 `FencedStore`。
- 若 `DisasterGate` 拿错位拍号名册淘汰合法新档、在 `PopulationTimeline` 覆盖不足时放行旧档、将三层非互替边界混为一谈，或任何路径输出 `'continuity_proven'`，撤回 `DisasterGate`。

### 5.2 仍未解决的开放问题（待后续阶段研究）

1. **权威 `PopulationTimeline` 的生成与防篡改归属**：本夹具解决了审计门禁如何按时点消费 `PopulationTimeline` 并在缺证时 fail-closed，但真实运行世界（W）如何产生与主账本独立、不可由故障节点伪造的人口/物件变更时间线，仍待 W + O 接口设计。
2. **物理层与虚拟化层的不可伪造 STONITH 证明**：如何用带外电源/容器编排/硬件签名防止「假称旧进程已死」的误报，仍待系统运维层设计。
3. **多节点共识与掉电刷盘语义**：单机 SQLite `PRAGMA synchronous=FULL` 不构成跨机房共识，也无法绕过禁用写屏障的存储硬件谎报 `fsync` 成功。
4. **跨拍异步思考时的 Chandy-Lamport 截断边界**：一次跨多拍思考中途发生外部来讯或正常暂停时，如何界定「未决推理中间态」与「在途通道消息」的精确边界，须与心智运行时（C）及共同结算（W）对齐后再验。
5. **E3 的根本判据**：在写权隔离、计算停止、存储完整与行为一致全部满足的条件下，除了诚实标注 `continuity_unproven` 并细分工程层级外，是否存在可独立于自述之外的因果区分证据，仍属开放研究问题（见 [docs/continuity/subject.md](../docs/continuity/subject.md)）。

---

## Sources

[1] Salmon, J. K., Moraes, M. A., Dror, R. O., & Shaw, D. E. (2011). *Parallel Random Numbers: As Easy as 1, 2, 3*. In *SC '11: Proceedings of 2011 International Conference for High Performance Computing, Networking, Storage and Analysis*, ACM. https://doi.org/10.1145/2063384.2063405

[2] Claessen, K., & Pałka, M. H. (2013). *Splittable Pseudorandom Number Generators using Cryptographic Hashing*. In *Proceedings of the 2013 ACM SIGPLAN Symposium on Haskell (Haskell '13)*, ACM. https://doi.org/10.1145/2503778.2503784

[3] Gray, C. G., & Cheriton, D. R. (1989). *Leases: An Efficient Fault-Tolerant Mechanism for Distributed File Cache Consistency*. In *Proceedings of the 12th ACM Symposium on Operating Systems Principles (SOSP '89)*, ACM. https://doi.org/10.1145/74850.74870

[4] Ongaro, D., & Ousterhout, J. (2014). *In Search of an Understandable Consensus Algorithm*. In *2014 USENIX Annual Technical Conference (USENIX ATC '14)*. https://www.usenix.org/conference/atc14/technical-sessions/presentation/ongaro (PDF: https://www.usenix.org/system/files/conference/atc14/atc14-paper_ongaro.pdf)

[5] Kleppmann, M. (2016). *How to do distributed locking*. Published February 8, 2016. https://martin.kleppmann.com/2016/02/08/how-to-do-distributed-locking.html

[6] Chandy, K. M., & Lamport, L. (1985). *Distributed Snapshots: Determining Global States of Distributed Systems*. *ACM Transactions on Computer Systems (TOCS)*, 3(1), 63–75. https://doi.org/10.1145/214451.214456
