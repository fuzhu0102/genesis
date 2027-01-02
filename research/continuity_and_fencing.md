# 随机状态归属、单调隔离令牌与 D06/E3 灾损边界研究

[主线工作地图](../docs/README.md) · [研究索引](README.md) · [现行架构总纲](../docs/architecture.md) · [设计边界 D06–D12](../docs/decisions/index.md) · [主体接续](../docs/continuity/subject.md) · [离线审计夹具与测试](../experiments/continuity_audit/README.md)

> **证据口径声明**：下文严格区分 **文献引用（Citation）**、**静态合成复现（Static Reproduction）** 与 **工程假设/待验推断（Hypothesis）**。本稿与配套的 [experiments/continuity_audit](../experiments/continuity_audit/README.md) 仅覆盖离线匿名合成检查，不授权运行闭环世界、接入身份、复制活动个体或执行真实恢复。

## 1. 问题定位：J + O + E3 的三处工程与认识论缺口

[现行架构总纲](../docs/architecture.md)将「调度与持久化（J）」定义为**在一致边界保留全员状态、未决进度、在途动作、投递与随机状态**，将「观察与管理（O）」定义为**只读核对可见事实、版本和故障**。[D06 边界](../docs/decisions/index.md)与[第二轮设施对照](../experiments/b02/checkpoint.md)则明确留出三项尚未收口的问题：

1. **隐蔽的随机流跨实体耦合（违反 D06 与[避坑指南第 7 条](../docs/pitfalls.md)）**：如果世界引擎共享单一顺序伪随机数生成器（例如全局 `random.Random(seed)`），上游实体甲多做一次随机抽取（或调度器调换实体求值顺序），50 格外从未与甲相遇的下游船夫丙的随机序列就会整体错位——在不触发任何交互的情况下改写丙的历史，也使按需/跳拍推迟计算破坏确定性。
2. **「只禁写入不够」的双重分脑问题**：[b02/checkpoint.md](../experiments/b02/checkpoint.md)指出，*「实际交接还要排除历任实例恢复独立运算的可能，只禁写入不够。」* 历史上 [Frame 01 的 Journal](../experiments/frame01/boundary.py) 仅核对 `(previous.tick, snapshot)`，既无单调递增的隔离令牌（Fencing Token），也未区分**存储层写入拒收**与**计算侧僵尸演化窗口**。
3. **灾损恢复的证据门禁与 E3 认识论诚实边界**：D06 明确发问：*「怎样证明较新进度不可恢复、存档覆盖完整、旧实例不会再推进，仍待研究。」* 同时又划定硬红线：*「只有一个实例在运行，还不足以证明它承接了原来的过程。」* 必须把工程可以核验的完整性与防分脑边界，和工程**不能**证明的主观连续性（E3）彻底分开。

---

## 2. 缺口一：全局顺序 PRNG 的非干涉违例与计数器模式隔离

### 2.1 文献引用

- **Salmon, Moraes, Dror, & Shaw (2011)** 在 SC '11 提出**计数器模式伪随机数生成器（Counter-Based PRNG，如 Philox / Threefry / ARS）**[1]。传统顺序 PRNG 通过递归转移函数 $s_{i+1} = f(s_i)$ 推进状态，天然产生调用顺序耦合；计数器模式改为直接对 `(key, counter)` 施加无状态双射/密码学映射 $r = E_k(c)$，由此获得 $O(1)$ 随机定位、任意顺序求值无关以及极小状态表示。
- **Claessen & Pałka (2013)** 在 Haskell '13 证明了利用密码学哈希/分组密码构造**可分流伪随机数生成器（Splittable PRNG）**的严谨性质：只要将树路径或命名空间做无歧义编码后送入抗碰撞密钥哈希，不同分支流在计算上相互独立[2]。

### 2.2 静态复现与反例对比

在 [prng_isolation.py](../experiments/continuity_audit/prng_isolation.py) 与 [test_continuity_audit.py](../experiments/continuity_audit/test_continuity_audit.py) 中，我们复现了以下对照：

- **反例（`demonstrate_global_prng_coupling`）**：同一 `random.Random(20270102)` 下，上游实体 A 多抽 1 次，或将求值顺序从 `(A, C)` 换为 `(C, A)`，实体 C 的输出立即全部改变（`corrupted_by_extra_draw=True`、`corrupted_by_eval_order=True`）。此外，Mersenne Twister 状态序列化（`getstate()`）体积超过 4,000 字节，且无法在不逐拍空转的情况下对齐跳拍。
- **对照实现（`ScopedPRNG`）**：以世界种子派生的 `HMAC-SHA256` 密钥为键，对**定长前缀编码（Length-Prefixed Canonical Framing）**的元组
  $$(\text{domain\_tag},\ \text{scope\_kind},\ \text{scope\_id},\ \text{channel},\ \text{logical\_tick},\ \text{draw\_index},\ \text{sub\_block})$$
  求摘要。
  - **零跨实体干涉**：实体 A 在 `perception` / `recall` 频道额外抽取 0、1、37、250 次，实体 C 的 `uint64`、53 位 IEEE-754 均匀浮点数与无偏区间整数均逐比特一致。
  - **求值顺序无关与跳拍不变**：逆序评估各实体与区域流、或让沉默实体 C 直接从 tick 0 跳至 tick 100，均与逐拍推进产生逐比特相同的结果。
  - **防拼接碰撞**：长度前缀确保 `("a|b", "c")`、`("a", "b|c")`、`("ab", "c")` 永不冲突。
  - **无偏整数不污染游标**：`randint_at` 的拒绝采样重试落在内部 `sub_block` 上，外部 `draw_index` 严格加 1，不因某次范围变化扰动下一次抽取。
  - **极小可审计游标**：单流状态仅为 `PRNGCursor(scope_kind, scope_id, channel, tick, draw_index)`（JSON `< 200` 字节），全员游标经 `PRNGCursorLedger` 排序归一化后生成单一 SHA-256 摘要，直接纳入整世界快照清单。

### 2.3 工程假设与适用边界

- **适用前提**：所有随机源必须显式归属于 `entity`、`region` 或 `world_event` 并绑定逻辑拍号；调用方不得在同一 `(scope, tick, channel)` 下回退 `draw_index`（`ScopedStream.advance_to_tick` 禁止拍号倒退）。
- **不能解决的问题**：计数器 PRNG 只消除**随机源隐式耦合**，不解决多主体同时争用同一共享资源时的顺序裁决（那属于 W 共同结算与固定规则）；也不能替代外部真实随机源的录制与重放。

---

## 3. 缺口二：单调隔离令牌（Fencing Token）与计算侧僵尸分叉

### 3.1 文献引用

- **Gray & Cheriton (1989)** 在 SOSP '89 提出**租约（Leases）**，利用有界时间授权容错，但明确指出其正确性依赖时钟漂移上界与超时前终止假定[3]。
- **Ongaro & Ousterhout (2014)** 在 USENIX ATC '14 的 Raft 论文中将单调递增的**任期号（`currentTerm`）**作为逻辑时钟：任何节点收到更小任期号的请求必须立即拒收，从而阻止失联后恢复的旧主节点污染状态机[4]。
- **Kleppmann (2016)** 在 *How to do distributed locking* 中以经典反例说明为何**仅靠租约锁不安全**：客户端 A 持有租约后遭遇长时间 GC 停顿或 VM 冻结，租约过期后客户端 B 获取锁并写入存储；客户端 A 恢复后不知自己暂停过，继续发出写入覆盖 B 的结果[5]。Kleppmann 进一步指出，在写入前检查「我是否仍持有锁」同样无效，因为停顿可能发生在检查之后、发出写入之前的 **TOCTOU（Time-of-Check to Time-of-Use）** 间隙。因此必须由锁服务发放严格递增的 **Fencing Token**，并由**存储服务端原子校验并拒收更小的 Token**。

### 3.2 关键推进：为何在创世计划中「只禁写入不够」？

在传统数据库或分布式文件系统中，只要存储层用 Fencing Token 拦住旧客户端的写入，外部数据就不会损坏——客户端在内存中多算了几毫秒通常无关紧要。

但在创世计划的 [D06 边界](../docs/decisions/index.md)下，约束远比普通数据库严格：

> 「只要两个实例可以各自演化，就按不同个体对待。静态备份可以保留，禁止让活动个体分叉。」

如果旧宿主实例（`epoch=1`）因冻结超时被新实例（`epoch=2`）接管后再次苏醒，在内存中继续推进了若干步心智或世界计算，哪怕它最终提交时被存储层用 `epoch=1 < 2` 干净拒收，**一段未经授权的并行演化（计算侧僵尸分叉）在内存中已经发生**。

### 3.3 静态复现：两层隔离的分开建模

在 [fencing.py](../experiments/continuity_audit/fencing.py) 的 `FencedStore` 中，我们将这两层保障显式拆开，并在 SQLite（`PRAGMA foreign_keys=ON`、`PRAGMA synchronous=FULL`、`BEGIN IMMEDIATE`）离线夹具中复现：

| 层次 | 机制 | 能保证什么 | 不能保证什么 |
| --- | --- | --- | --- |
| **第一层：存储写隔离（Storage Write Fence）** | `lease_meta` 原子递增 `epoch` 并辅以 SQLite 单调性与 `history`/`epoch_handoffs` 追加写不可变触发器；`commit_tick` 在单事务内校验 `token.epoch == active_epoch`、`holder_id`、租约元数据（`acquired_at_tick`/`lease_ttl_ms`）、拍号连续且 `parent_digest == head_digest`；帧摘要绑定 `holder_id`，`audit_summary()` 重算全链校验。 | 确定性拒收僵尸旧实例的同拍与后续拍写入（`stale_fencing_token`）、伪造未来令牌（`forged_future_fencing_token`）、篡改租约元数据（`mismatched_lease_metadata`）、重复/跳拍与父摘要失配；SQLite 事务内故障触发原子回滚，并可检出离线篡改账本。 | 无法阻止被暂停的旧进程在苏醒后、触达存储前，在本地内存中推进一段未提交的并行演化。 |
| **第二层：计算侧终止门禁（Compute-Side Termination Fence）** | `acquire_lease` 显式核验针对上一任 `(previous_epoch, previous_holder_id)` 的 `TerminationAttestation`（如干净停机回执、OS 进程回收、容器销毁回收或 PDU 电源隔离）；`check_pre_step_fence` 仅作客户端预检并显式标注 TOCTOU 警告。 | 在 `require_termination_attestation=True` 模式下，未取得可验证的历任实例终止证据前直接阻断接管，把计算侧分叉窗口显性化而非掩盖。 | 离线代码本身无法代替宿主操作系统的进程管理或机房硬件 STONITH；若外部提交伪造的终止回执，仅靠软件账本无法核实物理断电。 |

测试复现结果（见 [test_continuity_audit.py](../experiments/continuity_audit/test_continuity_audit.py)）：
- 无终止证明的接管下，僵尸 `epoch=1` 的两次提交（同拍与读新头后推下一拍）均被拒收，`storage_split_brain_prevented=True`，同时 `audit_summary()` 明确暴露 `unattested_zombie_compute_window=True` 与 `unattested_handoff_epochs=(2,)`。
- 开启严格模式后，无证明或错配 `holder_id` 均触发 `FencingError`；补齐有效 `TerminationAttestation` 后才允许推进至 `epoch=2`，且 `unattested_zombie_compute_window=False`。
- 在临时磁盘 SQLite 文件上通过触发器在 `INSERT INTO history` 之后、`UPDATE lease_meta` 之前注入异常，重新打开文件核对，确认两表均原子回滚至 tick 1。

---

## 4. 缺口三：D06 灾损恢复门禁与 E3 认识论诚实边界

### 4.1 一致截断与独立覆盖清单（引用与设计依据）

**Chandy & Lamport (1985)** 在分布式快照算法中指出，一致全局状态不仅包含每个进程的局部状态，还必须包含截断时刻**仍在通信信道中的在途消息（channel state）**[6]。对照创世计划的[架构总纲](../docs/architecture.md)与 E1/E2 问题：
- 仅靠快照自己记录的实体列表无法发现漏人（[离线首轮 wave01](../experiments/b02/wave01.md) 与 [E1](../docs/progress/topics.json) 均指出，不能让日志自证没有遗漏未出场或沉默实体）。
- 因此 `WorldSnapshotManifest` 强制同时校验：
  1. 完整提交标记（`complete=True`）与全字段 SHA-256 摘要（`verify_manifest_digest`）；
  2. **独立于快照之外的权威实体名册 `authoritative_roster`**（必须覆盖全部活跃与沉默/非活跃/未交互个体，杜绝快照自删实体后自洽通过）；
  3. **独立权威物件清单 `authoritative_objects`**（对应 E2 木料/桥/船等物件核对）；
  4. **拍号一致性**（所有实体记录的 `tick` 必须严格等于快照整世界 `tick`，禁止混拍）；
  5. **在途消息摘要（`in_flight_messages_digest`）与全员 PRNG 游标账本摘要（`prng_ledger_digest`）**。

### 4.2 D06 硬规则的只读审计复现

[fencing.py](../experiments/continuity_audit/fencing.py) 中的 `DisasterGate.evaluate_recovery` 为纯只读审计器（不含任何回档、复活或世界运行接口），对每条 D06 硬约束给出可复核的拒绝判据：

1. **禁止按结局挑档**：若 `available_snapshots` 中存在比候选更新的**合法完整**整世界快照，则拒收（`cherry_picking_earlier_snapshot`）；反之，若更新的快照已损坏或未写完（`complete=False` 或摘要校验失败），且不可恢复证明覆盖了该损坏制品，则允许将最新合法完整快照评为 `admissible_for_audit`。
2. **禁止把存档失败或高 `epoch` 残留伪装成正常暂停**：在 `normal_pause_resume` 模式下，只要存在任何高于候选拍号或高于候选 `epoch`（含同拍更高 `epoch` 损坏快照）的已知快照、同拍未消解制品或任何非空不可恢复证明，均立即拒收（`lossy_disguised_as_normal_pause` / `higher_epoch_artifact_present`），呼应 D06「存档未能完成时，不得退回旧档冒充无损接续」。
3. **禁止局部回退、混拍、跨世界拼接与矛盾声明**：`scope != 'whole_world'`、`selected_entities` 为真子集、实体拍号不一致、有效快照间 `world_seed_digest` 不一致、或宣称 `original_process_continuous=True` 却更换任一实体模型均直接拒收。
4. **禁止无证灾损与同拍分叉**：灾损模式必须提供强类型的 `IrreversibilityAttestation`（满足 `lost_from_tick > candidate.tick` 且 `lost_from_tick >= max_known_tick`，并列出所有 `(tick, epoch) >= (candidate.tick, candidate.epoch)` 或更高 `epoch` 的非候选制品）和强类型且覆盖至**已知最高 `epoch`** 的 `TerminationAttestation`；若同一拍出现两份摘要不同的合法完整快照，判定为历史分叉（`divergent_history_at_same_tick`）并拦截上报。

### 4.3 E3 认识论诚实边界：工程可证 vs 工程不可证

严格遵循 [D06](../docs/decisions/index.md)、[主体接续研究稿](../docs/continuity/subject.md) 与 [AGENTS.md](../AGENTS.md)（「行为相似或测试通过不能证明身份连续或主观体验」），本设计把**工程门禁结果（`verdict`）**与**主体连续性状态（`e3_status`）**硬解耦：

| 维度 | 工程门禁能证明什么（`verdict` / `audit_summary`） | 工程门禁**不能**证明什么（`e3_status`） |
| --- | --- | --- |
| **随机源（`ScopedPRNG`）** | 相同规则、输入与种子下，无跨实体干扰、顺序无关、跳拍与暂停前后逐比特等价。 | 不能证明跨暂停后仍是同一主观体验者。 |
| **存储与交接（`FencedStore`）** | 单一线性提交历史、过时 `epoch` 被原子拒收、是否暴露无终止证明的僵尸计算窗口。 | 唯一活动实例不能证明它承接了原决定过程。 |
| **整世界恢复审计（`DisasterGate`）** | 未按结局挑档、未漏沉默实体或物件、未混拍、较新进度不可恢复与旧实例终止已有独立记录、可检测模型版本指纹是否变更。 | 无论冷读档、灾损恢复、更换推理模型，甚至同进程内存暂停，存储与哈希完整性均无法排除「读完档案的继任者」假说；因此 `classify_continuity` **恒定输出 `e3_status = 'continuity_unproven'`**，并逐项记录 `disaster_loss_gap`、`original_process_continuity_absent`、`substrate_or_model_changed:<id>` 及 `storage_integrity_cannot_prove_subjective_identity`。 |

---

## 5. 失败与撤回判据及仍未解决的问题

### 5.1 什么结果会推翻本方案

- 若在相同逻辑拍下发现任一实体随机抽样、实体排序或暂停位置会改变另一独立实体的随机流，撤回 `ScopedPRNG`。
- 若 `FencedStore` 在任意竞态或故障注入下接受过时 `epoch` 或破坏原子性，或将无终止证明的接管报告为无僵尸计算风险，撤回 `FencedStore`。
- 若 `DisasterGate` 放行挑档、损毁伪装正常暂停、单人回退、混拍、自证漏人或漏验高 `epoch` 终止证明，或任何路径输出 `'continuity_proven'`，撤回 `DisasterGate`。

### 5.2 仍未解决的开放问题（待后续阶段研究）

1. **物理层与虚拟化层的不可伪造 STONITH 证明**：本夹具验证了 `TerminationAttestation` 的结构与 epoch 匹配，但真实部署中如何用带外电源/容器编排/硬件签名防止「假称旧进程已死」的误报，仍待系统运维层设计。
2. **多节点与掉电刷盘的真实存储语义**：单机 SQLite `PRAGMA synchronous=FULL` 不构成跨机房高可用共识，也不能绕过禁用屏障（write-barrier off）的廉价存储硬件谎报 `fsync` 成功。
3. **跨拍异步思考时的 Chandy-Lamport 截断边界**：当某实体一次显式思考跨越多个世界拍、且思考中途发生外部来讯或正常暂停时，如何界定「未决推理中间态」与「在途通道消息」的精确边界，需要与心智运行时（C）及共同结算（W）接口对齐后再检验。
4. **E3 的根本判据**：在存储完整、唯一运行、行为输出与旧过程逐字节一致的条件下，除了记录为 `continuity_unproven` 并区分「同进程连续」「冷读档重入」「灾损断档」「更换模型基底」之外，是否存在可独立于自述之外的因果区分证据，仍属开放研究问题（见 [docs/continuity/subject.md](../docs/continuity/subject.md)）。

---

## Sources

[1] Salmon, J. K., Moraes, M. A., Dror, R. O., & Shaw, D. E. (2011). *Parallel Random Numbers: As Easy as 1, 2, 3*. In *SC '11: Proceedings of 2011 International Conference for High Performance Computing, Networking, Storage and Analysis*, ACM. https://doi.org/10.1145/2063384.2063405

[2] Claessen, K., & Pałka, M. H. (2013). *Splittable Pseudorandom Number Generators using Cryptographic Hashing*. In *Proceedings of the 2013 ACM SIGPLAN Symposium on Haskell (Haskell '13)*, ACM. https://doi.org/10.1145/2503778.2503784

[3] Gray, C. G., & Cheriton, D. R. (1989). *Leases: An Efficient Fault-Tolerant Mechanism for Distributed File Cache Consistency*. In *Proceedings of the 12th ACM Symposium on Operating Systems Principles (SOSP '89)*, ACM. https://doi.org/10.1145/74850.74870

[4] Ongaro, D., & Ousterhout, J. (2014). *In Search of an Understandable Consensus Algorithm*. In *2014 USENIX Annual Technical Conference (USENIX ATC '14)*. https://www.usenix.org/conference/atc14/technical-sessions/presentation/ongaro (PDF: https://www.usenix.org/system/files/conference/atc14/atc14-paper_ongaro.pdf)

[5] Kleppmann, M. (2016). *How to do distributed locking*. Published February 8, 2016. https://martin.kleppmann.com/2016/02/08/how-to-do-distributed-locking.html

[6] Chandy, K. M., & Lamport, L. (1985). *Distributed Snapshots: Determining Global States of Distributed Systems*. *ACM Transactions on Computer Systems (TOCS)*, 3(1), 63–75. https://doi.org/10.1145/214451.214456
