# 实验与实现索引｜从证据找到对应版本

[主线工作地图](../docs/README.md) · [决定权重审](../docs/authority.md) · [研究索引](../research/README.md) · [贡献指南](../CONTRIBUTING.md)

**这里没有可启动的世界。** 比较部件时先读[有效决策](../docs/decisions/index.md)。本阶段只做静态接线、只读展示与明确获准的独立检查。不同部件分别准备匿名合成材料；不串联、不回灌。即使只跑一次、跨进程或先写入文件，也不能把前一环的结果交给下一环。先看测试、辅助函数和输入来源，不要从根目录批量运行实验。

## B02 现行工程：三个独立部件

[Frame 02 的假设、反例和分项检查](frame02/README.md) · [研究依据](../research/forecast.md)。以下每行单独阅读，不是调用顺序。

| 要核对什么 | 实现和独立材料 | 已知边界 |
| --- | --- | --- |
| 本人能看到和听到什么 | [perception.sense](frame02/perception.py) · [观察对照](frame02/test_perception.py) | 可见空格、未认出、视野外有区别。消息来自给定材料，尚无真实投递。 |
| 没发令也有经历吗 | [personal.remember](frame02/personal.py) · [记事对照](frame02/test_personal.py) | 可记录身体变化和表态。回执另备；不反推本人为何没有发令。 |
| 哪些经历会改变事前估计 | [forecast.forecast](frame02/forecast.py) · [预测对照](frame02/test_forecast.py) | 给定记忆、所见和备选办法，区分直接经验、类比和未分配份额。没有本人取舍的调用者。 |

## B02 研究候选

[哪些时点必须放在一起想](experience_contrasts/README.md)用匿名旧片段寻找不能合并的频数表，列出能区分两种解释的缺项组合。[研究范围](../research/experience_contrasts.md)仅限资料里的差异，不决定本人要不要查证。

[两次经历之间的联系](associations/README.md)用独立手填的个人记录查找共同线索，另有四份各自取材的纸面检验。[研究依据](../research/associations.md)说明为什么能找到关联仍不能证明本人愿意行动。未接入 Frame 02。

## B02 旧工程与暂停路线

- [Frame 01](frame01/README.md)：旧控制链退役。[入口](frame01/wiring.py)拒绝执行，[旧控制器](frame01/controller.py.txt)仅供静读。世界、运动、存储等旧部件的局部证据见[系统卡](../docs/progress/frame.json)。[早期视野与选择对照](frame01/test_frame.py)等旧测试里的指定选择不是新实现应该复现的行为。
- [旧实验设计与开发数据](b02/README.md)：[预检](b02/preflight.md)、[首轮记录](b02/wave01.md)、[设施对照](b02/checkpoint.md)各有范围。[公开视图检查](b02/test_views.py)和[判断器开发例](b02/devtest.py)只涉及离线材料。[物理探索](b02/contact.md)不计入主线进展。原同一性实验暂停，不能据此恢复或重跑。

## B01 历史基线

[离线分项结果](final-v1/index.md) · [规程](final-v1/protocol.md) · [调用清单](final-v1/calls.md) · [P0](b01/README.md) · [P1](b01/p1.md) · [P2](b01/p2.md) · [P3](b01/p3.md) · [P4](b01/p4.md)。[两窗修订](window_v2/README.md)是结题后的另一组开发例。公开例子不等于正式验收，不能改写冻结结果或启封留出题。

查 P1 的数据契约时，另见[数值及记录约束](b01/p1_base.py)和[字段白名单](b01/p1_shapes.py)。

## 独立研究候选

[没有任务时怎样提出新问题](goal_formation/README.md) · [设计和交接](../docs/goal_formation.md)。亲历组合、解释分歧、记忆联系、同景提及、付出重估和社会线索分别检查。没有接入个人过程或世界。

## 提交新部件

给出实现位置、资料归属、状态变化、使用者、正常和失败路径。把「尚未研究、已有方案、测试替身、真实实现、独立验证、静态接线、实际联试」区分开；未核实就写未核实。只检查文件链和网站，见[站点说明](../site/README.md)，无需执行本目录代码。
