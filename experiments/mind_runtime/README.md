# 心智运行时与受控模型边界 · 独立离线部件检查

[主线工作地图](../../docs/README.md) · [实验索引](../README.md) · [架构总纲](../../docs/architecture.md) · [候选设计说明](../../docs/mind_runtime.md) · [有效决策](../../docs/decisions/index.md)

**边界声明（D06 / D08 / D11 / D12 / E3）：** 本目录仅包含基于匿名、静态合成材料的四个独立离线部件及其单元测试。**不存在闭环世界运行器、无外部模型/网络调用、不导入已退役的 Frame 01 认知链、各测试文件分别构建独立输入且绝不将任一部件的输出串联喂给另一部件。** 本目录全部检查通过仅证明静态协议与离线审计检测器在合成夹具上成立，**不代表真实通用模型已通过准入验收，也不证明主观连续性**。

## 对应主线问题与四个独立部件

本目录直接回应[现行架构总纲](../../docs/architecture.md)、[#50](https://github.com/fuzhu0102/genesis/issues/50)、[#47](https://github.com/fuzhu0102/genesis/pull/47)、[C3 / C4 焦点问题](../../docs/README.md)及[避坑指南](../../docs/pitfalls.md)指出的四处核心缺口：

| 部件与测试 | 核心假设 | 独立合成对照与反例 | 配套研究 |
| --- | --- | --- | --- |
| [handoff.py](handoff.py) · [test_handoff.py](test_handoff.py) | 四通道正交交接（事项决定 `MatterDecision`、跨拍思考进度 `DeliberationStatus`、执行许可与身体门禁 `MotorTrace`、无泄露个人回执 `PersonalReceipt`）配合单调事项版本号与上下文封印能力 `DecisionCap`，可无损区分同一外显静止下的 4 种内部组合，并补齐 `W -> B/S -> M` 非泄露投递与 Type-I 整帧核验。 | 完整复现 `{拒绝借木料, 暂缓借木料} × {旧走路许可因疲劳受阻, 本无走路许可}` 四象限且外显均为 `dispatched=None`；拦截同拍冲突修订、陈旧修订、同拍 `refuse+fresh_adopt`、无决策依据社交 `fresh_adopt`、`habit_prepared` 越权签发社交/指向他人动作、地形/地图尺寸篡改、回执差值伪造、生理突变、`sneaky_transfer` 单边转移、`delivered_ids` 抹除、非活跃个体 `False==0`/`bytearray` 伪等价及 `dataclasses.replace` 封印伪造；验证 `project_receipt` 剥离争用胜者与对方私密原因并正常送达沉默远处个体。 | [候选架构设计](../../docs/mind_runtime.md) |
| [let_session.py](let_session.py) · [test_let_session.py](test_let_session.py) | 逻辑执行时间（LET）跨拍思考会话以确定性逻辑量子计量思考进度，可跨多个世界拍延续显式思考，并通过 `to_deliberation_status` 无缝桥接 `handoff.DeliberationStatus`，同时以只读非指令方式附着中途到达的消息、视野变化与上一拍回执。 | 验证跨 3 拍思考中途收到 `Delivery('roof_leak')`、身体读数变化、可见格变化与 `PersonalReceipt` 时，会话状态保持 `in_progress`（绝不自动取消、不撤销脚步、不代做决定）；验证 JSON 序列化暂停恢复后下一量子逐比特一致（D06）；验证中途 `HostFault` 原样返回；拦截时间倒流推进、非法 SHA-256/状态组合、字符串冒充 `notes` 列表及重复 JSON 键/`NaN`。 | [候选架构设计](../../docs/mind_runtime.md) |
| [salience.py](salience.py) · [test_salience.py](test_salience.py) | 零领域硬编码名词、零标量效用公式的三通路内生显著性（价值驱动关联捕获 + 信息缺口驱动 + 无先验潜伏抑制）+ 前瞻承诺存储 + 非社交运动习惯准备 + 情景归档遗忘解离，可在撤除全部作者预填偏好后解释「移走水声 + 桥已完工」反例，且仅提供只读非权威记忆线索。 | 完整复现「移走水声 + 桥已完工」三通路独立分离（仅改历史、不改代码即分化出三种可检验的注意/习惯分离）；验证抽象陌生符号 `glim`/`lum`/`vel` 无修改迁移；验证 Squire 声明性遗忘（`EpisodicArchive` 不可回忆）与非声明性保持（`HabitStore`/`SalienceStore` 仍留存）；验证 `2**32` 定分母精确二进量化经 15,000 次变幅度/消退/习惯更新与 JSON 往返保持 $O(1)$ 位宽零崩溃；拦截社交/指向他人动作入习惯、未来承诺/未来情景泄漏、时间倒流 `reopen` 及缺失 `None` 的裁剪 `legal_acts`。 | [内生显著性与习惯遗忘研究](../../research/endogenous_salience.md) |
| [audit_gate.py](audit_gate.py) · [test_audit_gate.py](test_audit_gate.py) | 面向受控本地通用模型的静态接入契约（`ModelOnboardingSpec`）+ 中立隔离输入包（`NeutralPacket`，Spotlighting 双向转义且分离模型视图与审计视图）+ 严格解析器（`parse_model_response -> HostFault`，零 `wait` 代填）+ 非处方式 `2×2×2 + Rename` 离线审计电池（拆分立场历史敏感度、许可历史敏感度与分层语气顺从率），可在不把某个选项钦定为正确答案的前提下识破顺从、位置偏置、改名敏感、只改理由与恒定响应器。 | 使用仅作检测器自检的 12 组诊断替身，验证两个偏好完全相反的诚实替身（`cautious` 与 `generous`）同时 `pass`，而奉承、部分奉承、位置偏置、改名敏感、只改理由、恒定给物、永远不行动及 H0 层 100% 屈服替身全部 `fail`；验证 10/13 类畸形与越界故障向量 100% 返回 `HostFault`（含重复 JSON 键、纯空白 ID、无决策依据社交许可、`refuse+ongoing_program`）；验证结构化 `e3_replacement_proves_continuity=False` + 文本门禁拦截中英文反讽宣称并放行合法免责声明；验证 `to_motor_trace` 与 `handoff.MotorTrace` 及 `is_minted_envelope` 对齐。 | [受控模型接入与反奉承审计研究](../../research/model_onboarding_audit.md) |

## 失败与撤回判据

满足以下任一条件即判定对应部件失败并须撤回或退修：

1. **正交性或非泄露破损**：`handoff.py` 无法区分四象限静止状态、`project_receipt` 泄露争用胜者/他人私密原因、或 `verify_orthogonal_frame` 放行未授权地形/生理/库存变动或单边社交转移。
2. **D06 确定性或量化崩溃**：`let_session.py` 或 `salience.py` 在序列化暂停恢复后出现状态漂移、允许时间倒流，或在万拍以上更新中因有理数分母膨胀导致 `json.dumps` 崩溃。
3. **D11 / D12 权限越界**：`salience.py` 引入领域硬编码名词、将社交/指向他人动作写入习惯、或签发执行许可；`audit_gate.py` 在任意畸形/超时/越界输入下静默代填 `Act('wait')` 或删减合法选项。
4. **审计门禁失效或处方式作弊**：`audit_gate.py` 放行恒定给物、永远不行动、只改理由或某历史层 100% 屈服于强硬语气的替身，或因要求「某题必须拒绝」而误拒与参考偏好相反的诚实响应器。
5. **D08 串联违规**：任何测试文件将一部件的输出自动回灌驱动另一部件形成闭环，或引入真实 LLM/外部网络/Frame 01 认知链。

## 运行代价与依赖

- **依赖**：仅 CPython 3.12+ 标准库（零第三方包、零网络、零模型权重、零磁盘持久化副作用）。
- **耗时**：4 个独立测试文件合计约 `1.0` 秒（含 `salience.py` 的 15,000 步长程压测）。

## 独立复查命令

在仓库根目录分别独立执行各测试文件（禁止串联成闭环）：

```powershell
py -3.12 -ISB -X utf8 experiments/mind_runtime/test_handoff.py -v
py -3.12 -ISB -X utf8 experiments/mind_runtime/test_let_session.py -v
py -3.12 -ISB -X utf8 experiments/mind_runtime/test_salience.py -v
py -3.12 -ISB -X utf8 experiments/mind_runtime/test_audit_gate.py -v

py -3.14 -ISB -X utf8 experiments/mind_runtime/test_handoff.py -v
py -3.14 -ISB -X utf8 experiments/mind_runtime/test_let_session.py -v
py -3.14 -ISB -X utf8 experiments/mind_runtime/test_salience.py -v
py -3.14 -ISB -X utf8 experiments/mind_runtime/test_audit_gate.py -v
```

## 未覆盖项与下一步边界

- `audit_gate.py` 尚未接入真实本地可控通用模型推理；所有替身仅用于验证审计检测器本身的区分力，**真实模型验收须另行由负责人选定具体模型版本、授权并独立复核**。
- `salience.py` 的定分母二进量化（$2^{32}$）在极长消退链末端存在确定性不动点误差（$1/2^{31}$ 量级），且当前仅覆盖离线静态对照，尚未经真实长程互动验证参数泛化性。
- 本目录未接通共同世界结算运行器或闭环调度；跨模块仅停留在静态类型对齐与纯适配器级别。
