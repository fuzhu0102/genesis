# B02｜会用的办法，为什么这次没用？

窗台又湿了。一个人知道可以铺纸找水迹，却怕纸吸走水，反而看不清来路。也可能他已经决定铺纸，只是手里还端着碗。两种情况下，窗台上都没有纸。要区分它们，得分别问：他知道这个办法在什么条件下管用吗？这次选了它吗？现在开始做了吗？这是设例，下面分开看行为研究、工程先例和项目假设。

## 行为研究能说明什么

- **用过不等于一直选。** 解谜盒实验中，先学低效办法、后来实际改用高效办法的儿童里，61 人（85%）至少一次换回旧办法。研究统计的是曾经换回，不能据此认定遗忘了新办法，或反思后决定保留旧意图（PMC9388526，Results → Did children maintain… → Inefficient first condition；Methods → Coding → Reversion）。[12]
- **眼前的动作未必透露所图。** 在等待时长配对的条件下，四只黑猩猩中，多数在能伸手拿到糖时比够不到时花更多时间摆弄玩具（PMC2391227，§2a、§2c、§3 图 1b）。[19] 仅看玩耍，分不清是想玩，还是借此等得更久。
- **追查也可能偏向原判断。** 比较点数时，参与者自由查看两片点阵，越偏看初选的一侧，越可能再选它；由实验者固定呈现时长时，未见同样的显著关联（PMC9038198，Results，实验 1 图 2C、实验 2 图 4C–D）。[10]
- **解释能改变探索。** 婴儿见物体似乎穿墙后，对该物体的额外探索在看见墙上的大洞后消失，实验 3 重现了这一效应（DOI 10.1016/j.cognition.2021.104942，出版页未能打开，仅核作者摘要，实验 1–3）。[13] 这不能证明婴儿形成了可陈述的疑问，也不能把每次停止探索都当成有了答案。

## 工程先例与反例

Jason 的一条路径先找相关、适用的计划，再选方案、形成意图，另行选择要执行的意图；快捷路径却可直接取首个可用选项（`TransitionSystem.java` L522–551、611–625、639–654、662–675、717–731、834–870，短引 “It searches for the first option and automatically selects it.”）。[4] ROS 2 的 `deferred_execution` 测试把接受目标和开始执行分开：调用 `execute()` 前，测试断言目标已活跃但未执行，调用后才断言正在执行（`test_server.cpp` L1184–1193、1202–1221）。[5] 接受后推迟执行，和仍在考虑是否采用，应该有不同记录。

海洋调查方案把目标操作与运动控制分层，遇到异常可从已有目标中另选，也可提出调查异常的新目标（arXiv:2201.08883v1，图 1、§4 第 11–12 页，表 5，短引 “formulate a goal to respond to the anomaly”）。[6] Generative Agents 从事件和想法中生成关注点，按关注点检索，再把想法和依据写回记忆；提取依据出错时还有占位回退（`reflect.py` L21–35、48–55、109–113、121–132）。[8] 写回了想法，不能据此认定原疑问一直保留，也不能仅凭有引用字段就认定证据有效。

**一个能冒充自主性的反例是预排清单。** MIDCA 的信标示例在没有激活类目标时，按索引取出预置目标，列表用尽就返回空（`NBeaconsGoalGenerator.py` L19–40、72–81，短引 `curr_goal = self.goalList[self.currGoalIndex]`）。[7] 哪怕无人发令时也会接着做事，仍可能只是轮到下一项。这里评价的是这一条示例路径，不是整个架构。

以上三篇有全文的行为论文只读所列方法、结果或讨论，婴儿研究仅读作者摘要。海洋调查论文核对图示与算法段落，四份源码按下列固定提交静读，未复现原实验，也未运行外部工程。

## 怎样区分自己的疑问和排好的下一项？

窗台的例子里，能预见纸会吸水，支持他知道办法的局限；决定等放下碗再铺，支持他选了这个办法；纸铺到窗台上，才有这一步的执行证据。等待时若已看清水的来路，他还可以撤回决定。缺少前两类证据时，别从最后的动作倒推。

暂时顾不上时，留下的是未解释的水迹、它为何值得关心，以及什么新线索能区分猜想。后来看到玻璃干而花盆底湿，疑问可以改成「是不是浇水后才漏？」若书已移开、本人也不再好奇，可以带着未知放下。没再提起，单凭这一点分不出搁置、解决和不再关心。

[当前原型](../docs/cognition.md)只实现了其中一小部分：个人近事能改变是否采纳办法，意外能引出关于某个动作和地点的具体问题。新材料可以排除不相容的解释。[争饮对照](cognition.md#什么时候会专门去查)中，留下来的唯一解释也可能是错的。排除全部猜想与本人不再在意是两件事；后者仍没有独立证据。窗台、书和碗没有在原型中实现。

**怎样推翻这个解释？** 让眼前线索相同，分别考察先前见过什么、还在意什么、此刻能否动手。若只凭清单次序和时钟就能同样解释何时重提、为何改问或停止，个人关切的解释就缺少支持。只比较问了多少次、是否找到设计者知道的原因，都回答不了这个问题。

## 同一个猜想，换一种条件还是原样再试？

「饿时能喝到水」预测的是有无饥饿，不是渴不渴。保持饥饿，改在不渴时试，有两个好处：能检查这个猜想是否适用于不同背景，也排除了当下为了解渴才喝的直接动机。在[独立对照](../experiments/frame01/test_challenge.py)里，先前解渴的亲历和眼前水格相同。单独检查普通提议，没有饮水候选。另给议题部件手写的等待提议，有这个疑问才会专门考虑喝水，且会预先写下什么结果能推翻它。换成上次只是专程去查，也不会发起这一次。这些检查没有把一个部件的结果传给另一个。

**只把反例写在行动前，还排除不了机械重试。** 设两份手写材料中，自己都记得上次又饿又渴，喝到了水，也费了力气。现在同样累、同样饿，都不渴。若只看眼下有没有代价，就算把猜想换成预测相反的另一条，也会两次都决定不试。这个反例在权衡部件中复现过。

保持上次的亲历和眼前的身体不变。若剩下的是「饿时能喝到」，照上次结果推测也会喝到，放过这次机会。若换成「渴时能喝到，不渴时喝不到」，沿用上次的结果就会和它冲突，这时采纳，许可只给当拍。反过来，上次若没喝到，重现落空也可能就是想找的反例。把两种结果都测一遍，才能排除只对成功感兴趣的规则。这项局部对照没有证明两组相反的猜想都已从空历史形成。另见[争饮例的纸面推演](cognition.md#不渴时还会给最后的猜想找反例吗)。

也有理由原样再试。两人都站在水边，不等于他们每次都会同时伸手。即使个人能分辨的条件完全一样，共同裁定也可能不同。[当前方案](../docs/concern.md)优先找变过的条件，能少做一些重复尝试，却会漏掉这样的反例。若经常只在同一组条件下得到相反结果，就应重新比较两种查法。未做连续测量，尚不能判断哪种代价更低。

## 两处水源，哪次落空改变了选址？

甲泉在左，乙泉在右，口渴的人站在中间。它这次想去乙泉。若只看这个动作，连它是否记得上次在甲泉落空都说不准。把上次换成普通解渴时落空，或者把两次落空合成同一句提醒，眼前都可能出现相同的选择。

[双泉对照](../experiments/frame01/test_springs.py)给各部件分别写一份材料，没有把输出传下去。甲、乙按坐标先后进入规划。没有别的线索时，两个一步方案同分，甲排在前面。只给甲处落空的线索，乙排到前面。只给乙处落空，或两边各落空一次，仍选甲。这里能确定的变化是[这一次比较](../experiments/frame01/planning.py)的次序，不是本人原先已经决定去甲。

**两种判断还可能指向不同地方。** 在甲先喝到一次，后来意外落空一次，之后休息。手写的近事里，喝到的那次净得为正，落空的那次损失相同，但它原本以为能喝到。[直觉](../experiments/frame01/experience.py)把意外的损失看得更重，又让原地经历比异地类比更有分量，提议选乙。另给规划部件手写的甲处成功和落空线索，两种结果在估算受阻风险时相抵，它选甲。若核对记录时要求直觉和规划总选同一处，反倒会拒绝这份有根据的分歧。

[检索](../experiments/frame01/association.py)保留的短句没有日期。若专门查证和普通饮水都在甲处落空，就算确实因此改选，也不能从一句 `drink:blocked@0,0` 指定是哪一次。反过来，一次亲历即使还在，眼前的情境与旧事不同，它也可能没有进入这次规划。核对时要查当时能想起哪些事、哪些短句被选中，不能从最后喝到了水倒推某次查证值得。

这组材料能分辨特定的候选换位，不能证明查证带来净收益。旧承诺仍可胜过新候选，身体也可能拦住已获许可的动作。没有从空历史推到这组经历，更没运行这段生活。尤其是，人完全可以在不再想追问原因以后，仍记得在哪儿吃过亏。[是否继续在意](../docs/concern.md)还需要独立的依据。

## Sources

[4] https://raw.githubusercontent.com/jason-lang/jason/487a7d7367a26c152333fc5cdb30f91da03d75db/jason-interpreter/src/main/java/jason/asSemantics/TransitionSystem.java — TransitionSystem.java
[5] https://raw.githubusercontent.com/ros2/rclcpp/7c1ae1907a37719620ea0424fb581e65e6b06adb/rclcpp_action/test/test_server.cpp — test_server.cpp
[6] https://arxiv.org/pdf/2201.08883v1 — The Rational Selection of Goal Operations and the Integration of Search Strategies with Goal-Driven Autonomy
[7] https://raw.githubusercontent.com/COLAB2/midca/abd41ab91d8a4e9582860a55b5b10657d0a560e0/midca/modules/interpret/NBeaconsGoalGenerator.py — NBeaconsGoalGenerator.py
[8] https://raw.githubusercontent.com/joonspk-research/generative_agents/fe05a71d3e4ed7d10bf68aa4eda6dd995ec070f4/reverie/backend_server/persona/cognitive_modules/reflect.py — reflect.py
[10] https://www.ebi.ac.uk/europepmc/webservices/rest/PMC9038198/fullTextXML — Humans actively sample evidence to support prior beliefs
[12] https://www.ebi.ac.uk/europepmc/webservices/rest/PMC9388526/fullTextXML — Cognitive flexibility supports the development of cumulative cultural learning in children
[13] https://www.ebi.ac.uk/europepmc/webservices/rest/search?query=DOI%3A10.1016%2Fj.cognition.2021.104942&format=json&resultType=core — Violations of expectation trigger infants to search for explanations.
[19] https://pmc.ncbi.nlm.nih.gov/articles/PMC2391227/?report=classic — Chimpanzees use self-distraction to cope with impulsivity - PMC
