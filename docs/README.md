# 主线工作地图｜从一个问题找到代码、证据和下一步

[项目首页](../README.md) · [现行架构总纲](architecture.md) · [有效决策](decisions/index.md) · [避坑指南](pitfalls.md) · [研究索引](../research/README.md) · [实验索引](../experiments/README.md) · [贡献与交接](../CONTRIBUTING.md)

**B02 研究的是每个人怎样在同一段世界历史里继续生活。** 目前能单独检查一个人看见了什么、记下了什么、据此能估计哪些后果。仍缺一个人怎样产生自己的办法，在发令前考虑这些后果，过一阵还能接着想。世界也还不能把共同后果可靠地交还给每一位受影响者。入口锁止，闭环未运行。

第一次来，先读总纲里的桥例，再挑下面一个问题。**读文件时可以沿着前后关系追查；做检查时不能把一个部件的输出交给下一环。** 每项获准的离线检查另备有限、匿名的合成输入，测试、演示、CI 也一样。不要启动世界、持续个体或 Minecraft，不接真实身份、不分叉、不恢复、不训练或部署。旧稿里的命令不是许可。

## 从哪件事入手

乙没把木料送来。消息可能没送到，他可能还没想完、不愿送，也可能早就同意了，只是脚步被拦。即使知道他没迈步，也不能替他补上一个理由。下面是当前的三个问题，括号里是需要一起核对的工程系统，具体文件见下表。

- **[C3 想起与采纳](https://fuzhu0102.github.io/genesis/#C3)**（系统 C、M）：读[预测对照](../research/forecast.md)和[谁能否决暂缓](authority.md)。能不能在许可前用上反证，而不是先选好再补理由？可交一份对照：分开改变本人经历和请求者语气，指出哪些信息能到达本人，什么结果仍排除不了模型只是在顺从。主线没有接入负责取舍的推理模型。
- **[C4 愿意付出多少](https://fuzhu0102.github.io/genesis/#C4)**（系统 C、M、B）：从[习惯与改道](../research/habits.md)找两种解释。亲历过漏雨、听说过漏雨、事后才知道漏雨，各自能改变什么？若只有手填「乙在乎屋顶」才有差异，关切的形成仍未解释。可交一个区分注意、习惯与意愿的反例。
- **[D1 提出建议](https://fuzhu0102.github.io/genesis/#D1)**（系统 S、B、C、W）：对照[发令路径](continuity/decision-path.md)和[复议](continuity/reconsideration.md)。甲说了、乙听到了、乙愿意、乙给了本次许可、木料交到甲手里，哪一项有原件？可交一张分人、分时点的知情表，把没有来源的格子留空。

**协调位置：** 先查 [#38 主线讨论](https://github.com/fuzhu0102/genesis/issues/38) 与[在途 PR](https://github.com/fuzhu0102/genesis/pulls)，包括评论和后续提交。决定权与替代路线见 [#46](https://github.com/fuzhu0102/genesis/issues/46)，世界与心智的边界见 [#50](https://github.com/fuzhu0102/genesis/issues/50)。先说明准备补哪项证据、会碰哪些文件和接口，等分工确认。问题开放不代表无人做，参与讨论也不等于获准执行。

## 七个系统，分别缺什么

点系统名查官网的进度卡。中列是可以核对的文件，**旧**表示 Frame 01 的局部依据或反例，不是正式接线。右列是需要研究的交接点，不是已实现的接口。

| 系统 | 从哪里查 | 可接的工作与失败例 |
| --- | --- | --- |
| [W 共同世界与时间](https://fuzhu0102.github.io/genesis/#frame-W) | [多方知情表](continuity/world-cases.md) · 旧 [settle](../experiments/frame01/effects.py) / [争用对照](../experiments/frame01/test_effects.py) | 列出同一时刻谁占用资源、谁受间接影响。横梁和船各有许可，不能因此同时占同一格；不能漏掉无人观察的船夫。 |
| [B 身体与感知](https://fuzhu0102.github.io/genesis/#frame-B) | [sense](../experiments/frame02/perception.py) / [可见范围](../experiments/frame02/test_perception.py) · 旧 [运动](../experiments/frame01/motor.py) / [中断](../experiments/frame01/test_motor.py) | 区分没看见、没认出、看见空处。另查技能如何接续、撤销与受阻，拦下一步不能另选目的地。 |
| [C 心智与决策](https://fuzhu0102.github.io/genesis/#frame-C) | [决定权重审](authority.md) · [forecast](../experiments/frame02/forecast.py) / [预测对照](../experiments/frame02/test_forecast.py) | 估计器只读，备选办法由外部给定。追问谁提出办法、怎样权衡、谁能暂缓。若改过本人经历只改理由文字，不能证明取舍受它影响。 |
| [M 记忆与成长](https://fuzhu0102.github.io/genesis/#frame-M) | [remember](../experiments/frame02/personal.py) / [未发令对照](../experiments/frame02/test_personal.py) | 追查共同结果怎样成为本人可知的回执。保留事件不等于会提取、遗忘、重构或迁移；没发令不等于主动等待。 |
| [S 社会交互](https://fuzhu0102.github.io/genesis/#frame-S) | [送达与署名](../experiments/frame02/README.md) · 旧 [双方许可](../experiments/frame01/test_effects.py) | 核发送、送达、改口和双方许可的先后。手填消息不证明投递，昨日表态不是今日交付许可。 |
| [J 调度与持久化](https://fuzhu0102.github.io/genesis/#frame-J) | [接续问题](continuity/subject.md) · 旧 [Stop / Journal](../experiments/frame01/boundary.py) / [整帧对照](../experiments/frame01/test_boundary.py) | 逐人列出未决思考、在途动作、待投递消息和随机状态的归属。若算得快的人先得资源，或只记发令者，历史就变了。 |
| [O 观察与管理](https://fuzhu0102.github.io/genesis/#frame-O) | 旧 [observe](../experiments/frame01/boundary.py) / [暂停门](../experiments/frame01/test_boundary.py) · [设施反例](../experiments/b02/checkpoint.md) | 列明观察者能核实什么、不能推断什么。仅凭安静不能区分思考、拒绝或宿主故障；不能为排障重写个人经历。 |

例：从 W 查到的旧 `Effect`，不能当作 M 已经收到的 `Receipt`。当事人能知道哪部分？本人没发令却受到了影响呢？把两端字段、谁产生、谁使用、缺少的投递和错误处理写清楚。没找到实际调用点，就写「未接通」。类型相同或两边各自通过都不能补上这段证据。

## 六条研究线怎样横跨系统

工程字母指上表的系统，官网 [A–F 目录](https://fuzhu0102.github.io/genesis/#map)按问题分组。例如 **C3 是问题编号，不是系统 C 的第三个模块**。六条研究线是看同一个人时要问的不同问题，不是六个轮流接管身体的程序。

- **理解、推理、规划、反思与思考接续**（C、M、J）：[怎样改判和续想](architecture.md)？换了话题，旧问题还剩什么依据？[个人思考设计候选](personal_inquiry.md)分开研究何时想起、想到什么和是否继续。
- **直觉、偏好、注意、情绪与动机**（C、M、B）：[走惯了，还是仍想去](../research/habits.md)？撤掉预填偏好再比较。
- **身体技能、执行、中断与保护**（B、C）：[同一身体的旧对照](../research/cognition.md)里，哪个动作有自己的许可，哪个只是后来补出的目的？
- **记忆形成、留存、提取、遗忘、重构与迁移**（M、B、C）：[个人事件](../experiments/frame02/README.md)中没留下什么？忘了细节，习惯是否仍受影响？
- **协同、冲突、否决与身体唯一发令权**（C、B、S）：[谁能挡住决定](../research/authority.md)？按事项保留判断，按许可追查执行，别把旧控制器当仲裁者。
- **共同时间、持续互动与主体接续**（W、S、J、O，涉及所有个体）：[桥下的人](continuity/world-cases.md)与[未完成的判断](continuity/subject.md)分别欠哪些证据？存档能读不证明原决定者接续。

## 资料不一致时看哪里

- **约束与路线**：[决策记录](decisions/index.md)规定边界，注意撤回和替代关系，D11、D12 修正旧认知分工。依[总纲](architecture.md)查当前路线，[避坑指南](pitfalls.md)查推翻旧判断的例子。正式路径一处代判就阻断整个阶段。若发生冲突，指出两处原文，先停有风险的操作，不能取较宽松的解释。
- **当前证据**：[overview.json](progress/overview.json) 记阶段与当前问题，[topics.json](progress/topics.json) 记每个问题的依据和未知，[frame.json](progress/frame.json) 记系统与认知证据。按同一提交核对[研究](../research/README.md)、[实现和检查](../experiments/README.md)。[官网与 JSON](../site/README.md)是这些记录的视图。证据不足按未实现处理。
- **时间与版本**：B01、B02 是研究批次；Frame 01、02 是 B02 内的工程尝试。[V1](final-v1/index.md) 是单身体历史基线。[旧接口](frame01.md)、[旧协同](cognition.md)、[旧关切](concern.md)保留来解释为什么重做。主体接续问题仍在，原同一性实验暂停。
- **候选与协作**：按[贡献指南](../CONTRIBUTING.md)交接。查同题工作可从[单次反事实 #45](https://github.com/fuzhu0102/genesis/pull/45)、[多人记录 #47](https://github.com/fuzhu0102/genesis/pull/47)、[预测与内核 #48](https://github.com/fuzhu0102/genesis/pull/48)、[预测对照 #49](https://github.com/fuzhu0102/genesis/pull/49)、[世界内核 #51](https://github.com/fuzhu0102/genesis/pull/51)追溯。它们是提案入口；是否采纳查终审和 `main` 的实际差异，不从标题、分支或绿灯推断。旧草稿 #41、#42 的处置见[重审记录](authority.md)。
