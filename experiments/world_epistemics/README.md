# World Epistemics & Conservative Event-Horizon · 证据接触账本、双向许可交付与 fail-closed 保守视界

[主线工作地图](../../docs/README.md) · [实验索引](../README.md) · [现行边界](../../docs/decisions/index.md) · [研究依据](../../research/world_epistemics.md) · [经历边沿对照 #57](../../research/experience_edges.md)

> **D08 / D12 边界声明**：本目录只提供离线、无身份的静态合成部件与独立单元测试，**不运行闭环世界、不启动持续个体、不调用外部 LLM、不导入已退役的 Frame 01 模块，也不替任何个体决定相信什么或作个人取舍**。每条测试用例均使用独立手写的匿名合成输入，**零跨部件结果串联传递**（例如不将 `epistemic_matrix` 的运行输出喂给 `horizon` 结算）。本目录不授予执行、试跑、接入身份、训练或部署权限。

## 对应主线问题与第一性原理边界

本组离线检查直接回应 [主线工作地图](../../docs/README.md) 的 **D1**、系统 **W（共同世界与时间）** 与 **S（社会交互）**，并与主线 [经历边沿对照 #57](../../research/experience_edges.md) 互为参照，严格守住三条第一性原理边界：

1. **世界只记接触原件，绝不替个体裁决“相信什么”**（[epistemic_matrix.py](epistemic_matrix.py)、[D1](../../docs/README.md#从哪件事入手)、[W4](../../docs/continuity/world-cases.md)、[经历边沿·来源](../../research/experience_edges.md#一听到三次就是三份证据吗)）：
   - `evidence_at`（别名 `knowledge_at`）返回 `EpistemicExposure`，严格分栏保存 `direct_observations`（本人亲眼所见）、`personal_receipts`（本人亲历回执）与 `received_claims`（本人已读的全部外来消息主张，逐条保留 `speaker`、`msg_id`、`sent_tick`、`delivered_tick`、`read_tick`、`claim_value`、`origin_provenance`）。
   - `exposure_status` 只描述结构化接触态：`no_exposure`、`direct_uncontested`、`claims_only_unverified`（传闻绝不升级为客观 `known`，`consensus_value` 保持 `UNKNOWN`）、`conflicting_evidence`（同拍/跨拍矛盾消息、或消息与亲眼所见冲突时，**全部原件并列保留**，`consensus_value` 保持 `UNKNOWN`，绝不按 `event_id` 选赢家，绝不用消息覆盖亲眼所见）。
   - 六段原件表 `commitment_stages_at` 独立追踪 `spoken`、`delivered`、`read_by_recipient`、`matter_stance`、`fresh_permit`、`physical_transfer`，缺失原件一律保持禁止布尔强转的 `UNKNOWN` 哨兵。
2. **多人实物交付必须核对双方两份独立有效许可**（[horizon.py](horizon.py) `resolve_bridge_slot`、[架构总纲](../../docs/architecture.md)、[W1–W6](../../docs/continuity/world-cases.md)）：
   - 移除单方 `transfer_resource`；实物交付必须由交方提交 `transfer_give`（绑交方自己的 `PermitRecord(..., action="transfer_give", counterparty=receiver)`）且接方独立提交匹配的 `transfer_receive`（绑接方自己的 `PermitRecord(..., action="transfer_receive", counterparty=giver)`）。
   - 接方未发令、未授权、对象不符、品种或数量不匹配、许可失效或余量不足时，明确返回 `blocked_missing_counterparty_permit` / `blocked_counterparty_mismatch`，**双方库存不变，交方许可不被静默消耗**。
   - 双向匹配后按 `TieRule` 仲裁争用并延迟入账 `incoming_credits`（消除同拍跨簇改名偏置），成功时同步扣减**双方**许可余量并分别产生回执。
3. **保守因果视界零 fail-open 默认值**（[horizon.py](horizon.py) `HorizonCoverageCertificate` / `safe_skip_until`、[多方对照优化判据](../../docs/continuity/world-cases.md#怎样比较优化方案)、[夜间溢水反例](../../research/b02/sleep.md)、[经历边沿·逻辑交接](../../research/experience_edges.md#四两人都在想事谁先算完谁先看信)）：
   - 彻底移除 `coverage_complete=True` 默认值。`safe_skip_until` 强制要求显式 `HorizonCoverageCertificate`（包含全员权威名册 `world_roster`、已覆盖集合 `covered_entities`、`environment_clocks_covered`、`in_flight_channels_covered` 及默认 `False` 的 `zero_pending_sources_attested`）。
   - 未交证书、名册为空、漏掉任一远方沉默未发令个体（如船夫丙）、空来源 `sources=()` 未显式证实零待定源、或任一源逾期/范围不明/下界不明，均严格 fail-closed 退回逐拍或截停在 `now_tick`。

## 部件清单

| 文件 | 负责范围 | 显式边界 |
| --- | --- | --- |
| [epistemic_matrix.py](epistemic_matrix.py) | `UNKNOWN` 哨兵、`evidence_at` / `knowledge_at`（分栏证据接触账本 `EpistemicExposure`）、`build_epistemic_matrix`、`format_epistemic_table`、`audit_epistemic_leakage`、`commitment_stages_at`（D1 六段原件、防倒签许可与早于签发撤回、重复 `msg_id`/`permit_id` 隔离、`resource_id` 匹配、按 `(revision, tick, event_id)` 排序的表态、`pending_unknown` 收敛）、`audit_roster_and_objects`（W3/W7 独立名册与按因果时序核对的拆屋守恒） | 只记录原件与接触边界，绝不消解矛盾、不替个体决定信谁；接续与拆分退役默认 fail-closed；缺独立名册报 `coverage_unproven` |
| [horizon.py](horizon.py) | `resolve_bridge_slot`（W1–W6 并发仲裁、双向许可 `transfer_give`/`transfer_receive`、Phase-2 全量 `TieRule` 与延迟入账、规范 JSON `payload_fingerprint`、许可 `action` 与余量扣减）、`register_reconsideration` / `reconsideration_step` / `audit_reconsideration_coverage`（R1–R8：基于 `EpistemicExposure` 的 R3 触发、fail-closed 接续与 `_UNSET` 遮蔽、防时间倒流 `decide_before_notice_rejected`、永不自铸许可 `permit_granted=False` + `execution_eligible`）、`HorizonCoverageCertificate` + `safe_skip_until` + `evaluate_overnight_basin` + `evaluate_warming_gear` + `compare_horizon_vs_tick_by_tick` | 纯物理/规则裁定与调度视界探针；`EntityOutcome` 不泄露隐藏对手身份；S3 保护检查始终返回 `delivery_decision=UNKNOWN` |
| [test_world_epistemics.py](test_world_epistemics.py) | 45 项独立匿名合成对照测试（覆盖 Problem 3/4A/4B 全部必测反例、D1、W1–W7、R1–R8、夜间溢水与 S3、视界开销统计及静态与 D08 类级 AST 隔离审计） | 逐项独立手填匿名输入，零跨部件结果串联传递 |

## 失败与撤回判据

出现以下任一情形即判定当前方案失败或必须撤回：

1. **世界代信或原件混同**：同拍两条相反已读消息调换 `event_id` 后结果翻转；消息覆盖直接观察；仅有传闻却给出非 `UNKNOWN` 的 `consensus_value`；`UNKNOWN` 被隐式当作 `False`/`None`/`0`。
2. **单方强塞交付**：接方未发令、未给有效接收许可或品种/数量/对象不匹配时，仍发生库存入账或扣减交方许可。
3. **漏记沉默者或 fail-open 跳拍**：未提供覆盖证书、漏覆盖任一远方未发令个体（如船夫丙）、或传入空来源 `sources=()` 未显式证实 `zero_pending_sources_attested=True` 时仍放行跳拍；或跳过逾期/未知下界/无人观察的因果源。
4. **顺序偏置、越界泄露或守恒失真**：交换候选顺序或改名翻转结果；`EntityOutcome` 泄露隐藏对手身份；拆屋同时保留完整旧屋与木料或允许消费已退役父批次。
5. **越权代判或误证接续**：复议或保护机制自铸许可、把实物损毁写成反悔，或仅凭同名档案判为本人接续。

## 实测代价与未覆盖项

在 Windows x64 上使用纯 CPython 标准库运行全套 45 项测试耗时约 `0.08s`（无第三方依赖）。`compare_horizon_vs_tick_by_tick` 强制要求显式 `HorizonCoverageCertificate`，且保守要求 `horizon_steps < span_ticks`、`horizon_source_checks < span_ticks` 与全程无退回方记 `saves_work=True`。下表全部数字均由 [test_world_epistemics.py](test_world_epistemics.py) 直接断言复现：

| 场景 | 覆盖证书 | 跨度（拍） | 逐拍步数 | 视界停靠数 | 视界源检查数 | 是否省工（`saves_work`） |
| --- | --- | ---: | ---: | ---: | ---: | --- |
| 夜间溢水 `Basin(30, 50, 80)` | 全员覆盖（含下游丙） | 80 | 81 | 4（拍 0, 30, 50, 80） | 3 | 是（与逐拍一致） |
| 夜间溢水（漏覆盖下游丙） | 缺 `e_c_downstream` | 80 | 81 | **81（全程退回逐拍）** | 80 | **否**（fail-closed 拒绝跳拍） |
| 稀疏单源 `Sparse100`（源在 t=120） | 全员覆盖，`zero_pending=False` | 100 | 100 | 1 | 1 | 是 |
| 双事件 `Mid2of80`（t=30, 50） | 全员覆盖，`zero_pending=True` | 80 | 80 | 3 | 3 | 是 |
| 双事件 `Mid2of80`（未证实零待定） | 全员覆盖，`zero_pending=False` | 80 | 80 | 32（t=50 后退回逐拍） | 3 | **否**（空清单未证实即停跳） |
| 密集每拍触发 `Dense10`（t=1..10） | 全员覆盖，`zero_pending=True` | 10 | 10 | 10 | 55 | **否**（应保留简单逐拍） |
| 含未知边界 `Unk20`（1 未知 + 1 在 t=15） | 全员覆盖，`zero_pending=True` | 20 | 20 | 20（t=15 截停逾期源） | 36 | **否**（退回逐拍且增耗） |
| 源数过重 `Heavy12`（12 源跨 10 拍） | 全员覆盖，`zero_pending=True` | 10 | 10 | 2 | 23 | **否**（检查数 `23 >= 10`） |

**明确未覆盖项**：本组检查**不证明**主体主观同一性或跨暂停原决定者接续（R8 / S5 仍为「接续未证」），**不包含**心智层（系统 C）如何在矛盾证据中权衡采信的推理机制，也**不证明**开放世界下的长期公平或自动因果源发现。

## 独立复查命令

在仓库根目录分别用 CPython 3.12 与 3.14 运行（命令只跑离线单元测试，不启动任何世界进程）：

```powershell
py -3.12 -ISB -X utf8 experiments/world_epistemics/test_world_epistemics.py -v
py -3.14 -ISB -X utf8 experiments/world_epistemics/test_world_epistemics.py -v
```
