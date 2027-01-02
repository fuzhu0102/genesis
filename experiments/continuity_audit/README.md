# 连续性审计夹具 · 随机源隔离、按时点名册时间线与三层证明边界

[主线工作地图](../../docs/README.md) · [实验索引](../README.md) · [现行边界](../../docs/decisions/index.md) · [主体接续](../../docs/continuity/subject.md) · [研究笔记](../../research/continuity_and_fencing.md)

**边界声明（D06 / D08 / D12 / E3）：** 本目录仅包含离线、匿名、静态合成数据上的独立部件检查与只读审计门禁。不运行闭环世界、无后台守护进程、不导入已退役的 Frame 01 模块、**不提供任何对活动实体执行真实回档、重启或复活的接口**。各项检查严格遵循 **D08 独立取材**：`TestPRNGIsolation`、`TestFencedStore` 与 `TestDisasterGateAndE3` 各自手填匿名合成输入，不把任一部件的运行输出喂给下一部件（并由 AST 测试静态校验）。

**三项永不互替的一级结论边界：** `FencedStore.audit_summary()`、`DisasterAuditDecision` 与 `ContinuityAssessment` 均将下列三项硬拆为并列的一级显式字段（附带 `non_substitutable_boundaries`）：
1. `storage_write_fenced: bool` — 旧实例是否已失去向共同账本写入的权限；
2. `compute_termination_attested: bool` — 是否存在覆盖至最高已知 `epoch` 的外部独立终止证明，确认旧实例内存计算已停止；
3. `e3_subject_continuity: Literal['continuity_unproven']` — 主观连续性与身份同一性，**恒定为 `'continuity_unproven'`**，绝不因前两项为 `True` 而升级。

## 要检验的假设与对照

本组检查对应系统 **J（调度与持久化）**、**O（观察与管理）** 及研究问题 **E1 / E2 / E3 / E5**，直接回应[现行架构总纲](../../docs/architecture.md)、[D06 边界](../../docs/decisions/index.md)和[第二轮设施对照](../b02/checkpoint.md)留下的缺口：

| 部件 | 核心假设 | 独立合成对照与反例 |
| --- | --- | --- |
| [prng_isolation.py](prng_isolation.py) | 基于 `HMAC-SHA256` 计数器模式的 `ScopedPRNG` 按 `(world_seed, scope_kind, scope_id, logical_tick, channel, draw_index)` 派生随机流，可消除全局顺序 PRNG 的跨实体耦合，并实现 $O(1)$ 跳拍与极小游标持久化。 | 反例：共享 `random.Random(seed)` 时，上游实体 A 多抽 1 次、调换 `(A, C)` 求值顺序或跨拍跳步，均会篡改 50 格外未交互实体 C 的随机序列。对照：`ScopedPRNG` 在 A 额外抽取 0/1/37/250 次、逆序求值、从 tick 0 直跳 tick 100 及 JSON 暂停恢复后，实体 C 序列逐比特一致；单流游标 `< 200` 字节（对比 MT19937 状态 `> 4000` 字节）；CPython 3.12/3.14 已知答案向量一致；验证失败绝不污染 `draw_index`，`2**64 - 1` 边界正常完成最后一次抽取并置 `exhausted`。 |
| [fencing.py](fencing.py) · `FencedStore` | 在 SQLite `BEGIN IMMEDIATE` 原子事务与追加写不可变触发器保护下，校验严格单调递增的 `(epoch, tick)`、`holder_id`、租约元数据与 `parent_digest`，可确定性拒收暂停后苏醒的旧实例写入；并把**存储写隔离**、**计算终止证明**与**主体接续**硬拆为三个一级字段。 | 对照 1：无终止证明的租约接管下，旧实例（`epoch=1`）在 `epoch=2` 接管后尝试提交同拍或下一拍均被拒收（`stale_fencing_token`），`audit_summary()` 返回 `storage_write_fenced=True`、`compute_termination_attested=False`、`e3_subject_continuity='continuity_unproven'` 与 `unattested_zombie_compute_window=True`。对照 2：首次建库未发生交接时 `compute_termination_attested=False`（零 fail-open）；开启 `require_termination_attestation=True` 并在交接时提供匹配 `TerminationAttestation` 后，`compute_termination_attested=True`，但 `e3_subject_continuity` 仍为 `'continuity_unproven'`。另验证磁盘 SQLite 事务内故障原子回滚及离线篡改 `holder_id`/哈希链/`attestation_json` 检出。 |
| [fencing.py](fencing.py) · `PopulationTimeline`、`DisasterGate` & `classify_continuity` | 废弃跨时点共用单一静态名册，改为按逻辑拍号索引的 `PopulationTimeline(epochs, covered_through_tick)`，对每份快照严格按 `snap.tick` 查询权威实体名册与物件集；**缺时点覆盖时严格 fail-closed**，并将三项非互替边界提升为一级字段。 | 核心反例 1（动态增人）：`tick=5` 名册 `{A, B, C}`、`tick=7` 新增 `D` 后 `tick=8` 名册 `{A, B, C, D}`；提案企图挑早档 `s5` 被严格拒收（`cherry_picking_earlier_snapshot`），选 `s8` 通过工程门禁且 `e3_subject_continuity='continuity_unproven'`。核心反例 2（缺时点覆盖）：时间线仅覆盖至 `tick=6` 时，对含 `s5` 与 `s8` 的提案严格 fail-closed 拒收（`roster_coverage_unknown_at_tick`，`uncovered_ticks=(8,)`，`latest_valid_tick=None`），绝不拿旧名册淘汰 `s8` 而放行 `s5`。核心反例 3（实体离开与物件拆分）：验证 `tick=6` 木料拆分为木板、`tick=7` 实体离开与加入时的逐拍精确核对。同时覆盖全部四种 `(storage_write_fenced, compute_termination_attested)` 组合、存储头领先候选拍的静默回退拦截（正常暂停须 `head_tick == candidate.tick`，灾损恢复须 `lost_from_tick >= max(max_known_tick, head_tick)`）、冲突终止证明、同拍高 `epoch` 损坏快照、跨拍 `epoch` 倒退、跨快照种子不一致、非 `tuple` 畸形输入与矛盾模型更换声明。 |

## 失败与撤回判据

出现以下任一现象即判定本部件失败并须撤回或退修：

1. **跨实体或顺序泄露**：`ScopedPRNG` 中改变任一实体抽取次数、频道、求值顺序，或暂停/跳拍后，另一独立实体的输出发生哪怕 1 比特变化；或出现字段拼接边界碰撞。
2. **静态名册误杀或 fail-open**：任意快照被拿**非其自身 `snap.tick`** 的旧名册审查；或 `snap.tick` 超出 `PopulationTimeline` 覆盖区间时仍放行旧档而非返回 `roster_coverage_unknown_at_tick`。
3. **三层证明混同或 fail-open 默认值**：任何路径由 `storage_write_fenced=True` 推出 `compute_termination_attested=True`，或任一路径输出 `'continuity_proven'`；或缺失 `StorageFenceAttestation` / `TerminationAttestation` 时默认返回 `True`。
4. **存储分脑或 D06 门禁漏放**：`FencedStore` 接受过时/伪造 `epoch` 或篡改租约元数据，或 `DisasterGate` 放行挑档、局部回退、混拍、缺人、缺物、同拍分叉、跨拍 `epoch` 倒退、损毁伪装正常暂停中的任意一种。
5. **D08 或静态边界违规**：AST 检查发现跨测试类串联部件输出、引入非标准库/相对导入/动态执行或 Frame 01 模块，或暴露真实回档、复活、运行闭环世界的执行接口。

## 代价与依赖

- **运行依赖**：仅 CPython 3.12+ 标准库（`hashlib`、`hmac`、`sqlite3`、`dataclasses`、`json`、`struct`、`ast`、`pathlib`、`tempfile`、`types`、`typing`、`unittest`；`random` 仅用于构造全局 PRNG 耦合反例）。零第三方依赖，无网络或外部服务调用。
- **计算与存储代价**：单次 `ScopedPRNG` 采样为 1 次 `HMAC-SHA256`，单流游标持久化约 100 字节 JSON；`PopulationTimeline` 查询为 $O(|E|)$（按生效拍号线性扫描，通常极小）；`FencedStore` 每次提交执行一次 SQLite `BEGIN IMMEDIATE` 事务与 SHA-256 帧摘要。全套测试耗时 `< 0.2` 秒。

## 独立复查命令

在仓库根目录分别用 CPython 3.12 与 CPython 3.14 运行（各测试类严格独立手填匿名合成输入，不串联成世界闭环）：

```powershell
py -3.12 -ISB -X utf8 experiments/continuity_audit/test_continuity_audit.py -v
py -3.14 -ISB -X utf8 experiments/continuity_audit/test_continuity_audit.py -v
```

## 未覆盖项与显式前提

- **按时点名册的来源前提**：`PopulationTimeline` 本身作为外部独立权威输入提供给离线审计门禁；本夹具验证了如何按 `snap.tick` 严格核对并 fail-closed 处理覆盖缺口，但**尚未实现**共同世界（W）运行时如何不可篡改地生成与签名 `PopulationEpoch` 变更日志。
- **硬件与分布式共识边界**：未测试多主机分布式存储共识（如 Raft 集群网络分区）、宿主机掉电磁盘刷盘语义或真实机房带外电源隔离（PDU / IPMI STONITH）的密码学签名链。
- **未接通闭环**：未接入真实认知模型或共同世界结算模块；本目录仅验证离线审计逻辑与静态边界，不替代后续系统接线评审。
