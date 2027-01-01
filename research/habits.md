# B02｜走惯的路，为什么还能改道？

**工作假设。** 相似情境下反复实做，可能让旧动作更早进入准备，也可能让相关线索更先受到注意。显式注意可以改变所查线索，抑制旧准备或改选。两路通过同一份动作准备间接影响同一运动状态；运动只执行已下达的变化，报告进度和受阻，不投票，也不从“还在走”反推“仍想去”。这是设计约束，不是人脑结构结论。

## 公开研究读到了什么

- **准备不等于启动。** 练习后改换视觉—动作对应关系，参与者学会了新规则，仓促作答时仍易用旧规则；“先准备、后替换”是作者的模型解释。[1] 影院进食研究中，旧习惯的表现还取决于场景和是否使用惯用手（研究 1、2）。[3] 反例：另一组预注册实验用动作与奖励关系改变来检测习惯，没发现更多练习带来更多习惯反应。[5] 因而不能按重复次数直接判定习惯形成。
- **显式控制能否压住旧动作？** 预先拟好“若遇此线索就……”的计划，对已失去价值的抽象结果有助于抑制旧反应（实验 1、3）；换成零食结果，相对一般目标意向未见优势（实验 2、4）。[9] 当次抑制不等于长期改写，也未单独证明注意是原因。
- **旧经验会把注意带向哪里？** 视觉搜索中，目标常出现的位置可在规律失效后仍有优势。[6] 换到新高频区域后，明确获知规则者在新区反应最快，旧区仍快于一直低频的区域；未获告知者新旧区差异不显著（PMC9206057，Results §Sec7–8，图 2）。[10] 这是搜索史影响注意分配的证据，不足以断言任意运动习惯都能反向改变注意。
- **条件反应另算。** 在声音预测吹气的眨眼任务里，线索易区分时，未报告觉察关联者也出现差异性预期眨眼；两音极相似时未检出显著差异（PMC6970424，图 2、3）。[4] 这里学的是线索与事件的关系，不能拿它替代反复实做形成的动作习惯。
- **撤回准备和中途停下要分开。** 取消待按的键与叫停正在画的节律图形，两项抑制指标未见相关；后者还受运动参数影响。[2] 未见相关不能证明机制完全独立。

## 工程先例与判别例

pyactr 的 `motorset`、`motorcontinue` 分列准备、启动、按键和收尾；相似按键缩短准备，不能据此说它学会了情境习惯（896–967 行）。[7] ROS 2 `DiffDriveController` 保留速度指令，启用超时后逾期把参考值置零，再经限速写入轮速；参考归零不等于身体已停（111–148、195–217、340–354 行）。[8]

**未决。** 设旧路口改道。若只改变以往走法、保持看过的线索相同，先查看的位置不变，只是旧转向准备更快，就不支持“动作习惯改变注意”。若撤去提醒后旧偏向重现，只能说提醒曾压住它。若已经要求停步却因减速仍前移，把余程算成重新选择旧路，就违反了执行边界。

读证范围：论文读摘要，[4][10] 另核上述图文；源码按提交静读指定行。没有复现这些研究。项目部件的手写对照与空历史纸面例另见[迈出的一步究竟是为了什么](cognition.md)。

## Sources

[1] https://europepmc.org/article/MED/31570762 — Hardwick RM et al. (2019) · Time-dependent competition between goal-directed and habitual response preparation. Abstract
[2] https://europepmc.org/article/MED/30825763 — Hervault M et al. (2019) · Cancelling discrete and stopping ongoing rhythmic movements: Do they involve the same process of motor inhibition? Abstract
[3] https://europepmc.org/article/MED/21859902 — Neal DT et al. (2011) · The pull of the past: when do habits persist despite conflict with motives? Abstract
[4] https://europepmc.org/article/MED/31949039 — Bolaram A et al. (2020) · Awareness and differential eyeblink conditioning: effects of manipulating auditory CS frequencies. Abstract
[5] https://europepmc.org/article/MED/41091722 — Molinero S et al. (2025) · The degraded contingency test fails to detect habit induction in humans. Abstract
[6] https://europepmc.org/article/MED/28734549 — Jiang YV. (2018) · Habitual versus goal-driven attention. Abstract
[7] https://github.com/jakdot/pyactr/blob/1deeff8390cc7aefd0bc08c4d88cbc2919c99293/pyactr/productions.py — jakdot/pyactr · productions.py · L896-L967
[8] https://github.com/ros-controls/ros2_controllers/blob/d3497bd46cf8783e89faef6a9bf6e7aaeb535dc0/diff_drive_controller/src/diff_drive_controller.cpp — ros-controls/ros2_controllers · diff_drive_controller.cpp · L111-L354
[9] https://europepmc.org/article/MED/28552168 — Verhoeven AAC et al. (2018) · An experimental investigation of breaking learnt habits with verbal implementation intentions. Abstract
[10] https://europepmc.org/article/MED/35713814 — Hong I et al. (2022) · Habit-like attentional bias is unlike goal-driven attentional bias against spatial updating. Abstract
