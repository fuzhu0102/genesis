# 为什么联合后果预测在真实时序下会坍缩？Frame 02 预测器审计与结构化对照

本稿针对已合并的 [Frame 02 预测器](../experiments/frame02/forecast.py)（基线 `9695aa8`）开展数学与代码级反例审计，并给出可独立验证的对照实现 [forecast_v2](../experiments/forecast_v2/README.md)（架构上下文见 [议题 #46](https://github.com/fuzhu0102/genesis/issues/46)）。研究对象仍是纯粹的认识论问题——「给定本人亲历与局部所见，怎样估计联合后果而不替本人作决定（D12）」；不涉及偏好设定、行动排序或闭环运行。

## 一、在原版 `frame02/forecast.py` 上复现的四类结构性失效

`frame02/forecast.py` 通过对 0/1/2 条线索生成的历史分区做均匀先验的 Dirichlet-Multinomial（$\alpha = 1, K = |\mathcal{Y}| + 1$）边际似然加权平均来估计联合后果 `Change`。该设计在同步时钟（`t = 0, 12, 24, 36`）、冻结生理读数（`hunger=2, thirst=3, tired=1`）和静默旁观者条件下表现良好；但放回 Frame 01/02 的基本世界动力学时，暴露出四类可精确复现的失效（全部已在 [test_audit.py](../experiments/forecast_v2/test_audit.py) 中自动化复现）：

### 1. Dirichlet-Multinomial 高熵过拟合反常（$1/81 > 1/90$）

在对称 Dirichlet-Multinomial 中，总浓度 $A = K \cdot \alpha$（原版 $\alpha = 1, K = |\mathcal{Y}| + 1$）。对 $N = 4$ 条平衡序列 `[MISS, HIT, MISS, HIT]`（$K = 3$）：

- 无分组基线 `(0, 0, 0, 0)` 的边际似然为 $\frac{1}{3} \cdot \frac{1}{4} \cdot \frac{2}{5} \cdot \frac{2}{6} = \frac{1}{90}$；
- 将 4 条记录彻底打碎为 4 个单点组 `(0, 1, 2, 3)` 的边际似然为 $\left(\frac{1}{3}\right)^4 = \frac{1}{81} > \frac{1}{90}$（比值精确为 $10/9$）。

更严重地，当 $N$ 条后果互不相同时（$K = N + 1$），无分组基线为 $\prod_{j=0}^{N-1} \frac{1}{K+j}$，而 $N$ 个单点组为 $\frac{1}{K^N}$。$N = 4, K = 5$ 时单点碎裂（$1/625$）以 **$2.69\times$** 击败无分组基线（$1/1680$）。根因有二：
1. 原版在事件 0 即偷看了整段历史才出现的全部标签集 `labels`（look-ahead），使每个空组在面对全局新标签时都能获得比非空组更高的 $1/K$ 概率；
2. 原版对不同线索阶数 $|S| \in \{0, 1, 2\}$ 与不同历史分组数 $G$ 均赋平权先验，缺少结构复杂度惩罚（对照 Willems 等 1995 年 CTW 与 Chipman 等 1998 年 Bayesian CART 的树/分区结构先验 [1][2]）。

因此，只要身体疲劳 `tired` 按动作自然递增（`0, 1, 2, 3`），一个毫无预测价值且查询命中为空的噪声特征就能系统性击败无分组基线，并将大量权重导向 `unresolved`。

### 2. 原子 `Change` 碎裂（自然时钟与旁人发言淹没联合后果）

`personal.Change` 将 `(outcome, delta, stock, shift, heard)` 打包为单一不可分分类标签，而 `forecast.py` 直接以 `bucket[event.change]` 做精确相等计数。在 Frame 01 物理规则中，`hunger` 每 4 拍递增（`t % 4 == 3`），`thirst` 每 3 拍递增（`t % 3 == 2`），且多实体世界中旁人随时可能发出不同内容的消息进入 `Change.heard`。

- **4 拍时钟反例**：保持原版 `X → blocked`、`'' → picked` 的确定性配对，仅将拍号从 12 的倍数改为自然白天拍 `(1, 2, 3, 15)`，4 个 `Change` 全部互异。结果 100% 因果线索 `contact:2,0` 与 0 互信息噪声 `tile:-1,0` 精确打平（各占 `700/2783 ≈ 25.15%`），而过拟合的 4 单点组合 `(contact:2,0, tile:-1,0)` 反而以 `1008/2783 ≈ 36.22%` 居首。
- **8 拍联合后果反例（直接冲击 `feat/deliberation` 上游）**：8 拍中 `X` 严格伴随 `(picked, fruit+1, health -1)`、`''` 严格伴随 `(blocked, (), health 0)`，同时叠加自然时钟、`tired = 0..7` 与旁人 8 句不同发言。结果纯噪声 `tired` 以 **42.57%** 独占第一，真实线索 `X` 暴跌至 **12.98%** 并与 0 互信息噪声 `tile:-1,0` 精确打平，未分配份额膨胀至 **47.31%**。

### 3. 目标相对关系失明（无法跨方向泛化局部物理）

`_fields(v, act)` 仅按自我中心罗盘偏移（`tile:1,0` 等）索引格子，未绑定动作目标格（`target:tile`、`target:contact`、`target:occupied`）或视野内已认出对象（`peer:*`）。当个体在东、北两个方向共试过 8 次移动（撞 `#` 均 `blocked`，走 `.` 均 `moved`），再考虑向从未试过的南方移动时：
- 原版对「南向撞墙 `#`」给出 `moved`（26.7%）高于 `blocked`（8.2%），甚至比「南向走空地 `.`」的 `blocked`（9.6%）更低——原因是它把「东边是空地」误当成了「本次移动目标可达」。

### 4. 可交换假设导致非平稳环境严重滞后 & 常量突变不对称

- **非平稳滞后**：Dirichlet-Multinomial 对第 0 拍和第 200 拍等权对待。在相同处境下先成功 15 次、随后连续落空 5 次（环境规则或对手策略已变），原版仍给出 `HIT = 16/23 (69.6%)`、`MISS = 6/23 (26.1%)`。
- **常量突变不对称**：历史上恒定（`hunger = 2`）而在查询时变化（`hunger = 3`）的无关字段，因 `len(set(encoded[:-1])) == 1` 未进入二元组合，仅与无分组基线 `(0,0,0,0)` 共享历史分区，导致无分组基线权重减半（`2/7 → 1/7`）而 `contact:2,0` 保持 `5/7` 不变。

## 二、结构化对照方案（`experiments/forecast_v2/estimator.py`）与理论依据

对照方案仍只用 CPython 标准库与精确 `Fraction`，不引入任何领域规则、奖励函数或行动排序，由四项通用统计机制组成：

1. **零前瞻在线开放词表前序似然（Dawid 1984 [3]）+ 层级复杂度先验（Willems et al. 1995 [1]；Chipman et al. 1998 [2]）**：
   - 按亲历时间顺序推进；当某后果 $y_t$ 在全局尚未见过时，所有分区面对同一未知新类赋予相同新奇因子（在贝叶斯因子中严格消去），彻底消除偷看未来词表带来的单点碎裂优势；
   - 对每个历史分区 $h$ 施加两层结构先验：先按历史分组数 $G$ 乘以 $2^{-(G-1)}$ 惩罚无益分裂，再将每个最小线索阶数 $o \in \{0, 1, 2\}$ 的总先验质量上界封顶于 $1$（除以 $\max(1, \sum_{h': o(h')=o} 2^{-(G(h')-1)})$），既防止 $O(F^2)$ 无关二元组淹没真实单线索，又避免少量单点噪声拉低真实线索的先验。
2. **数据驱动的因子耦合发现（Boutilier, Dearden & Goldszmidt 2000 [4]）**：
   - 将 `Change` 拆为 8 个基础分量 `(outcome, d_hunger, d_thirst, d_tired, d_health, stock, shift, heard)`；剔除恒定分量后，用上述同一套带 $2^{-(G-1)}$ 惩罚的前序贝叶斯因子检验任意两变动分量是否存在统计耦合，并用并查集聚为耦合联合因子。
   - **不硬编码「哪些字段是外生噪声」**：当旁人发言随机变化时，自动留在独立因子 `('heard',)`，不污染 `('outcome', 'd_health', 'stock')`；当旁人发言确实伴随受伤（`'warn'` ↔ `d_health = -1`）时，自动合入同一联合因子；当「摘果与受伤同发 vs 互斥」具有相同边际频率时，联合分布被完整保留。
3. **层级 Pitman-Yor 未分配份额（Teh 2006 [5]）与精确 BOCPD 变点混合（Adams & MacKay 2007 [6]）**：
   - 每个线索分组内维护精确有理数 run-length 后验（默认 `hazard = 1/16`），变点分支直接计入 `unresolved`；
   - 预测端采用折扣 $d = 1/2$、浓度 $\theta = 1$ 的层级 Pitman-Yor 规则：若某因子（如 `heard`）历史 8 条全部互异，则未分配份额自动保持在 `> 50%`，不再错误塌缩到 `1/(N+1)`。
4. **纯局部关系特征绑定与夜间失见线索保留**：
   - 仅当 `act.target` 落在当前 `View.cells` 内时绑定 `target:tile`、`target:contact`、`target:occupied`；仅当 `act.peer` 在当前 `View.cells` 中被认出时绑定 `peer:tile`、`peer:offset`、`peer:distance`，并记录 `peer:identified`。视野外目标绝不补空；同拍 `before` 来讯排序后作多重集，消除容器顺序依赖。
   - 回应 [议题 #46 复核](https://github.com/fuzhu0102/genesis/issues/46#issuecomment-8307105659)（C1a/C1b）：`_alternatives` 遍历全部历史出现过的观测键（`rows[:-1]`），避免夜间落出视距的历史区分线索被静默抹除；并通过纯描述字段 `UnobservedCue(cues, share, swing)` 报告失见线索的后验份额及其历史各组间的最大预测跨度，使下游可区分「暂时看不见关键线索」与「不可约随机噪声」，而不替本人下令查看。

## 三、定量对照结果（全部来自独立离线运行）

| 对照场景 | `frame02/forecast.py`（基线 `9695aa8`） | `forecast_v2/estimator.py` |
|---|---|---|
| 4 拍 `tired=0..3` 单点噪声 vs 无分组 | `tired` 权重 = `10/9 ×` 无分组（过拟合击败基线） | 真实线索 `X`（56.0%）> 无分组（37.5%）> `tired`（6.5%） |
| 8 拍自然时钟 + `tired` + 8 句不同旁人发言（查询 `X`） | `tired` 42.6% 第一；`X` 与 0-MI 噪声打平（各 13.0%）；`unresolved` 47.3% | 自动拆出耦合因子 `('outcome','d_health','stock')`；`X` 占 **87.6%**，`P(picked & -1 \| X)` = **60.3%**（`blocked & 0` 21.0%）；`heard` 独立成因，无分组居首且未分配 **47.5%** |
| 旁人发言确实伴随受伤（`'warn'` ↔ `d_health=-1`） | 与其他字段打包，但仍受 `d_hunger`/`d_thirst` 碎裂 | 自动合入 `('outcome','d_health','stock','heard')`（无硬编码白名单） |
| 东/北两向学完 `#/.` 后首次南向撞 `#` vs 走 `.` | 撞 `#` 预测 `moved` 26.7% > `blocked` 8.2%（且低于走 `.` 的 9.6%） | 撞 `#` 预测 `blocked` 25.1% > `moved` 12.1%（未分配 62.8%）；走 `.` 预测 `moved` 26.3% > `blocked` 13.0%（未分配 60.8%）；夜间视野外目标不变 |
| 15 次 `HIT` 后连续 5 次 `MISS`（环境突变） | `HIT = 16/23 (69.6%)`，`MISS = 6/23 (26.1%)` | `MISS = 64.9%`，`HIT = 22.3%`（未分配 12.9%）；平稳 20 次 `HIT` 保持 `HIT = 74.7%` |
| 夜间失见历史线索（#46 / #48 C1a & C1b） | 跳过 `contact:2,0`：C1a 夜间盲视同见 `'X'`；C1b 夜间未分配 `14.3%` 低于白昼见空地 `18.4%`，且与纯噪声输出相同 | C1a 夜间未分配 `69.2% >` 白昼见 `'X'` `38.5%`；C1b 严格单调（白昼空地 `38.4% <` 陌生人 `58.3% <` 夜间盲视 `89.1%`），隐藏线索 `swing=25.4%, share=59.9%` vs 纯噪声 `swing=0, share=23.1%` |
| 原版 13 项性质（含 XOR `turn`、夜盲消差、新对象类比、新标签不倍增旧证据） | 13/13 通过 | 全部性质保持通过 |

## 四、适用边界、仍无法排除的解释与撤回条件

- **仍属相关而非因果**：即使自动分开了外生时钟与耦合后果，观测配对仍无法区分「X 导致落空」与「隐藏共同原因同时引发 X 出现与落空」。真正分离行动效应与背景演化，还需在后续接入被动基线 $P(\Delta \mid v, \varnothing)$ 对照与干预检验。
- **未解决的表征与算力边界**：`Change.shift` 使用绝对坐标差而非目标相对位移，新方向移动虽能正确预测 `outcome = 'moved'`，其历史位移标签仍只含旧方向向量；精确 `Fraction` BOCPD 随样本数 $N$ 呈 $O(N^2)$ 增长且分子分母位数扩张，长时运行须引入有界 run-length 剪枝或对数域近似。
- **工程假设声明**：`alpha = 1/2`、`discount = 1/2`、`theta = 1`、`hazard = 1/16`、分组复杂度衰减 `2^(-(G-1))` 与各阶总先验封顶 `1` 均为当前原型的工程参数，无心理学或生物学实证依据。
- **撤回条件**：若在更大样本或新场景下出现（1）真实低频耦合后果被错误拆成独立因子而丢失同发风险，（2）变点先验 `hazard` 在高噪声平稳环境中引发频繁误翻转，或（3）关系绑定泄露任何视野外信息，应撤回对应机制并保留反例。

## Sources

本文涉及的学术出处核对了官方摘要、书目信息及公开文献综述中的算法定义，未复现原论文实验，也未引入第三方代码库：

[1] Willems, F. M. J., Shtarkov, Y. M., & Tjalkens, T. J. (1995). *The Context-Tree Weighting Method: Basic Properties*. IEEE Transactions on Information Theory, 41(3), 653–664. https://doi.org/10.1109/18.382012
[2] Chipman, H. A., George, E. I., & McCulloch, R. E. (1998). *Bayesian CART Model Search*. Journal of the American Statistical Association, 93(443), 935–948. https://doi.org/10.1080/01621459.1998.10473750
[3] Dawid, A. P. (1984). *Present Position and Potential Developments: Some Personal Views: Statistical Theory: The Prequential Approach*. Journal of the Royal Statistical Society: Series A, 147(2), 278–292. https://doi.org/10.2307/2981683
[4] Boutilier, C., Dearden, R., & Goldszmidt, M. (2000). *Stochastic Dynamic Programming with Factored Representations*. Artificial Intelligence, 121(1–2), 49–107. https://doi.org/10.1016/S0004-3702(00)00033-3
[5] Teh, Y. W. (2006). *A Hierarchical Bayesian Language Model Based on Pitman-Yor Processes*. Proceedings of COLING-ACL 2006, 985–992. https://aclanthology.org/P06-1124/
[6] Adams, R. P., & MacKay, D. J. C. (2007). *Bayesian Online Changepoint Detection*. arXiv:0710.3742. https://arxiv.org/abs/0710.3742
