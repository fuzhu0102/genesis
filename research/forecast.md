# 同样两次落空、两次摘到，下一次的预期为什么不同？

[主线工作地图](../docs/README.md) · [研究索引](README.md) · [Frame 02 的检查范围](../experiments/frame02/README.md) · [估计器](../experiments/frame02/forecast.py) · [独立对照](../experiments/frame02/test_forecast.py)

先分开三个问题：本人见过什么，认为可能发生什么，愿意怎么做。这里检查前两项中的局部机制。预测器不读世界全档，不替人挑选办法。

## 为什么不先把经历折成得失

大鼠感官预条件研究中，奖励训练发生之前，眶额皮层的神经活动已经反映刺激配对。作者还比较了同对线索和跨对线索的反应，见摘要和图 2 附近的结果。[2] 后续研究在学习线索配对时抑制该区域，发现之后的探测中，动物不再表现出对应的价值推断；对照组的反应还受预期奖励贬值影响。见摘要及对先前相关证据的讨论。[1] 这两项来自相互衔接的研究；不能用记录相关性替代干预证据，更不能据此断言某个算法就是动物的机制。

在人类牌组任务中，控制牌组平均价值后，过去遇到的具体物件仍影响选择；控制物件价值后，牌组价值也有影响。见结果中图 2A 附近的两项对照。[3] 另一项研究用混淆矩阵检查能否从行为识别生成数据的模型，不同模型的预测有时很相似。见图 9 附近的模型恢复分析。[6] 将学到的结构用于选择性注意、再改变强化学习关注哪些维度，是一项理论提议。见综述摘要。[7]

据此我保留单次经历及其日期，让预测返回多种仍相容的分组。这里没有复现动物实验、人的策略或强化学习。预测依据也不是主观注意。若缺少亲历或只能看到某个特征和另一个特征一起变化，就要留出不确定性。

## 哪种计算能暴露分歧

对照了两段源码：`CategoricalNB._count` 按特征取值和类别累积计数；River 的 `InfoGainSplitCriterion.merit_of_split` 先核分支支持，再比较划分前后的熵。[4][5] 本轮没有安装、运行或照搬这两个库。我们不想把同时出现的姓名、占格当成两份独立证据，也不想选定唯一的解释。

[预测器](../experiments/frame02/forecast.py)按实际发出指令的动词整理亲历。一次结果包括回执、身体各项变化、物品增减、位移和收到的表态。发了指令却落空和没有发令是两种情况；后者单独成组。每个备选单独计算，输入顺序不改变分布。按动作类型分组是估计器的归纳假设，不能推出不同动作之间无法类比。未见动作只返回证据不足，仍保留该选项。

1. 比较不分组、按一条线索分组、按两条有变化的线索联合分组。只用本次可见字段；过去没看见、看见无人、看见但没认出分开。地点和相对位置都可以成为线索。未指定目标是明确的参数值，与看不见某一格不同。消息按说话人和内容比较，不把每封信的绝对日期当作不同类别。
2. 设已见联合结果种数加一为 K，多出的一类留给未知。每组各类起始计数为一。按亲历顺序，某个结果此前在该组出现 m 次，该组已有 n 条，乘上 `(m+1)/(n+K)`，形成这套分组对整段材料的支持。未知不是一种指定后果。
3. 同一历史分组只计一次。若几种说法对今天分歧，把这份支持均分给不同的匹配方式。各解释按支持归一后混合；今天这一组从未出现过时，该解释的份额全部保留为未分配。合并前保留各组的说明和命中日期。两条线索的上限、加一平滑、各分组等先验和歧义时均分都是本原型的工程假设，无生物学依据。未分配份额不等于全部不确定性，也不是实测错误率。

## 分别检查得到什么

- [感知](../experiments/frame02/test_perception.py)：在视野外换掉地形和人物，局部读数不变；明处的空格、未认出的人和视野外的格子可以区分。[记事](../experiments/frame02/test_personal.py)另用手写视野和回执，未发动作也能留下身体变化和听到的消息。未发动作与主动等待在记录中不同。
- [预测](../experiments/frame02/test_forecast.py)：四次结果依次为落空、摘到、落空、摘到。本人旁边的果格始终有另一个人 P，距离两格的位置有时出现 X。甲组只在落空时见到 X，乙组只在摘到时见到 X。现在见到 X，两组对「摘到」的份额分别为 13/49 和 27/49；「落空」正好相反，其余各 9/49 未分配。远格看不见时，两组对两种已知结果的份额均为 3/7。另给甲组加两条 X 在场却摘到的独立材料，再问时，摘到占 1/2、落空占 3/8。不是重跑，也没有把上次的输出续作输入。
- 姓名和是否有人在历史中始终一起变化。换成 Y，按姓名没有同组证据，按占格仍有。开发中发现按今天的匹配结果分开计权会让同一份历史证据重复：不分组的份额从 2/7 变成 1/6。现在两种解释共享一份历史支持，不分组仍占 2/7。另一个反例是只向 P 交付过，询问给 X 时，原先的算法因过去对象从没变过而直接忽略对象差异。现在仍可类比，但两项未分配份额分别为 1/6 和 7/12。没有给新对象指定信任或拒绝。
- 拆开姓名和占格：让远格始终有人，交替出现 X 和 Y。保持成败顺序，只换两人出现的顺序，见到 X 时对摘到的份额从 13/49 变成 27/49；若有人但认不出，两组都是 6/49，另有 37/49 未分配。这能排除只认占格的解释，不能证明对方做过什么。
- 在独立准备的同动词材料中，首次指定目标或首次省去目标，匹配原参数时未分配 1/6，改变参数时为 7/12。原先四条同动词经历仍可类比，但没有一条与新参数完全相同。未发令的经历也可用于单独估计不发令时的变化，不给主动等待增加证据。
- `turn` 是没有专门规则的符号，给它的是同一动词的独立历史，结果名始终相同。单看持物与听见表态各自都不能区分有无损伤；交换两条线索的组合与代价的配对，预测的损伤倾向也会反转。这不是跨动词迁移，也不证明身体已经支持该动作。

## 反例与下一项检验

具名线索可能只是别人的动作或昼夜的替代信号。遮住远格用的是夜间视距；预测器没有单独使用时刻，不能把这个对照推广为昼夜无影响。样本稀少、观察缺失、结果类别随经历扩张，以及三项以上线索共同起作用，都可能使估计偏离实际。相同动作不等于相同处境。事实检查不排除预测错误，预测份额也不能当作许可。

上述数字是匿名、稀疏、独立准备的部件材料，不是连续生活轨迹。个人状态如何由共同世界产生、本人留意和忘记什么、谁在许可前使用预测，仍须沿正式调用位置核查。另给判断部件独立合成的分布，检验同处境下后果、代价或证据强弱能否影响决定。若只改变描述，或须读取本人得不到的线索才能改变取舍，不能把这一轮记作认知通过。

## Sources

[1] https://pmc.ncbi.nlm.nih.gov/articles/PMC7481003/?report=classic — Responding to preconditioned cues is devaluation sensitive and requires orbitofrontal cortex during cue-cue learning - PMC
[2] https://pmc.ncbi.nlm.nih.gov/articles/PMC5847331/?report=classic — Orbitofrontal neurons signal sensory associations underlying model-based inference in a sensory preconditioning task - PMC
[3] https://pmc.ncbi.nlm.nih.gov/articles/PMC9810331/?report=classic — Uncertainty alters the balance between incremental learning and episodic memory - PMC
[4] https://raw.githubusercontent.com/scikit-learn/scikit-learn/76b1df39352a650940f9e784fff3f1e9af030525/sklearn/naive_bayes.py — scikit-learn · CategoricalNB._count / _update_feature_log_prob
[5] https://raw.githubusercontent.com/online-ml/river/e77f71c0bf19f9a7d58d4de0dcd51ad25ee931b6/river/tree/split_criterion/info_gain_split_criterion.py — River · InfoGainSplitCriterion.merit_of_split
[6] https://pmc.ncbi.nlm.nih.gov/articles/PMC3264902/?report=classic — Inferring Relevance in a Changing World - PMC
[7] https://pmc.ncbi.nlm.nih.gov/articles/PMC6472955/?report=classic — Holistic Reinforcement Learning: The Role of Structure and Attention - PMC
