# 两次经历之间的联系和四份独立反例

[实验索引](../README.md) · [研究依据](../../research/associations.md) · [四份反例](../../research/experience_edges.md) · [约束](../../docs/decisions/index.md)

这是研究候选。每项只检查独立手写的有限匿名材料，无身份、世界、模型、训练、动作执行或恢复。没有从一个检查取结果给另一个。研究假设和预期如下。

| 问题 | 对照和失败判据 | 代价 |
| --- | --- | --- |
| 两段经历怎样联系起来 | 给同一个当前视野，交换旧记录里人物与地形的配对。若仍只看频率、把跨日联系记成同日、把消息当亲见、补出不可读的原件或丢掉相反材料，退修 | 一份小型个人历史的倒排表和两组日期，不枚举所有日期配对 |
| 来源能否跟着每句话 | 交换两句的来源，或让三次转述共有一条依据。若汇总不变便放过错配，或把不可访问等同未发生，退修 | 两句的来源分配和三份转述的分组 |
| 没发令的人能知道什么 | 相同所见换隐藏原因，再换实际代价。漏人、泄露、改写或全部遮空均失败 | 三张独立题卡、两人，逐人比较 |
| 停止能否赶上 | 只换撤回生效相对结算的位置。若一律抹掉已生效动作或一律承认旧许可，退修 | 五个事件的有限排序 |
| 谁能看到哪封信 | 逻辑时点不变，交换宿主完工顺序，另去掉交接前的材料或封口证据。偷看未来、丢掉顺序、缺件仍推进均失败 | 固定小表上穷举排列 |

[联想查询](recall.py)只读手填的 Frame 02 数据类型。输入来源见[测试](test_recall.py)，没有调用 `sense`、`remember` 或 `forecast`。另四份是独立的纸面检验，不导入项目部件。只按文件逐项运行，不从根目录批跑。

在仓库根目录用 CPython 3.12 标准库，每行单独启动一个进程。

```text
python -ISB -X utf8 -m unittest discover -s experiments/associations -p test_recall.py
python -ISB -X utf8 -m unittest discover -s experiments/associations -p test_sources.py
python -ISB -X utf8 -m unittest discover -s experiments/associations -p test_visibility.py
python -ISB -X utf8 -m unittest discover -s experiments/associations -p test_stopping.py
python -ISB -X utf8 -m unittest discover -s experiments/associations -p test_timing.py
```

[来源](test_sources.py)、[可见差别](test_visibility.py)、[撤回](test_stopping.py)、[到达次序](test_timing.py)均只检验各自题面中的推论。没有接入共享接口、实际投递、推理或调度。即使所有例子成立，也不能作为认知能力或连续性验收。
