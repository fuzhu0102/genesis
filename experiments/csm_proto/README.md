# CSM Prototype · 能力隔离的认知微内核与可辨识不确定性预测器

独立研究旁证 · [研究分析与理论依据](../../research/credal_microkernel.md) · 关联 [#38](https://github.com/fuzhu0102/genesis/issues/38)

本目录为完全隔离、可随时撤回的离线原型与反例复现包，不修改 `experiments/frame02/`、`experiments/frame01/`、`docs/progress/` 或 `site/`。不导入任何 Frame 01 退役控制器，不包含闭环运行入口，不把一个部件的输出喂给下一个部件，无活动个体、无模型训练或远端调用。

## 本包检验什么

### 1. 复现 Frame 02 `forecast.py` 的四类反例（只读调用现状主线）

- **盲视反增确定性与可查证线索抹除**：历史中 100% 区分成败的远格线索在夜间落出视距后被整体跳过，导致盲视时的 `unresolved` 反而低于白昼看见空地，且输出与“纯随机不可约噪声”完全相同，使下游无法分辨可查证的隐藏线索。
- **原子 `Change` 碎片化与单例划分过拟合**：正常连续拍上的被动饥渴自增或旁听消息把 4/4 全成功的 `pick` 裂解为 4 个不同类别；无复杂度惩罚的平坦划分先验使单调计数特征（`tired=0,1,2,3`）的单例划分击败未划分模型。
- **双线索组合先验爆炸与无关新值稀释**：0/1/2 线索划分共享平坦先验 1，在二维视野中把真实预测线索与无关变化量配对后，身体读数正常递增即可大幅稀释预测并推高 `unresolved`。
- **可交换计数对格局变化的迟钝**：伙伴前 12 次交付、近 4 次连续拒绝时，纯可交换计数仍长期停留在旧格局。

### 2. 独立检验两项候选机制（纯标准库 + 精确有理数）

- [credal_forecast.py](credal_forecast.py)：引入分层维度多重性先验（Scott & Berger 2010）、Krichevsky-Trofimov 边际似然加划分复杂度惩罚 $K^{-(G-1)}$、Walley 不精确狄利克雷模型（IDM）上下概率界 $[\underline{P}, \overline{P}]$、缺失线索保留与隐藏线索认知跨度（`unobserved_cues`）、可选的动作耦合后果投影，以及精确有理数单变点混合（Adams & MacKay 2007）。不排序、不删选项、不发令。
- [sovereignty_kernel.py](sovereignty_kernel.py)：实现能力隔离的单次决策令牌（`DecisionCap`）、未裁剪备选集封装（`OptionEnvelope`）、`Decision` 与 `SystemFault` 类型分离（故障即一致边界停步，禁止伪装为 `wait`），以及**非规范性账本校验**（`KernelLedger.verify_frame`）。只核对物理守恒、信息流非干扰、能力谱系、备选集未被上游截断、双边同拍许可与全员覆盖，绝不复算“本人应该选什么”。

## 失败与撤回判据

- 任一项针对 `frame02/forecast.py` 的反例不能在当前主线上复现，撤回对应批评。
- `credal_forecast.py` 若破坏 Frame 02 已验证的配对反转、姓名与占格拆分、新参数类比、XOR 双线索交互或选项次序不变性，撤回预测器候选。
- `sovereignty_kernel.py` 若在相同前提下拒绝 `adopt / defer / refuse / abstain` 任一合法立场，或允许上游删掉拒绝选项、允许预测器伪造许可、允许 `SystemFault` 落盘为 `wait`，撤回内核候选。
- 若静态检查发现存在闭环执行器、跨部件串联或导入 Frame 01 退役控制链，整包退回。

## 代价与独立运行命令

代价：仅使用 Python 3.12+ 标准库与内存精确有理数运算；全套离线测试耗时低于 1 秒。在仓库根目录分进程运行：

```text
python -ISB -X utf8 -m unittest discover -s experiments/csm_proto -p test_counterexamples.py -v
python -ISB -X utf8 -m unittest discover -s experiments/csm_proto -p test_credal_forecast.py -v
python -ISB -X utf8 -m unittest discover -s experiments/csm_proto -p test_sovereignty_kernel.py -v
```

所有测试仅使用各自独立手写的匿名合成数据，不证明主体主观同一性、不构成连续生活证据，亦不授权解锁闭环试跑。
