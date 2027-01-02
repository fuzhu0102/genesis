# C4 / M｜撤掉预填关切后，过往经历怎样分开影响注意、习惯与惦记？

[现行架构总纲](../docs/architecture.md) · [主线工作地图](../docs/README.md) · [设计边界](../docs/decisions/index.md) · [避坑指南](../docs/pitfalls.md) · [习惯与改道](habits.md) · [目标形成与 XOR 反例](goal_formation.md) · [跨经历联想回查](associations.md) · [主体接续](../docs/continuity/subject.md) · [实验实现](../experiments/mind_runtime/salience.py) · [独立对照](../experiments/mind_runtime/test_salience.py)

> 本稿记录 C4 / M 方向的独立部件研究与匿名静态复现。**未接入显式决策模型，未运行闭环，不构成主体同一性或主观体验（qualia）的证明。**

## 要分辨的问题

[架构总纲](../docs/architecture.md)与 [#50](https://github.com/fuzhu0102/genesis/issues/50) 提出两个直接问题，主线新合入的[目标形成研究（PR #59）](goal_formation.md)与[跨经历联想回查（PR #57）](associations.md)又补充了第三项关键边界：

1. **拿掉开发者手填的关切，过去的经历还能影响本人先注意什么吗？** 修桥结束很久以后，乙还会走到河边。这究竟是惦记没做完的事、被与过往体验相连的水声吸引，还是脚下在岔路口走惯了？把水声移到另一条路，另给一份桥已完工的消息，再分别检查**最先注意到什么**、**脚下哪些习惯进入待比较队列**、**未决事项是否仍被唤起**，而不替乙决定最后愿意去哪儿，也不把习惯准备直接当成执行许可。
2. **遗忘细节与非陈述影响能否解耦？** [主体接续研究稿](../docs/continuity/subject.md)追问：忘记一件事的具体日期与细节后，它是否仍可能影响注意偏向、习惯或回避？反过来，能完整复述原文，原有影响却已消退或丢失，怎样发现？
3. **单线索统计的 XOR 盲区怎样诚实补足？** [目标形成研究](goal_formation.md)对本分支早期 `SalienceStore.observe_experience` 提出直接反例：当两份 4 拍记录中每个单独线索（`east`/`west`/`bright`/`dark`）的读数序列均为 `[x, y]`、出现次数完全相同时，只记单线索边际统计必然无法区分回到 `(east, bright)` 时记录一见过 `x` 而记录二见过 `y`。与此同时，如[跨经历联想回查](associations.md)强调的，只读回查必须保留可溯源原件、不把推断当成亲历、也不从 `x`/`y` 直接规定好恶。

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

## 工程假设与多层解耦设计（推测与构造，非生物学定论）

结合 PR #59 与 PR #58 交叉复核意见，[salience.py](../experiments/mind_runtime/salience.py) 用纯 CPython 标准库与确定性二进定分母有理数（`fractions.Fraction` 配合 `QUANTUM_DENOMINATOR = 2**32 = 4,294,967,296` 的精确整数 round-half-even 量化 `quantize_unit`）构造了**五块职责分离、只上报不裁决**的领域无关基底，严守 [D06、D11、D12](../docs/decisions/index.md)：

| 组件 | 负责状态与定位 | 不存什么 / 禁止什么 | 关键工程假设（可替换，无生物学定值依据） |
| --- | --- | --- | --- |
| `SalienceStore`（**有损单线索边际层**） | 各通道独立的单线索 `(cue, provenance, channel)` 兴奋痕 `excitatory`、抑制痕 `inhibitory` 与总暴露次数 `cue_exposures` | **明确定位为有损边际投影（诚实承认 XOR 盲区），不预建 $O(2^k)$ 长期组合表**；不存日期、`episode_id` 或跨通道权重标量；分母恒 `<= 2**32` | `acquisition_rate=1/3`、`extinction_rate=1/4`、`capture_threshold=1/4`；单通道幅值经 `m/(m+1)` 无量纲化；首次建痕时读取 `cue_exposures` 中该线索此前**全部**暴露次数 `prior_n`（不限于纯中性预暴露），由 `base_inh = prior_n / (prior_n + 2)` 经本次配对衰减为 `quantize_unit(base_inh * (1 - alpha))`；每次更新以 `quantize_unit` 量化回 `[0, 1]` 二进格；有效显著性 `effective = excitatory * (1 - inhibitory)`（分母恒 `<= 2**64`） |
| `query_conjunctive_cooccurrence`（**按需只读联合情景回查**） | 仅从本人当前仍可提取的 `EpisodicArchive` 中按当下同时出现的线索回查多线索共现原件（`ConjunctiveRecall`） | **绝不枚举 $2^k$ 线索子集**（只扫描现存情景实际交集，至多 $E$ 个已共现线索组、最坏时间 $O(E^2 \cdot |C|)$）；**不从 `outcome_tags`（如 `x`/`y`）推导好恶**；当不同感知线索不足最小元数时标 `insufficient_cues`（不误归因于无关遗忘），达到最小元数且情景已忘时如实返回空态 `unrecalled_after_forgetting`，绝不编造 | `AttentionReport` 并列输出单线索捕获 `captured_cues`（别名 `.captures`）与 `conjunctive_recalls` 及 `conjunctive_recall_status`；`Episode.outcome_tags` 允许记录无好恶标注的个人读数标签，`factual_outcome_labels` 如实汇总标签、通道变化或中性标记，支持混合结果并列上报 |
| `HabitStore` 与 `prepare_habit` → `HabitReadinessReport`（**待比较非社交习惯线索**） | 仅限**非社交物理动作**的 `(context_key, act)` 重复/纠正次数、强度 `strength`（分母 `<= 2**32`）与确定性溯源编号 `habit_basis_ref` | **绝对拒收 `SOCIAL_VERBS`（`offer`/`give`/`take`）及任何带 `peer`/`resource`/`qty` 的动作**；**绝不单拎唯一“获胜指令”**，**强制 `is_permit == False`**、`is_explicit_intention == False`、`purpose_matter_id is None` | `prepare_habit` 返回按上下文匹配的全部非社交习惯候选列表 `candidates`（含低于阈值与受阻/当拍压制项，标明 `meets_readiness_cue`、`legal_this_tick`、`suppressed_this_tick` 与唯一 `habit_ref`）及 `ready_candidates`、`has_top_strength_tie`；原样保留完整 `legal_acts`，绝不屏蔽较弱习惯或未入习惯库的合法动作 |
| `ProspectiveStore` | 本人显式建立的未决事项 `ProspectiveCommitment`（规范排序的 `trigger_cues` 或逻辑 `tick`）与状态变更审计链 | **无固定日期静默删除**；外部消息不自动篡改内部状态，须经个人完工信念 `record_completion_belief` 或显式撤回 `withdraw_commitment` | `ProspectiveCommitment` 强制 `status_history` 尾条与 `status`/`resolution_tick`/`resolution_basis_ref` 一致，关闭/重开均要求 `basis_ref` 且 `tick >= max(created_tick, resolution_tick, last_history_tick)`；`surface_attention` 拒绝任何未来时刻的承诺或状态跃迁 |
| `EpisodicArchive` 与 `forget_episodes` | 陈述性情景记录（含 `episode_id`、`tick`、语境、线索、`Act`、通道变化、无解释 `outcome_tags` 与附注）及已遗忘计数 | `forget_episodes` 只移出陈述细节，**绝不触碰**非陈述单线索显著性、习惯或未决事项 | `surface_attention` 仅按实际配对通道回查现存情景（`recall_supporting_salience`），拒绝未来情景（`ep.tick > tick`），交叉校验 `declarative_recall` 与 `recalled_episode_ids`/`recalled_ticks` 一致性；遗忘后不编造日期、不编造联合对应、不误把后续中性偶遇归因为起初形成原因 |

**与 PR #57（[associations.md](associations.md)）的分工关系：** PR #57 的 `recall` 解决**跨不同拍、经中间线索连接两段经历**的联想检索（例如河边见乙、果树旁见乙，由河岸找到果树）；本文的 `query_conjunctive_cooccurrence` 解决**同一拍内多线索联合共现**对单线索边际盲区（XOR）的按需回查。两者共享同一核心边界：均为只读快照查询、保留原件 `episode_id`/拍号、不合成虚假亲历、不把回查结果等价为好恶或行动许可。

**非规范性硬边界（D12）与反裁剪校验：** `AttentionReport`、`HabitReadinessReport`、`surface_attention` 与 `prepare_habit` 全部强制 `is_permit == False` 且非空 `legal_acts` 必须包含 `None`（与 `handoff.OptionEnvelope` 反裁剪规则一致），从不裁剪 `legal_acts`，从不铸造任何执行许可或决定。`AttentionReport.all_perceived_cues`、`ProspectiveCommitment.trigger_cues` 与 `Episode.outcome_tags` 均按规范序排列，消除输入排列顺序泄漏。

**对抗复核发现的 P0 缺陷与定分母量化修正：** 独立对抗复核（Cross-Auditor A）在初版无界 `Fraction` 实现中复现了分母指数爆炸崩溃——超长序列会在 `encode_*` 触发 CPython 4,300 位整数转字符串限制（`ValueError`）：变幅度 `observe_experience` 在 `N = 4,727` 步崩溃、中性消退（`extinction_rate = 1/4`）在 `N = 7,143` 步崩溃、`HabitStore` 重复执行（`practice_rate = 1/3`）在 `N = 9,013` 步崩溃。现已将全部递推存储量（`SalienceTrace.excitatory`、`SalienceTrace.inhibitory`、`HabitEntry.strength`）改为每次更新后经 `quantize_unit` 确定性 round-half-even 量化到固定二进格 `2**32`：存储分子分母恒为 `O(1)`（至多 10 位十进制整数），单步量化误差上界 `<= 2^-33`（约 `1.16 × 10^-10`），在 `15,000` 步压力测试中零崩溃且跨平台逐字节一致。

## 可复现判别例与对照结果（实测）

全部检查位于 [test_salience.py](../experiments/mind_runtime/test_salience.py)。每项测试使用**独立手写的匿名合成输入**（AST 静态自检确认 `test_salience.py` 未导入 `WorldSnapshot`/`project_obs`/`project_receipt`/`let_session`/`audit_gate`，严守 D08）。已在 Windows x64 上分别于 CPython `3.12.10` 与 `3.14.3` 通过：

```powershell
py -3.12 -ISB -X utf8 experiments/mind_runtime/test_salience.py -v
py -3.14 -ISB -X utf8 experiments/mind_runtime/test_salience.py -v
```

### 1. 正面回应 PR #59 的 4 拍 XOR 联合线索反例

完整复现 [goal_formation.md](goal_formation.md) 的 4 拍表（记录一：`(east,bright)->x, (west,dark)->x, (east,dark)->y, (west,bright)->y`；记录二：`(east,dark)->x, (west,bright)->x, (east,bright)->y, (west,dark)->y`），在第 5 拍面对 `(east, bright)` 独立检查三组条件：

| 条件 | 单线索边际 `SalienceStore` / `captures` | 联合情景回查 `conjunctive_recalls` | `conjunctive_recall_status` | 结论边界 |
| --- | --- | --- | --- | --- |
| 档案完整 · 记录一 | 四线索边际痕迹与记录二**逐字节相等** | `('bright', 'east') → tag:x`（含 `ep-1` 第 1 拍） | `recalled` | 诚实暴露单线索盲区；联合回查无损分开 |
| 档案完整 · 记录二 | 与记录一**逐字节相等** | `('bright', 'east') → tag:y`（含 `ep-3` 第 3 拍） | `recalled` | 零生理通道（纯 `outcome_tags`）同样可分，不推断好恶 |
| `forget_episodes(before_tick=5)` 后 | 单线索边际捕获仍保留（`recalled_ticks == ()`） | `()`（不编造 `x`/`y`） | `unrecalled_after_forgetting` | 符合 Squire（2004）与 PR #59「细节已忘不得假造联合对应」要求 |

补充压力检查确认：同时输入 30 个感知线索对 4 条现存情景调用 `query_conjunctive_cooccurrence` 仅按已共现交集扫描（最坏 $O(E^2 \cdot |C|)$，零 $2^{30}$ 组合展开）；当感知线索不足 2 个不同符号且档案含无关遗忘时，`conjunctive_recall_status` 如实标为 `insufficient_cues` 而不误归因于遗忘；同一组合既有 `x` 又有 `y` 时并列返回 `(('tag:x', 1), ('tag:y', 1))` 而不选赢家；传入未来情景直接拒收。

### 2. 「移走水声 + 桥已完工」四向解耦对照与匿名符号同构

无任何开发者预填偏好文本。空历史基线中，`sound:water`、`path:east` 与 `crossroads` 均产生**零捕获、零唤起、零习惯候选**。仅通过 3 次含 `sound:water` + `path:east` 的生理缓解经历、5 次仅含 `path:east` 的中性经过（使 `path:east` 有效显著性消退至 `550829555685/4398046511104 ≈ 0.1252 < 1/4`，逼近无量化理想值 `513/4096`；而未暴露的 `sound:water` 保持 `2266788295/4294967296 ≈ 0.5278`，距理想值 `19/36` 差 `< 2^-31`）、4 次岔路口向东步行的运动重复，以及 1 条未决事项 `bridge_work`，在独立探针下得到四向分离：

| 独立探针 | 捕获到的线索与位置（`captures`） | 唤起的未决事项（`triggered_commitments`） | 比较性习惯就绪（`HabitReadinessReport`，`is_permit=False`） | `legal_acts` 是否完整保留 |
| --- | --- | --- | --- | --- |
| 空历史基线 | 无（`()`） | 无（`()`） | `candidates=()`, `ready_candidates=()` | 是（含 `None` 未裁剪） |
| 探针 A：水声在东，桥未完工 | `sound:water @ east`（`interoceptive_relief_cue`，`2266788295/4294967296`） | `bridge_work`（`prospective_commitment`） | `ready_candidates=[move(2,0)]`（附唯一 `habit_ref`，无目的） | 是 |
| 探针 B：水声移北，桥未完工 | `sound:water @ north`（`2266788295/4294967296`） | `bridge_work` | `ready_candidates=[move(2,0)]` | 是 |
| 探针 C：水声移北 + 收到 `bridge_finished` 形成完工信念 | `sound:water @ north`（`2266788295/4294967296`） | 无（`()`，已记 `completed_belief`） | `ready_candidates=[move(2,0)]` | 是 |
| 探针 D：同探针 C + 当拍显式压制东移 | `sound:water @ north`（`2266788295/4294967296`） | 无（`()`） | `candidates` 仍保留东移（`suppressed_this_tick=True`），`ready_candidates=()` | 是 |

将上述全部领域名词替换为完全不透明符号（`ent_7`、`cue:alpha`、`cue:beta`、`ctx:k4`、`ch:0`、`loc:x1`/`loc:x2`、`Act('glim', (2, 0))`、`matter:m9`、`ref:done_9`）后，所有量化有理数强度与四向解耦结构逐项同构（通过[避坑指南 §8](../docs/pitfalls.md) 领域无关检查）。

### 3. 比较性习惯队列、遗忘反向对照与 D11/D12 负面检查

- **比较性习惯就绪边界（复核要求）：** 同一语境下同时存在强习惯（4 次）、弱习惯（1 次，低于阈值）、当下不可行习惯（不在 `legal_acts`）及未入习惯库的合法新动作时，`HabitReadinessReport.candidates` 完整列出全部 3 项语境习惯（各自携带唯一确定性 `habit_ref`、练习/纠正次数、`meets_readiness_cue`、`legal_this_tick`、`suppressed_this_tick`），不掩盖弱习惯也不裁剪新动作；两项就绪习惯强度打平时两者并列保留且 `has_top_strength_tie=True`；伪造 `is_permit=True` 或伪造 `habit_ref` 一律抛出 `HandoffError`。
- **陈述遗忘与反向对照（Squire 2004 / [主体接续](../docs/continuity/subject.md)）：** `forget_episodes(..., before_tick=10)` 删去配对经历后，非陈述单线索捕获与习惯就绪强度不变，既不虚构已忘日期，也不把第 12 拍中性偶遇误归因为缓解来源；反向保留完整档案、消退显著性或纠正习惯（或对照丢失非陈述存储的错误恢复）时，原文可全文复述而捕获为 `()`、就绪习惯为 `()`（但被纠正后的弱习惯仍透明保留于 `candidates` 中供审计）。
- **认识论惊奇、多通道不折叠与潜伏抑制：** 零生理变化下 `epistemic_surprise=4/5` 两次形成 `954437177/2147483648` 捕获并可经中性暴露习惯化；同一线索同时经历缓解与冲击时保留两个对称独立 `ChannelSignal`；预先暴露 10 次的背景线索在单次偶发缓解下不捕获注意，连续 3 次真实配对后方克服熟悉度。
- **新习惯 vs 深习惯纠正、长序列压力与严格反序列化：** 2 次习惯 1 次 `record_override` 即退出 `ready_candidates`；5 次深习惯强度 `3729374895/4294967296` 经 1 次纠正降至 `1243124965/2147483648`（仍就绪），2 次降至 `1657499953/4294967296`（退出就绪）。`15,000` 步变幅度更新、中性消退与习惯更新全量通过且 JSON 往返分母 `<= 2**32`。4 个 `decode_*` 统一按新版 5 字段 `Act(verb, target, peer, resource, qty)` 与 `Episode.outcome_tags` 校验，拒绝 `NaN`/`Infinity`、重复键、缺键/多余键及错误容器类型（如 `"entries": {}`）。
- **D11/D12 与 AST 审计：** `HabitStore` 拒收全部带 `(peer, resource, qty)` 的 `SOCIAL_VERBS`、任意带 `peer` 动作及自定义社交动词；拒绝未来承诺、倒流 `reopen`、未来情景、`legal_acts` 缺失 `None`、纯空白标签与跨主体混用；AST 与源码全文审计确认 `salience.py` 零 retired Frame 01 导入、零第三方依赖、零领域硬编码词（`water`/`bridge`/`roof`/`fruit`/`wood`/`river`）、零许可/裁决构造调用。

## 失败判据与退修条件

出现下列任一情形，本方案或相应机制即应退修或撤回：

1. **空历史泄密或领域剧本：** 撤掉历史经历后某特定名称线索仍捕获注意，或换用抽象符号后解耦结构/数值发生变化。
2. **隐性代判、裁剪选项或把习惯当许可（D12）：** 任何路径删除 `legal_acts` 中的合法选项（含缺失 `None`）、隐藏低于阈值的合法习惯、引入跨通道手写加权标量（如 `8 * ch_a + ch_b`），或将 `AttentionReport` / `HabitReadinessReport` 直接转为发令许可。
3. **社交越界或目的倒填（D11）：** 任何社交/转移/涉人动作进入 `HabitStore` 或 `HabitCandidate`；或当前显式思考议题被写成旧运动习惯的事后目的。
4. **虚假回忆、虚构联合对应、时间穿帮或长程崩溃：** 陈述遗忘后仍返回已忘日期、将无关中性偶遇误标为显著性来源、在情景遗忘后编造 XOR 联合结果、允许未来承诺/情景进入当前查询、允许倒流重开已关闭承诺，或在 `15,000+` 步更新后触发序列化崩溃。
5. **下游不消费（[避坑指南 §4](../docs/pitfalls.md)）：** 未来接入显式推理过程后，若改换 `AttentionReport` 与 `HabitReadinessReport` 只能改变事后解释文字，而从未在发令前实质影响过本人的注意核查或动作取舍，则本基底的接口表示需重做。

## 仍未解决的边界与开放限制

- **下游消费者未接通：** 本轮只验证「过往经历能否在无预填设定下形成可分离的单线索边际显著性、按需联合情景回查、比较性习惯就绪与前瞻提醒」，**尚未接入在许可前读取这些信号的显式思考/推理过程**；「最后愿意去哪儿」仍留待显式决策研究（C3 / C4 下游）另行独立验证。
- **同分排序敏感性：** 当两个不同线索的 `peak_strength` 完全相等、或同一线索的两个通道信号 `strength` 完全相等、或两个习惯在 `candidates` 中强度完全相等时，列表输出按 `(cue, locus)` / `(provenance, channel)` / `_act_sort_key` 字典序规范排列（并在 `HabitReadinessReport.has_top_strength_tie` 显式标出就绪平局）。下游消费方（例如把报告组装入模型上下文的模块）须专门开展排列敏感性审计，避免字典序隐式变成选项偏置。
- **不能证明主观「喜欢」或主体同一性（E3）：** 线索捕获注意对应 Berridge 的显著性与 Anderson 的注意捕获，不能推出存在主观愉悦体验（qualia）；四类存储的精确序列化只提供可检测「存档是否丢掉非陈述影响」的必要条件，不能证明暂停恢复或换模型后原主体仍在（见[主体接续](../docs/continuity/subject.md)）。
- **模型简化与量化精度边界：**
  1. **消退的情境依赖（ABA 复现）未细化：** Bouton（2004）指出消退高度依赖情境（换回原情境可触发 renewal），当前 `SalienceTrace` 仅按线索聚合抑制痕，未按 `(cue, context_key)` 细分消退情境。
  2. **跨线索泛化与长程跨拍关联分离：** `SalienceStore` 与 `query_conjunctive_cooccurrence` 均按精确字符串符号匹配（后者仅查同拍共现，跨拍中间人联想见 [associations.md](associations.md)），不含相似线索泛化。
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
