# 从人体研究里选哪些对照？

[B02 设计稿](../../experiments/b02/README.md) · [可下载的汇总数据](measures.csv) · [先前的睡眠研究](sleep.md)

一次动作做得更好，可能是掌握了新技能，也可能是工具替人完成了动作。做得更差，可能是失去了一项能力，也可能是原有适应与新策略发生了冲突。要检查决定权，先把表现、学习、撤回和后果分开。

## 从动作到选择

**撤掉帮助以后还剩什么？** Mazzoni 与 Krakauer 的研究有 18 名参与者，分两组。[1] 第一组采用明确的瞄准策略，最初抵消了视觉旋转。[1] 停止使用策略、仍有旋转时，平均方向误差为 19°，标准误 3.8°，小于未适应时预期的 45°（方法；结果图 2A，阶段 IV）。[1] 这里撤掉的是策略。我们借用这个对照思路，分列工具在场和撤掉帮助后的表现；两者的差不能直接解释为决定权丧失。

**没有按下，究竟发生了什么？** Schultze-Kraft 等把完成、动作已经开始但中止、早期取消或误报等情况分开。中止占比在三个阶段分别为 2.2%、15.2%、16.3%；早期取消或误报仍有 30.1%、33.5%、30.0%（结果图 3，各阶段按受试者平均）。[2] 图 4 和讨论又以肌电起点区分拦住动作与拦住最终按键。[2] 在项目里，动作准备、不可撤的提交和回执送达也须分开。无法分辨的事件不能都记为主动撤销。人体的毫秒数不决定模拟世界的一拍有多长。

**在旧任务上进步，换个任务呢？** Karni 等报告，练习一套手指动作带来的进步没有同样转移到组成动作相同的另一顺序或对侧手；练习与未练习序列的皮层激活差异在训练中出现。[4] 因此要在同一组成、不同顺序下另查能力范围。表现没有迁移，不等于主体发生替换。

## 从休息到再次决定

Hu 等对睡眠中定向记忆再激活的汇总纳入 91 个实验、212 个效应量、2,004 名参与者。[3] 总体 Hedges’ g 为 0.29，95% 置信区间 0.21–0.38，效应量间异质性 I² 为 71%。[3] 非快速眼动睡眠的技能子分析分别考察动作表现和明确回忆（结果、表 3、图 7b）。[3] 这两项的效应量个数和测量方式不同，不用两项点估计相减推断机制。也不把这篇汇总和它可能覆盖的单篇论文当成两份独立验证。

Einstein 等用当前任务的耗时考察为未来事项持续监测的代价，也考察了自发提取。[5] Bugg 等比较已经履行与未经履行的意图，在任务结束后再次出现提示时，先前是否履行会影响错误执行。[6] 对应的工程问题是：如果检查频率降低，省下的代价有没有换来错过机会？如果旧提示又到了，会不会重开已经取消的事项？它们都不赋予提醒系统替人决定的权力。

## 数据口径

`measures.csv` 每行是一条文献汇总值。`source` 对应下方编号，`stratum` 是原研究的分层，`se` 是标准误，`lo95`、`hi95` 是置信区间，`k_effects` 是效应量个数，空格位表示该行未提取或不适用，绝非零。阶段百分比按原文保留，不反推人数；同一研究的行不当作独立样本。`use` 指向开发对或设计问题，数字不作为模拟器阈值、先验或样本量依据。

前三篇分别查阅了方法及图 2 附近结果、有关停止的结果与讨论、汇总结果与技能子分析。后三篇仅查摘要。没有重做统计分析、收集参与者个人记录或复现实验。这里只据人体研究选择有区别的对照，没有把生物实现定为数字系统的必要条件。

## Sources

[1] https://pmc.ncbi.nlm.nih.gov/articles/PMC6674132 — Mazzoni & Krakauer (2006) · Fig. 2A
[2] https://pmc.ncbi.nlm.nih.gov/articles/PMC4743787 — Schultze-Kraft et al. (2016) · Figs. 3–4
[3] https://pmc.ncbi.nlm.nih.gov/articles/PMC7144680 — Hu et al. (2020) · Results, Table 3, Fig. 7b
[4] https://europepmc.org/article/MED/7675082 — Functional MRI evidence for adult motor cortex plasticity during motor skill learning.
[5] https://europepmc.org/article/MED/16131267 — Multiple processes in prospective memory retrieval: factors determining monitoring versus spontaneous retrieval.
[6] https://europepmc.org/article/MED/24091550 — Controlling intentions: the surprising ease of stopping after going relative to stopping after never having gone.
