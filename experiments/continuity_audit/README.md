# 连续性审计夹具 · 随机源隔离、单调隔离令牌与 D06/E3 灾损门禁

[主线工作地图](../../docs/README.md) · [实验索引](../README.md) · [现行边界](../../docs/decisions/index.md) · [主体接续](../../docs/continuity/subject.md) · [研究笔记](../../research/continuity_and_fencing.md)

**边界声明（D06 / D08 / D12 / E3）：** 本目录仅包含离线、匿名、静态合成数据上的独立部件检查与只读审计门禁。不运行闭环世界、无后台守护进程、不导入已退役的 Frame 01 模块、**不提供任何对活动实体执行真实回档、重启或复活的接口**。通过本目录全部测试只说明给定的工程不变式（随机流非干涉、存储层防分脑写入、整世界清单核对）在合成夹具上成立，**绝不构成主观连续性或身份同一性证明**（`e3_status` 恒定输出 `'continuity_unproven'`）。

## 要检验的假设与对照

本组检查对应系统 **J（调度与持久化）**、**O（观察与管理）** 及研究问题 **E1 / E2 / E3 / E5**，直接回应[现行架构总纲](../../docs/architecture.md)、[D06 边界](../../docs/decisions/index.md)和[第二轮设施对照](../b02/checkpoint.md)留下的三项缺口：

| 部件 | 核心假设 | 合成对照与反例 |
| --- | --- | --- |
| [prng_isolation.py](prng_isolation.py) | 基于 `HMAC-SHA256` 计数器模式的 `ScopedPRNG` 按 `(world_seed, scope_kind, scope_id, logical_tick, channel, draw_index)` 派生随机流，可消除全局顺序 PRNG 的跨实体耦合，并实现 $O(1)$ 跳拍与极小游标持久化。 | 反例：共享 `random.Random(seed)` 时，上游实体 A 多抽 1 次、调换 `(A, C)` 求值顺序或跨拍跳步，均会篡改 50 格外未交互实体 C 的随机序列。对照：`ScopedPRNG` 在 A 额外抽取 0/1/37/250 次、逆序求值、从 tick 0 直跳 tick 100 及 JSON 暂停恢复后，实体 C 序列逐比特一致；单流游标 `< 200` 字节（对比 MT19937 状态 `> 4000` 字节）；CPython 3.12/3.14 已知答案向量一致；验证失败绝不污染 `draw_index`，`2**64 - 1` 边界正常完成最后一次抽取并置 `exhausted`。 |
| [fencing.py](fencing.py) · `FencedStore` | 在 SQLite `BEGIN IMMEDIATE` 原子事务与追加写不可变触发器保护下，校验严格单调递增的 `(epoch, tick)`、`holder_id`、租约元数据与 `parent_digest`，可确定性拒收暂停后苏醒的旧实例写入；但**存储写隔离不能阻止计算侧僵尸执行**，须与 `TerminationAttestation` 分开审计。 | 对照 1：无终止证明的租约接管下，旧实例（`epoch=1`）在 `epoch=2` 接管后尝试提交同拍或下一拍均被拒收（`stale_fencing_token`），伪造未来 `epoch` 或篡改 `acquired_at_tick`/`lease_ttl_ms` 同样被拒收；`audit_summary()` 重算每行含 `holder_id` 的帧摘要与哈希链并明确标出 `unattested_zombie_compute_window=True`。对照 2：开启 `require_termination_attestation=True` 时，未提供匹配的 `TerminationAttestation` 则拒绝签发新 `epoch`。另用磁盘临时 SQLite 文件注入事务内故障与离线篡改，验证原子回滚与篡改检出。 |
| [fencing.py](fencing.py) · `DisasterGate` & `classify_continuity` | 只读审计门禁可在离线清单层拦截 D06 禁止的恢复提案，并强制维持 E3 认知诚实边界。 | 反例集：按结局挑早档、把较新存档失败或同拍更高 `epoch` 损坏快照伪装成正常暂停、在正常暂停中混入不可恢复证明、单实体局部回退、混拍实体状态、缺席沉默/未出场个体（即便快照自报 `expected_roster` 同步删人，仍被外部 `authoritative_roster` 识破）、缺失物件清单或空名册/空物件、跨快照世界种子不一致、篡改摘要或畸形元数据、缺少强类型不可恢复证明/旧实例终止证明（含 `lost_from_tick < max_known_tick` 及同拍高 `epoch` 损坏快照未核查）、同拍双档分叉，以及宣称 `original_process_continuous=True` 却更换模型。通过全部检查的灾损或换模型提案仍强制返回 `e3_status='continuity_unproven'`。 |

## 失败与撤回判据

出现以下任一现象即判定本部件失败并须撤回或退修：

1. **跨实体或顺序泄露**：`ScopedPRNG` 中改变任一实体抽取次数、频道、求值顺序，或暂停/跳拍后，另一独立实体的输出发生哪怕 1 比特变化；或出现字段拼接边界碰撞（如 `("a|b", "c")` 与 `("a", "b|c")`）。
2. **存储分脑或部分提交**：`FencedStore` 允许过时 `epoch`、伪造未来 `epoch`、重复/跳拍或父摘要不匹配的写入进入 `history`，或在 SQLite 事务内故障后留下半提交状态。
3. **掩盖僵尸计算窗口**：无 `TerminationAttestation` 的租约接管被报告为 `unattested_zombie_compute_window=False`，或客户端 `check_pre_step_fence` 宣称已消除 TOCTOU 停顿风险。
4. **D06 门禁漏放或 E3 越界**：`DisasterGate` 放行挑档、局部回退、混拍、缺人、缺物、缺证明或损毁伪装正常暂停中的任意一种；或 `classify_continuity` 在任何输入组合下返回 `'continuity_proven'`。
5. **静态边界违规**：AST 检查发现引入非标准库、相对导入、`eval`/`exec`/`__import__`/`compile`/`importlib` 动态执行、Frame 01 模块、子进程/网络/线程模块，或暴露真实回档、复活、运行闭环世界的执行接口。

## 代价与依赖

- **运行依赖**：仅 CPython 3.12+ 标准库（`hashlib`、`hmac`、`sqlite3`、`dataclasses`、`json`、`struct`、`ast`、`pathlib`、`tempfile`、`unittest`；`random` 仅用于构造全局 PRNG 耦合反例）。零第三方依赖，无网络或外部服务调用。
- **计算与存储代价**：单次 `ScopedPRNG` 采样为 1 次 `HMAC-SHA256`（`randint_at` 遇拒绝采样时按 `sub_block` 重试，期望 `< 2` 次），单流游标持久化约 100 字节 JSON；`FencedStore` 每次提交执行一次 SQLite `BEGIN IMMEDIATE` 事务与 SHA-256 帧摘要。全套测试耗时 `< 0.5` 秒。

## 独立复查命令

在仓库根目录分别用 CPython 3.12 与 CPython 3.14 运行（各测试类使用各自独立的匿名合成输入，不串联成世界闭环）：

```powershell
py -3.12 -ISB -X utf8 -m unittest discover -s experiments/continuity_audit -p test_continuity_audit.py -v
py -3.14 -ISB -X utf8 -m unittest discover -s experiments/continuity_audit -p test_continuity_audit.py -v
```

## 未覆盖项

- 未测试多主机分布式存储共识（如 Raft 集群网络分区）或真实硬件电源隔离（PDU / IPMI STONITH）的外部证明签名链。
- 未测试真实文件系统掉电时的宿主机磁盘写缓存刷盘语义（SQLite `PRAGMA synchronous=FULL` 仍依赖操作系统与存储介质诚实执行 `fsync`）。
- 未接入真实认知模型或共同世界结算模块；本目录仅验证离线审计逻辑与静态边界，不替代后续系统接线评审。
