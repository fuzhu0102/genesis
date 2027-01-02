# 研究索引｜哪些证据会改变设计

[主线工作地图](../docs/README.md) · [架构总纲](../docs/architecture.md) · [实验与实现](../experiments/README.md) · [贡献指南](../CONTRIBUTING.md)

想补研究，先选一个现有解释，再找一个能和它竞争的解释。给出什么观察能分开两者、什么仍分不开。下面按证据能回答的问题找原文。

## 本人看到、想到和愿意做的事有何区别

- [没人出题时，个体为什么会惦记一件事](goal_formation.md) → [从可能到采纳的设计候选](../docs/goal_formation.md)。用本人过往、同样的机会和相反解释，区分想象、提及、关切和行动。
- [预测依据](forecast.md) → [Frame 02 的独立对照](../experiments/frame02/README.md)。相同成败，调换亲历线索和后果的配对，估计会变；不证明因果、意愿或本人已经使用估计。
- [习惯与改道](habits.md) → [现行分工与检验](../docs/architecture.md)。文献、工程先例和工作假设分开读。能按惯例走，不等于今天仍有同一目的。
- [跨经历联想](associations.md)与[四份独立反例](experience_edges.md) → [可复算的研究候选](../experiments/associations/README.md)。同一个人能串起两段经历，不能据此把它们合成一次亲见。另查来源、画面外知情、撤回和思考时点。
- [谁能暂缓](authority.md) → [决定权重审](../docs/authority.md)。旧控制器和校验都可能代判。研究新机制时，可以复用这里的问题，不能复用指定的选择作答案。
- [内生显著性与习惯/遗忘解离（候选）](endogenous_salience.md) → [独立边界检查](../experiments/mind_runtime/README.md)（[C4 焦点](../docs/README.md)）。诚实分离有损单线索边际层与按需联合情景回查（正面回应 [#59](goal_formation.md) XOR 反例），习惯准备仅输出带 `habit_ref` 且 `is_permit=False` 的待比较线索。
- [受控通用模型接入与去偏见方向性审计（候选）](model_onboarding_audit.md) → [独立边界检查](../experiments/mind_runtime/README.md)（[C3 焦点](../docs/README.md)）。立场与身体执行解耦、缺门禁默认 `unknown_unchecked` 不派发，并以四分桶方向性语气审计区分顺从、反向抵制与横向重权衡。

## 同一份记录能证明多少

- [共同资源会不会交两次](frame01.md)与[多方知情表](../docs/continuity/world-cases.md)：一人获准、双方同意、实际可行是不同的判断。前者涉及旧部件，后者是设计对照。
- [多方证据接触账本、双方独立许可与保守事件地平线（候选）](world_epistemics.md) → [多方知情与地平线检查](../experiments/world_epistemics/README.md)（[D1 焦点](../docs/README.md)）。世界只保留接触到的原件证据而不替人消解矛盾，交付须交接双方独立许可，跳拍强制 fail-closed 覆盖证书保护远方未发令者。
- [睡眠与暂停](b02/sleep.md)、[人体研究与数值口径](b02/measures.md)和[汇总数据](b02/measures.csv)给出类比与限度。结合[静态反例](../experiments/b02/checkpoint.md)读[主体接续](../docs/continuity/subject.md)。不能用记录相符证明原主体延续，也不据此重启实验。
- [随机状态归属、写权隔离、计算停止与按时点名册灾损边界（候选）](continuity_and_fencing.md) → [连续性审计夹具](../experiments/continuity_audit/README.md)。以 `PopulationTimeline` 按拍号核对全员与物件防旧名册误杀新档，将存储写隔离、计算终止与 `e3_subject_continuity='continuity_unproven'` 硬拆为永不互替的三项一级字段。

## 历史依据

[为什么会用却没用](choice.md)、[同一身体的分工](cognition.md)中的手写取舍仅作反例或纸面对照。[第一版研究](final-v1/index.md)对应 [V1 设计](../docs/final-v1/index.md)和 [B01 分项结果](../experiments/final-v1/index.md)，不能替代现行验收。

新材料请写清：原论文、源码或数据的具体位置，读了哪部分，哪些是作者报告、自己复现、源码推断或待验假设。指出对应的问题和设计取舍；若有实现，互链到部件与独立检查，并按[站点说明](../site/README.md)更新受影响的证据记录。
