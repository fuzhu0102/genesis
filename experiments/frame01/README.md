# Frame 01 · 无人来访的一天

[项目首页](../../README.md) · [研究对照：一颗果子能否交两次？](../../research/frame01.md) · [七系统进度](../../docs/progress/frame.json)

第二次试验研究一个人如何边想边行动，又能推翻自己的旧决定。[认知协同与验收](../../docs/cognition.md) · [实测检索和研究依据](../../research/cognition.md)。`choose`、`revise` 只保留为旧接口的测试替身，不在当前接线中。

读图和身体见 [frame.py](frame.py)，共同裁定见 [effects.py](effects.py)。[经验与直觉](experience.py)提议，[联想](association.py)提供线索，[思考](planning.py)检查路线和反例，[本人仲裁](control.py)决定是否交给[运动](motor.py)。[整帧检查](continuity.py)核对每个人的前后记录。入口锁止，只能分别核对各部件或读源码。

假设：同样看见河边的果子，有人想吃，有人想歇着，也有人只想去看看。相邻的人能改变共同环境，但不能直接写对方的决定。即使没人看着，远处也占用同一个世界时钟。

对照与撤回条件：给选择部件手写相同视野，只改疲劳、个人否决或对地点的印象；给结算部件手写互斥动作和交换次序的输入；给存储部件手写过期基线。如果所有人都只能采果、表态直接转移物品、同一格被取两次、旧历史可以覆盖新历史，退回对应部件，禁止联试。

另一个对照：[身体没有执行进食](test_agenda.py)。保持身体、眼前提议和拦截原因相同，只换个人的旧经历。检查[本人重新考虑什么](agenda.py)，不要求它一定能脱困。注意转到别处时，原来没想完的事按问题分别保存。过程和结论见[纸面推演](../../research/cognition.md)。

同样没有动，可能在等、明确拒绝了交付，或身体做不到。[个人归纳](test_agenda.py)只换尝试时的读数，检查解释能否改变或撤回；[规划](test_planning.py)对照不同交付对象；[仲裁](test_control.py)对照沉默和反对。若把某人拒绝的交付从另一条路径重新发出去，退修。[观察](test_thread.py)只取手写 JSON，不能从记录启动个体。

## 如何复核

在仓库根目录使用 CPython 标准库。Windows x64、CPython 3.12 和 3.14 下分别检查部件和语法树。默认跳过需驻留服务的固定词表测量。

```sh
python -ISB -X utf8 -m unittest discover -s experiments/frame01 -v
python -B -X utf8 -m unittest discover -s site
node --check site/page.js
```

[调度与存储](boundary.py)只用临时目录中的手写记录检查。[静态接线检查](test_boundary.py)解析 [wiring.py](wiring.py) 的语法树，不导入、不调用入口。数据库只用来验证一次独立写入和拒绝矛盾记录，不恢复个体。[系统分工、假设、里程碑与撤回条件](../../docs/frame01.md)。

成本：小网格，Python 标准库，有限匿名输入。每个部件独立取材，禁止把输出喂给其他环节。网站只画静态示意。闭环未运行，不开展 B02 同一性实验。
