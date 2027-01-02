# World Epistemics & Conservative Event-Horizon · 多方知情矩阵、W1–W7/R1–R8 对照与保守因果视界

[主线工作地图](../../docs/README.md) · [实验索引](../README.md) · [现行边界](../../docs/decisions/index.md) · [研究依据](../../research/world_epistemics.md)

> **D08 / D12 边界声明**：本目录只提供离线、无身份的静态合成部件与独立单元测试，**不运行闭环世界、不启动持续个体、不调用外部 LLM、不导入已退役的 Frame 01 模块，也不替任何个体作个人取舍**。每条测试用例均使用独立手写的匿名合成夹具，不把一个部件的输出串联喂给下一环。本目录不授予执行、试跑、接入身份、训练或部署权限。

## 对应主线问题

本组离线检查直接对应 [主线工作地图](../../docs/README.md) 中的 **D1（提出建议与原件分层）**、系统 **W（共同世界与时间）** 与 **S（社会交互）** 的三项核心缺口：

1. **分人、分时点知情与六段原件分离**（[D1](../../docs/README.md#从哪件事入手)、[W4](../../docs/continuity/world-cases.md)、[R3](../../docs/continuity/reconsideration.md)）：严格区分「说出、送达、已读、本人表态、本次有效许可、实际实物交付」，无原件的格子一律保持显式 `UNKNOWN` 哨兵（渲染为留空），不得与 `False`、`None`、`0` 或 `""` 混淆，不得用未来事件反填，也不得从世界事实或旁人记录泄露。
2. **多方并发冲突、守恒核对与显式复议**（[W1–W7](../../docs/continuity/world-cases.md)、[R1–R8](../../docs/continuity/reconsideration.md)、[发令路径](../../docs/continuity/decision-path.md)）：同刻冲突对输入容器顺序不变；真实先后不可被编号或仲裁规则推翻；独立名册与物件守恒核对捕获漏记沉默个体（`戊`、`丁`）与拆屋木料重复计数；复议项独立于自由回想冷池排名，严格区分取消提醒、撤回许可、拒绝建议与实物损毁受阻，遮蔽接续依据时一律判 `continuity_unproven`。
3. **保守因果视界（Conservative Event-Horizon）**（[多方对照优化判据](../../docs/continuity/world-cases.md#怎样比较优化方案)、[睡眠与夜间溢水反例](../../research/b02/sleep.md)）：跳过时间前核对全部因果来源（环境计时、物件变化、身体内部耗尽、在途消息、许可到期、待生效撤回、无人观察的下游装置及排程检查）。只要存在覆盖不全、影响范围不明或最早生效时刻不明（`earliest_tick is None`），立即拒绝跳过并退回逐拍核对。

## 假设与设计部件

| 文件 | 负责范围 | 显式边界 |
| --- | --- | --- |
| [epistemic_matrix.py](epistemic_matrix.py) | `UNKNOWN` 哨兵、`knowledge_at`、`build_epistemic_matrix`、`format_epistemic_table`、`audit_epistemic_leakage`（严格 bool/int 区分）、`commitment_stages_at`（六段原件、防倒签许可与早于签发撤回、重复 `msg_id`/`permit_id` 隔离、`resource_id` 匹配、按 `(revision, tick, event_id)` 排序的表态、`pending_unknown -> committed|blocked` 收敛）、`audit_roster_and_objects`（独立名册、按因果时序核对拆分与消耗、禁消耗已退役父批次、逐批次与按类守恒） | 只核对事件原件与可见边界，不推断心理意愿，不替个体补写记忆；接续依据与拆分退役默认 fail-closed；缺独立名册时返回 `coverage_unproven` |
| [horizon.py](horizon.py) | `resolve_bridge_slot`（W1–W6：桥孔与 Phase-2 租船/同库存转移/同许可过闸全量按 `TieRule` 仲裁、规范 JSON `payload_fingerprint`、许可 `action` 与余量核减、局部未知不拖累独立河道）、`register_reconsideration` / `reconsideration_step` / `audit_reconsideration_coverage`（R1–R8：fail-closed 接续与 `_UNSET` 遮蔽、知情触发防未来与零原件伪造、严格状态机且永不自铸许可 `permit_granted=False` + `execution_eligible`）、`safe_skip_until`（逾期源优先于所有不确定性回退的保守视界）、`evaluate_overnight_basin`、`evaluate_warming_gear`、`compare_horizon_vs_tick_by_tick` | 纯物理/规则裁定与调度视界探针；`EntityOutcome` 不泄露隐藏对手身份；S3 保护检查始终返回 `delivery_decision=UNKNOWN` |
| [test_world_epistemics.py](test_world_epistemics.py) | 44 项独立匿名合成对照测试（覆盖 D1、W1–W7、R1–R8、夜间溢水与 S3、视界开销统计、全部对抗复审回归及静态 AST 边界审计） | 逐项独立构造匿名实体（`e1`、`e_a` 等）输入，测试间不传递输出 |

## 独立对照矩阵

- **D1 知情与六段原件**（`TestEpistemicMatrixD1`）：`UNKNOWN` 禁止布尔强转并与 `False`/`None`/`0`/`""` 区分；六段原件按时刻逐级落盘；越权代签表态/许可/交付被拒；世界事实、未读收件箱、他方观测与未来消息均不泄露或反填；同号 `op_id` 幂等去重与异载荷冲突检出。
- **W3 / W7 独立名册与物件守恒**（`TestRosterAndObjectConservationW3W7`）：无独立名册一律报 `coverage_unproven`；同一候选日志在不同独立范围下得出不同结论；删去租船者或凭空编造租船者均报错；删去未相遇沉默个体 `e5_silent` 即使桥上全对仍报漏，显式 `CoverageAttestation` 无需伪造事件即可通过；拆屋后同时保留完整旧屋与拆出木料（或 `parent_retired=False`、子件求和不等、凭空增减批次）均报守恒违规。
- **W1–W6 共享世界裁定**（`TestWorldCasesW1ToW6`）：W1 交换请求顺序结果逐字段一致且恰有一方成功（不双胜不双拒），受阻方回执不泄露对手身份；W2 已有先占或已落梁时真实先后优先于 `TieRule` 与实体编号；W3 自行取消保留已有运费且移走上游观察者不影响下游租船与支付；W4 推迟通知不改变既成事件且不改写此前时刻依据；W5 部分交付、同号幂等查询、异内容冲突、未决查询保持未决及先撤回/后撤回先后对照；W6 桥孔前提未知时返回缺口与复核条件，同时独立河道 `east_canal` 正常通行，前提补齐后下一拍可继续。
- **R1–R8 显式复议**（`TestReconsiderationR1ToR8`）：R1 自由回想在冷池第 33 名归零而显式登记复议在第 32/33 名表现一致；R2 他人建议仅成普通建议、本人登记不自动授许或撤许；R3 独立手写 `FactStatus` 验证未到/已到未读/他人已知均不触发，仅本人已读触发；R4 同版重传去重、取消后旧版迟到不占焦点且保留历史送达、注意前改期升版按新窗核对且全程不交货；R5 避险优先、跨窗暂停记 `missed_window` 无自动补做、容量耗尽单记 `rejected_capacity`、按所选时钟（`world_tick` / `owner_awake_tick`）分别核对及正对照可正常送达注意；R6 移除提醒部件不影响已交木料与独立撤回且独立审计可检出丢失提醒；R7 暂不决定/拒绝不授许，重新同意仍需独立新许可且木料损毁记 `blocked_resource_damaged` 而非反悔；R8 遮蔽接续依据在登记与决定时均返回 `continuity_unproven` 并禁止代签。
- **保守因果视界与 `sleep.md` 反例**（`TestConservativeEventHorizon`）：覆盖不全、影响范围 `scope_id=None`、最早时刻 `earliest_tick=None`（即使另有更晚的已知源）及逾期事件均安全拦截；夜间先溢水（t=30）vs 检查后溢水（t=65）在天亮（t=80）木料均湿的相同终态下，保守视界与逐拍参照完全一致，暴露「仅在天亮懒计算」的错误；移走检查者后独立排水装置仍在溢水时刻（t=42）准确触发；S3 保暖装备耗尽在备用热源关闭前后分出受冻差异，撑过天亮时无多余避险唤醒，消耗率不确定时退回逐拍，且绝不代判交货；如实报告稀疏与密集场景下的边界核对开销。
- **静态 AST 边界审计**（`TestStaticAstBoundaries`）：扫描全部 `.py` 文件，断言仅使用 CPython 标准库与同目录模块、无 Frame 01/旧实验导入、无 `while` 闭环循环、无网络/子进程/`eval`/`exec` 调用。

## 失败与撤回判据

出现以下任一情形即判定当前方案失败或必须撤回相应优化：

1. **原件混同或越界泄露**：`UNKNOWN` 被隐式当作 `False`/`None`/`0`，或未读消息、世界事实、未来事件、他方私密身份进入实体 `FactStatus` 或 `EntityOutcome`。
2. **漏记实体或破坏守恒**：无独立名册时仍宣称通过，或漏记沉默/未相遇实体、允许完整旧屋与拆出木料并存。
3. **顺序偏置或无故阻塞**：交换同刻候选列表顺序改变赢家，或局部前提未知拖住可证明无关的独立河道。
4. **保守视界失效或掩盖代价**：跳过任意无人观察但会生效的因果源（如独立排水装置、内部装备耗尽），或在 `earliest_tick=None` / `scope_id=None` 时仍尝试跳过；以及在密集/未知边界窗口未如实报告 `saves_work=False` 并退回逐拍参照。
5. **越权代判或误证接续**：提醒/保护机制替个体生成许可或改写意愿，或仅凭同名档案与一致文本判为本人接续。

## 实测代价与未覆盖项

在 Windows x64 上使用纯 CPython 标准库运行全套 44 项测试耗时约 `0.05s`（无第三方依赖）。`compare_horizon_vs_tick_by_tick` 保守要求 `horizon_steps < span_ticks` 且 `horizon_source_checks < span_ticks` 且全程无退回方记 `saves_work=True`。下表全部数字均由 [test_world_epistemics.py](test_world_epistemics.py) 直接断言复现（匿名合成参数）：

| 场景 | 跨度（拍） | 逐拍步数 | 视界停靠数 | 视界源检查数 | 是否省工（`saves_work`） |
| --- | ---: | ---: | ---: | ---: | --- |
| 夜间溢水 `Basin(30, 50, 80)` | 80 | 81（含起止拍） | 4（拍 0, 30, 50, 80） | 3 | 是（结果与逐拍完全一致） |
| 稀疏单源 `Sparse100`（源在 t=120） | 100 | 100 | 1 | 1 | 是 |
| 双事件 `Mid2of80`（t=30, 50） | 80 | 80 | 3 | 3 | 是 |
| 密集每拍触发 `Dense10`（t=1..10 共 10 源） | 10 | 10 | 10 | 55 | **否**（应保留简单逐拍参照） |
| 含未知边界 `Unk20`（1 未知源 + 1 已知源在 t=15） | 20 | 20 | 20（退回逐拍；t=15 优先截停并消费逾期源） | 36 | **否**（退回逐拍且边界轮询增耗） |
| 源数过重 `Heavy12`（12 源跨 10 拍，停 2 次） | 10 | 10 | 2 | 23 | **否**（检查数 `23 >= 10`，扣减边界成本后不省工） |

**明确未覆盖项**：本组检查**不证明**主体主观同一性或跨暂停原决定者接续（R8 / S5 仍为「接续未证」），**不包含**推理模型或个人偏好形成机制，也**不证明**开放世界下的长期公平或全覆盖。

## 独立复查命令

在仓库根目录分别用 CPython 3.12 与 3.14 运行（命令只跑离线单元测试，不启动任何世界进程）：

```powershell
py -3.12 -ISB -X utf8 -m unittest discover -s experiments/world_epistemics -p test_world_epistemics.py -v
py -3.14 -ISB -X utf8 -m unittest discover -s experiments/world_epistemics -p test_world_epistemics.py -v
```
