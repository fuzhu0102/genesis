# C4 / M｜撤掉预填关切后，过往经历怎样分开影响注意、习惯与惦记？

[现行架构总纲](../docs/architecture.md) · [主线工作地图](../docs/README.md) · [设计边界](../docs/decisions/index.md) · [避坑指南](../docs/pitfalls.md) · [习惯与改道](habits.md) · [主体接续](../docs/continuity/subject.md) · [实验实现](../experiments/mind_runtime/salience.py) · [独立对照](../experiments/mind_runtime/test_salience.py)

> 本稿记录 C4 / M 方向的独立部件研究与匿名静态复现。**未接入显式决策模型，未运行闭环，不构成主体同一性或主观体验（qualia）的证明。**

## 要分辨的问题

[架构总纲](../docs/architecture.md)与 [#50](https://github.com/fuzhu0102/genesis/issues/50) 提出两个直接问题：

1. **拿掉开发者手填的关切，过去的经历还能影响本人先注意什么吗？** 修桥结束很久以后，乙还会走到河边。这究竟是惦记没做完的事、被与过往体验相连的水声吸引，还是脚下在岔路口走惯了？把水声移到另一条路，另给一份桥已完工的消息，再分别检查**最先注意到什么**、**脚下准备怎么走**、**未决事项是否仍被唤起**，而不替乙决定最后愿意去哪儿。
2. **遗忘细节与非陈述影响能否解耦？** [主体接续研究稿](../docs/continuity/subject.md)追问：忘记一件事的具体日期与细节后，它是否仍可能影响注意偏向、习惯或回避？反过来，能完整复述原文，原有影响却已消退或丢失，怎样发现？

若只能靠开发者预先写一句「乙喜欢水声」，或靠 `health * 8 + ...` 这类手写标量奖赏把多通道生理体验折成单一效用（见[避坑指南 §1](../docs/pitfalls.md) 与 [D12](../docs/decisions/index.md)），测到的仍是读取设定而非内生形成。

## 公开研究读到了什么（已核验引用）

以下仅列出经 DOI 与摘要/综述核对的公开研究；**未在仓库中复现原始动物或人类实验**，文献仅作为机制分解与反例来源，不把生物实验结论直接写死成固定阈值。

- **经验驱动的注意捕获（价值历史 ≠ 当前任务目标 ≠ 物理显眼度）。** Anderson、Laurent 与 Yantis（2011）发现，原本中性的刺激一旦与历史奖赏配对，即使在后续任务中与当前目标无关且物理上并不显眼，仍会非自愿地捕获视觉注意。[1] Anderson 与 Yantis（2013）进一步报告，此类价值驱动的注意捕获在缺乏持续强化的一段时间后仍可跨日持久存在。[2]
- **激励显著性（「想要/捕获」）不等于主观享乐（「喜欢」）。** Berridge（2007）在多巴胺综述中区分了 hedonic *liking*（享乐体验）、associative *learning* 与 incentive salience *wanting*（线索触发的动机显著性），说明线索获得注意与动机牵引力不能直接等同于证明主观「喜欢」。[3]
- **认识论惊奇与主动采样（无外在生理缓解也能驱动注意）。** Gottlieb 与 Oudeyer（2018）综述了主动采样与好奇心研究，指出不确定性降低、学习进展与新异性等内部认识状态本身即可独立引导注意分配与信息搜索，而不必依赖即时的外在生理奖赏。[4]
- **基于不确定性的习惯与目标导向竞争。** Daw、Niv 与 Dayan（2005）提出模型化目标导向控制与模型无关习惯控制之间存在基于不确定性的竞争；当习惯系统在当前情境下存在高不确定性或冲突时，控制权倾向交回显式推理。[5] 与[习惯与改道](habits.md)中的反例一致，重复次数本身不能等价于习惯必然形成，当次压制也不等于长期改写。
- **前瞻记忆的多过程提取。** Einstein 与 McDaniel（2005）提出前瞻记忆的多过程框架：未完成的个人打算既可经由主动监控，也可在遇到目标线索时被**自发提取**进意识，与无目的的运动惯性不同。[6]
- **陈述记忆与非陈述记忆的系统分离。** Squire（2004）梳理了陈述性记忆（依赖海马/内侧颞叶，支持回忆事件时间、地点与经过）与非陈述性记忆（习惯/技能、条件化情绪与线索显著性）在脑系统上的分离：丧失具体事件回忆后，非陈述性的技能与线索反应仍可保留。[7]
- **消退不是擦除，而是新的抑制学习；预暴露导致潜伏抑制。** Bouton（2004）指出经典消退并非抹去原始联结，而是在无强化暴露下学习新的抑制痕迹，因此原联结可在再配对或情境变化时更快重现。[8] Lubow 与 Moore（1959）报告潜伏抑制（latent inhibition）：中性刺激在未强化前若已被反复暴露，后续单次偶发配对更难立刻形成强条件联结。[9]

## 工程假设与三路解耦设计（推测与构造，非生物学定论）

对应上述分离，[salience.py](../experiments/mind_runtime/salience.py) 用纯 CPython 标准库与确定性二进定分母有理数（`fractions.Fraction` 配合 `QUANTUM_DENOMINATOR = 2**32 = 4,294,967,296` 的精确整数 round-half-even 量化 `quantize_unit`）构造了**四块状态分离、只上报不裁决**的领域无关基底，严守 [D06、D11、D12](../docs/decisions/index.md)：

| 组件 | 负责状态 | 不存什么 / 禁止什么 | 关键工程假设（可替换，无生物学定值依据） |
| --- | --- | --- | --- |
| `SalienceStore` | 各通道独立的 `(cue, provenance, channel)` 兴奋痕 `excitatory` 与抑制痕 `inhibitory`，及线索总暴露次数 `cue_exposures` | **不存事件日期、不存 `episode_id`、不存跨通道权重标量**，不硬编码任何领域名词；存入的 `excitatory`/`inhibitory` 分母均受 `<= 2**32` 约束 | `acquisition_rate=1/3`、`extinction_rate=1/4`、`capture_threshold=1/4`；单通道幅值经无量纲映射 `m/(m+1)` 归一避免单位偏置；首次为某 `(cue, provenance, channel)` 建立痕迹时，读取 `cue_exposures` 中该线索此前**全部**暴露次数 `prior_n`（不限于纯中性预暴露），由 `base_inh = prior_n / (prior_n + 2)` 经本次配对衰减为 `quantize_unit(base_inh * (1 - alpha))`；每次更新均以 `quantize_unit` 量化回 `[0, 1]` 二进有理格；有效显著性 `effective = excitatory * (1 - inhibitory)`（分母恒 `<= 2**64`）；多通道信号原样并列上报，仅按单通道峰值 `max` 排序而非加权求和 |
| `HabitStore` | 仅限**非社交物理动作**的 `(context_key, act)` 重复次数、纠正次数与强度 `strength`（量化分母 `<= 2**32`） | **绝对拒收 `SOCIAL_VERBS`（`offer`/`give`/`take`）、任意带 `peer` 动作及自定义社交动词**；不存日期、不存目的 `matter_id` | `practice_rate=1/3`、`override_decay=1/3`、`preparation_threshold=1/2`、`min_repetitions=2`；`prepare_habit` 固定标记 `origin='habit_prepared'`、`is_explicit_intention=False`、`purpose_matter_id=None`；同分竞争动作返回 `None`（不按字典序强选），区分当次 `suppressed_acts` 压制与长期 `record_override` 衰减；传入 `tick` 时同样拦截未来情景 |
| `ProspectiveStore` | 本人显式建立的未决事项 `ProspectiveCommitment`（规范排序的 `trigger_cues` 或逻辑 `tick`）与状态变更审计链 | **无固定日期静默删除**；外部消息不自动篡改内部状态，须经个人完工信念 `record_completion_belief` 或显式撤回 `withdraw_commitment` | `ProspectiveCommitment` 强制 `status_history` 尾条与 `status`/`resolution_tick`/`resolution_basis_ref` 一致，通过 `add_commitment` 或直接构造写入的已关闭事项均保留 `resolution_tick`；每次关闭/重开均要求 `basis_ref` 且 `tick >= max(created_tick, resolution_tick, last_history_tick)`；`surface_attention` 拒绝任何 `created_tick > tick`、`resolution_tick > tick` 或 `status_history` 含未来时刻的事项 |
| `EpisodicArchive` 与 `forget_episodes` | 陈述性情景记录（含 `episode_id`、`tick`、语境、线索、通道变化、附注）及已遗忘计数 | `forget_episodes` 只移出陈述细节，**绝不触碰**非陈述显著性、习惯或未决事项 | `surface_attention` 仅按实际配对通道回查现存情景（`recall_supporting_salience`），拒绝未来情景（`ep.tick > tick`），并交叉校验 `declarative_recall` 与 `recalled_episode_ids`/`recalled_ticks` 一致性；已遗忘时返回空日期元组并标明 `unrecalled_nondeclarative_trace`，**绝不编造遗忘日期，也不误把后续中性偶遇归因为起初形成原因** |

**非规范性硬边界（D12）与反裁剪校验：** `AttentionReport`、`surface_attention` 与 `prepare_habit` 一律强制非空 `legal_acts` 必须包含 `None`（与 `handoff.OptionEnvelope` 反裁剪规则一致，仅空集允许表示失活个体），从不裁剪 `legal_acts`，从不铸造 `DecisionCap`、`MotorTrace`、`MatterDecision` 或 `OrthogonalCommit`，也不输出「应该去哪儿」。`AttentionReport.all_perceived_cues` 与 `ProspectiveCommitment.trigger_cues` 均按规范序排列，消除输入排列顺序泄漏。

**对抗复核发现的 P0 缺陷与定分母量化修正：** 独立对抗复核（Cross-Auditor A）在初版无界 `Fraction` 实现中复现了真实的分母指数爆炸崩溃——超长序列会在 `encode_*` 触发 CPython 4,300 位整数转字符串限制（`ValueError`）：变幅度 `observe_experience` 在 `N = 4,727` 步崩溃、中性消退（`extinction_rate = 1/4`）在 `N = 7,143` 步崩溃（甚至低于测试中的 `tick = 9999`）、`HabitStore` 重复执行（`practice_rate = 1/3`）在 `N = 9,013` 步崩溃。现已将全部递推存储量（`SalienceTrace.excitatory`、`SalienceTrace.inhibitory`、`HabitEntry.strength`）改为每次更新后经 `quantize_unit` 确定性 round-half-even 量化到固定二进格 `2**32`：存储分子分母恒为 `O(1)`（至多 10 位十进制整数），单步量化误差上界 `<= 2^-33`（约 `1.16 × 10^-10`），在 `15,000` 步压力测试中零崩溃且跨平台逐字节一致。

## 可复现判别例与对照结果（实测）

全部检查位于 [test_salience.py](../experiments/mind_runtime/test_salience.py)。每项测试使用**独立手写的匿名合成输入**，不把上一环或他部件的输出串给下一环。已在 Windows x64 上分别于 CPython `3.12.10` 与 `3.14.3` 通过（同时支持脚本路径与包路径 `experiments.mind_runtime.salience` 导入）：

```powershell
py -3.12 -B -m unittest experiments/mind_runtime/test_salience.py -v
py -3.14 -B -m unittest experiments/mind_runtime/test_salience.py -v
```

### 1. 「移走水声 + 桥已完工」四向解耦对照与匿名符号同构

无任何开发者预填偏好文本。空历史基线中，`sound:water`、`path:east` 与 `crossroads` 均产生**零捕获、零唤起、零习惯准备**。仅通过 3 次含 `sound:water` + `path:east` 的生理缓解经历、5 次仅含 `path:east` 的中性经过（使 `path:east` 有效显著性消退至 `550829555685/4398046511104 ≈ 0.1252 < 1/4`，逼近无量化理想值 `513/4096`；而未暴露的 `sound:water` 保持 `2266788295/4294967296 ≈ 0.5278`，距理想值 `19/36` 差 `< 2^-31`）、4 次岔路口向东步行的运动重复，以及 1 条未决事项 `bridge_work`，在独立探针下得到四向分离：

| 独立探针 | 捕获到的线索与位置（`SalienceStore`） | 唤起的未决事项（`ProspectiveStore`） | 脚下准备动作（`HabitStore`） | `legal_acts` 是否完整保留 |
| --- | --- | --- | --- | --- |
| 空历史基线 | 无（`()`） | 无（`()`） | `None` | 是（含 `None` 未裁剪） |
| 探针 A：水声在东，桥未完工 | `sound:water @ east`（`interoceptive_relief_cue`，`2266788295/4294967296`） | `bridge_work`（`prospective_commitment`） | `move(2,0)`（东，`habit_prepared`，无目的） | 是 |
| 探针 B：水声移北，桥未完工 | `sound:water @ north`（`2266788295/4294967296`） | `bridge_work` | `move(2,0)`（东） | 是 |
| 探针 C：水声移北 + 收到 `bridge_finished` 形成完工信念 | `sound:water @ north`（`2266788295/4294967296`） | 无（`()`，已记 `completed_belief`） | `move(2,0)`（东） | 是 |
| 探针 D：同探针 C + 当拍显式压制东移 | `sound:water @ north`（`2266788295/4294967296`） | 无（`()`） | `None`（当拍停步准备） | 是 |

将上述全部领域名词替换为完全不透明符号（`ent_7`、`cue:alpha`、`cue:beta`、`ctx:k4`、`ch:0`、`loc:x1`/`loc:x2`、`Act('glim', (2, 0))`、`matter:m9`、`ref:done_9`）后，所有量化有理数强度与四向解耦结构逐项同构（通过[避坑指南 §8](../docs/pitfalls.md) 领域无关检查）。

### 2. 陈述遗忘与非陈述保留（及反向对照）

- **忘了哪天，影响仍在（Squire 2004）：** 写入第 1、2、3 拍的配对经历与第 12 拍的中性偶遇后，调用 `forget_episodes(..., before_tick=10)` 删除前 3 拍。`surface_attention` 仍以原强度捕获线索、`prepare_habit(..., tick=15, ...)` 仍准备动作，且两者 `recalled_episode_ids` 与 `recalled_ticks` 均为 `()`、`declarative_recall == 'unrecalled_nondeclarative_trace'`——既未虚构第 1–3 拍，也未把第 12 拍中性偶遇误当成缓解显著性的来源。
- **能复述原文，原有影响已失（[主体接续](../docs/continuity/subject.md)）：** 保持 `EpisodicArchive` 完整（第 1–3 拍可全文复述），分别对照「经中性暴露消退 + 本人主动纠正习惯」与「存档恢复错误丢弃非陈述存储（仅恢复陈述档案）」，两种情形下原文回忆都在，而注意捕获为 `()`、习惯准备为 `None`，能与完整存档恢复明确区分。

### 3. 其余机制对照、对抗回归与 D11/D12 负面检查

- **认识论惊奇与习惯化：** 零生理变化下，2 次 `epistemic_surprise=4/5` 使线索获得 `epistemic_surprise_cue`（量化值 `954437177/2147483648`，距理想 `4/9` 差 `< 2^-31`）；随后 3 次零惊奇暴露使抑制增长、有效显著性跌破 `1/4`，而 `excitatory` 仍未擦除。
- **多通道矛盾线索不折叠：** 同一线索同时经历 `ch:a` 缓解与 `ch:b` 冲击时，两个信号各自保留独立 `ChannelSignal`（强校验 `strength == excitatory * (1 - inhibitory)`），等幅不同通道强度完全对称（无隐藏倍率），`active_channels` 仅作透明标注 `channel_currently_active` 而不改写阈值或权重。
- **潜伏抑制与再获：** 预先暴露 10 次的背景线索在单次偶发强缓解后**不捕获注意**（新异线索则捕获）；连续 3 次真实配对后方克服基线熟悉度。未暴露线索在其他线索暴露期间保持精确有理数不变；消退后再配对的恢复速度高于全新线索。
- **新习惯 vs 深习惯纠正与同分避让：** 2 次重复的习惯经 1 次 `record_override` 即低于阈值；5 次重复的深习惯量化强度为 `3729374895/4294967296`（约 `0.8683`，逼近 `211/243`），经 1 次 `record_override` 严格降至 `1243124965/2147483648`（约 `0.5789 > 1/2`），第 2 次降至 `1657499953/4294967296`（约 `0.3859 < 1/2`），而当拍 `explicit_override_all=True` 可立即阻断准备。两项合法习惯同分时返回 `None`。
- **前瞻记忆与时间因果防护：** 推进至第 9999 拍仍触发未决事项；支持空线索时的纯逻辑 `tick` 触发、显式撤回与重开；拒绝未来 `ProspectiveCommitment`（`created_tick > tick` 或 `resolution_tick > tick` 或未来转移）、拒绝经由空 `status_history` 绕过 `resolution_tick` 的时间倒流 `reopen`、并在 `surface_attention` 与 `prepare_habit(..., tick=...)` 中双向拒绝含未来情景的归档查询。
- **长序列压力测试（P0-4）与严格反序列化（P1-6）：** 分别连续执行 `15,000` 步变幅度 `observe_experience`、`15,000` 步中性消退及 `15,000` 步 `HabitStore` 执行+纠正，所有存储分母保持 `<= 2**32` 且 JSON 往返零崩溃。全部 4 个 `decode_*` 函数统一拒绝非字符串、畸形 JSON、`NaN`/`Infinity`、重复 JSON 键、缺键/多余键及错误容器类型（如 `"entries": {}`、`"social_verbs": "give"`），统一抛出 `HandoffError`。
- **D11/D12 负面检查与 AST 审计：** `HabitStore` 拒收全部 `SOCIAL_VERBS`、任意带 `peer` 动作与自定义社交动词；`PreparedHabit` 不可伪造 `fresh_adopt`、`is_explicit_intention=True` 或 `purpose_matter_id`；非空 `legal_acts` 缺失 `None` 在 `AttentionReport`/`surface_attention`/`prepare_habit` 全部被拒；拒绝跨主体混用与浮点数；对 `salience.py` 的 AST 与源码全文审计确认：零 retired Frame 01 导入、零第三方依赖、零领域硬编码词（`water`/`bridge`/`roof`/`fruit`/`wood`/`river`）、零许可/裁决构造调用。

## 失败判据与退修条件

出现下列任一情形，本方案或相应机制即应退修或撤回：

1. **空历史泄密或领域剧本：** 撤掉历史经历后某特定名称线索仍捕获注意，或换用抽象符号后解耦结构/数值发生变化。
2. **隐性代判或裁剪选项（D12）：** 任何路径删除 `legal_acts` 中的合法选项（含缺失 `None`）、引入跨通道手写加权标量（如 `8 * ch_a + ch_b`），或将 `AttentionReport` / `PreparedHabit` 直接转为发令许可。
3. **社交越界或目的倒填（D11）：** 任何社交/涉人动作进入 `HabitStore` 或以 `habit_prepared` 准备；或当前显式思考议题被写成旧运动习惯的事后目的。
4. **虚假回忆、时间穿帮或长程崩溃：** 陈述遗忘后仍返回已忘日期、将无关中性偶遇误标为显著性来源、允许未来承诺/情景进入当前查询、允许倒流重开已关闭承诺，或在 `15,000+` 步更新后触发序列化崩溃。
5. **下游不消费（[避坑指南 §4](../docs/pitfalls.md)）：** 未来接入显式推理过程后，若改换 `AttentionReport` 与 `PreparedHabit` 只能改变事后解释文字，而从未在发令前实质影响过本人的注意核查或动作取舍，则本基底的接口表示需重做。

## 仍未解决的边界与开放限制

- **下游消费者未接通：** 本轮只验证「过往经历能否在无预填设定下形成三路可分离的内部信号」，**尚未接入在许可前读取这些信号的显式思考/推理过程**；「最后愿意去哪儿」仍留待显式决策研究（C3 / C4 下游）另行独立验证。
- **同分线索的字典序排序敏感性：** 与 `prepare_habit` 在动作强度完全打平时返回 `None` 不同，`surface_attention` 需要呈现全部越过阈值的线索；当两个不同线索的 `peak_strength` 完全相等（或同一线索的两个通道信号 `strength` 完全相等）时，当前按 `(cue, locus)` 或 `(provenance, channel)` 字典序破平局。下游消费方（例如把 `AttentionReport` 序列化入模型提示的组装器）须专门开展排列敏感性审计，避免字典序隐式变成选项偏置。
- **不能证明主观「喜欢」或主体同一性（E3）：** 线索捕获注意对应 Berridge 的显著性与 Anderson 的注意捕获，不能推出存在主观愉悦体验（qualia）；四类存储的精确序列化只提供可检测「存档是否丢掉非陈述影响」的必要条件，不能证明暂停恢复或换模型后原主体仍在（见[主体接续](../docs/continuity/subject.md)）。
- **模型简化与量化精度边界：**
  1. **消退的情境依赖（ABA 复现）未细化：** Bouton（2004）指出消退高度依赖情境（换回原情境可触发 renewal），当前 `SalienceTrace` 仅按线索聚合抑制痕，未按 `(cue, context_key)` 细分消退情境。
  2. **跨线索泛化缺失：** 线索按精确字符串符号匹配，不含相似线索间的泛化或感官预条件（sensory preconditioning）链式传递。
  3. **定分母量化不动点与极微增量截断：** 采用 `QUANTUM_DENOMINATOR = 2**32` 后，单步量化误差 `<= 2^-33`；在 `extinction_rate = 1/4` 的持续中性消退下，`inhibitory` 最终稳定于不动点 `1 - 2 / 2**32`（残余有效显著性 `<= 2^-31`，远低于常规阈值），单步变动幅度小于 `2^-33` 的极微更新会被舍入为零。若未来需要表示低于 `10^-10` 的极细概率差异，须显式调整网格分母并重新验证序列化预算。

## Sources

[1] https://doi.org/10.1073/pnas.1104047108 — Anderson, B. A., Laurent, P. A., & Yantis, S. (2011). Value-driven attentional capture. *PNAS*, 108(25), 10367–10371.
[2] https://doi.org/10.1037/a0030860 — Anderson, B. A., & Yantis, S. (2013). Persistence of value-driven attentional capture. *Journal of Experimental Psychology: Human Perception and Performance*, 39(1), 6–9.
[3] https://doi.org/10.1007/s00213-006-0578-x — Berridge, K. C. (2007). The debate over dopamine's role in reward: the case for incentive salience. *Psychopharmacology*, 191(3), 391–431.
[4] https://doi.org/10.1038/s41583-018-0078-0 — Gottlieb, J., & Oudeyer, P.-Y. (2018). Towards a neuroscience of active sampling and curiosity. *Nature Reviews Neuroscience*, 19(12), 758–770.
[5] https://doi.org/10.1038/nn1560 — Daw, N. D., Niv, Y., & Dayan, P. (2005). Uncertainty-based competition between prefrontal and dorsolateral striatal systems for behavioral control. *Nature Neuroscience*, 8(12), 1704–1711.
[6] https://doi.org/10.1111/j.0963-7214.2005.00382.x — Einstein, G. O., & McDaniel, M. A. (2005). Prospective memory: Multiple retrieval processes. *Current Directions in Psychological Science*, 14(6), 286–290.
[7] https://doi.org/10.1016/j.nlm.2004.06.005 — Squire, L. R. (2004). Memory systems of the brain: A brief history and current perspective. *Neurobiology of Learning and Memory*, 82(3), 171–177.
[8] https://doi.org/10.1101/lm.78804 — Bouton, M. E. (2004). Context and behavioral processes in extinction. *Learning & Memory*, 11(5), 485–494.
[9] https://doi.org/10.1037/h0046700 — Lubow, R. E., & Moore, A. U. (1959). Latent inhibition: The effect of nonreinforced pre-exposure to the conditional stimulus. *Journal of Comparative and Physiological Psychology*, 52(4), 415–419.
