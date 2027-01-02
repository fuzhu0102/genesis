# Forecast v2 · 结构化、关系化、非平稳条件后果估计对照

[原基线 Frame 02](../frame02/README.md) · [数学推导与研究依据](../../research/structured_forecast.md) · [架构讨论 #46](https://github.com/fuzhu0102/genesis/issues/46)

本目录不修改已合并的 `experiments/frame02/`，不导入任何 Frame 01 控制器，不运行世界，不传递部件输出。只用 CPython 3.12 标准库与精确有理数 `Fraction`，通过两组独立匿名合成对照分别完成：

1. **原版审计（[test_audit.py](test_audit.py)）**：直接在未修改的 `experiments/frame02/forecast.py` 上复现四类结构性失效（高熵小样本单点过拟合 `1/81 > 1/90`、自然时钟/旁人发言导致的原子 `Change` 碎裂、目标相对关系失明、以及可交换模型对环境突变滞后）。
2. **结构化对照实现（[estimator.py](estimator.py) + [test_structured.py](test_structured.py)）**：验证在线开放词表前序似然、自动因子耦合发现、层级 Pitman-Yor 未分配份额、目标/对象局部关系绑定及精确 BOCPD 变点混合，在不违反 D12 的前提下同时通过原版 13 项性质与全部 6 项对抗反例。

## 假设、对照与失败判据

- **假设 1（防碎裂且保联合）**：同一行动触发的真实耦合后果（如 `(outcome, d_health, stock)`）与外生背景变化（如 Frame 01 的周期饥渴增量 `d_hunger`/`d_thirst` 或旁人随机发言 `heard`）可在不硬编码字段分类的前提下，用统一的前序贝叶斯因子自动拆分或合并。
  - **对照**：固定 8 拍确定性配对 `X → (picked, fruit+1, health -1)`、`'' → (blocked, (), health 0)`，叠加自然时钟与 8 条互异旁人发言；另设旁人发言真正伴随受伤（`'warn'` ↔ `d_health = -1`）的反对照，以及边际频率相同但「摘果与受伤同发 vs 互斥」的联合对照。
  - **失败判据**：背景发言拆散 `(outcome, d_health, stock)`、耦合发言未能合入联合因子，或边际相同却丢失同发/互斥差异，退修。
- **假设 2（消除单点过拟合）**：在零前瞻（no look-ahead）在线开放词表前序似然 + 分组复杂度先验 `2^(-(G-1))`（且各线索阶数总先验质量上界封顶于 `1`）下，每拍递增的纯噪声特征（如 `tired = 0,1,2,3`）不能击败无分组基线或真实因果线索。
  - **失败判据**：纯单点噪声分得高于无分组基线或真实线索的权重，或真实 2 线索 XOR 交互无法胜出，退修。
- **假设 3（目标相对关系泛化）**：仅从本人局部 `View.cells` 提取动作目标格特征（`target:tile`、`target:contact`、`target:occupied`）与视野内已认出对象特征（`peer:*`），不读视野外格子、不预设任何地形语义，即可将东/北两向的阻挡规律迁移到从未试过的南向。
  - **失败判据**：视野外变化影响输出，或东/北均学过 `# → blocked` / `. → moved` 后，南向撞墙仍预测更可能移动，退修。
- **假设 4（非平稳适应）**：对各线索分组内部的时序使用精确有理数 BOCPD 变点混合（默认 `hazard = 1/16`），可在 15 次成功后连续 5 次落空时翻转预期，同时在 20 次平稳成功下保持高置信。
  - **失败判据**：平稳历史被过度遗忘，或突变后仍停留在旧预期，退修。
- **假设 5（夜间失见线索保留，回应 #46 / #48 的 C1a/C1b 复核）**：`_alternatives` 遍历全部历史观测键而非仅 `rows[-1]`，使夜间落出视距的历史线索不被静默丢弃；并输出纯事实字段 `FactorForecast.unobserved`（`UnobservedCue(cues, share, swing)`），不排序也不发令。
  - **失败判据**：夜间盲视与白昼看见 `'X'` 同等确定（C1a），或夜间 `unresolved` 低于白昼见空地/陌生人，或无法用 `swing` 与 `share` 区分「被遮蔽的历史区分线索」与「不可约纯噪声」（C1b），退修。

## 代价与当前局限

- **计算代价**：精确 `Fraction` 下每因子、每分区做 `O(N^2)` 变点递推；在 `N ≤ 60` 的离线小样本上为毫秒级，长时运行（`N ≫ 200`）时须截断或剪枝低权重 run-length，并改用对数域或有界定点精度。
- **仍未解决的表征限制**：`personal.Change.shift` 记录的是世界绝对坐标差 `(dx, dy)` 而非相对目标的位移，因此新方向移动可泛化 `outcome = 'moved'`，但历史词表中尚无新方向的位移向量。
- **纯粹认识论边界（D12）**：本模块仍只估计「会发生什么」，**不排序备选、不删除选项、不评估好坏、不发令**，也不能证明主观注意、偏好形成或主体连续性。

## 如何复核

在仓库根目录用 CPython 3.12 标准库分进程运行（不启动世界）：

```sh
python -ISB -X utf8 -m unittest discover -s experiments/forecast_v2 -p test_audit.py -v
python -ISB -X utf8 -m unittest discover -s experiments/forecast_v2 -p test_structured.py -v
```
