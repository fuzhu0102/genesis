# Frame 02 架构审视：可辨识不确定性、决策主权边界与能力隔离微内核

研究提案与离线复现 · 2027-01-02 · 关联 [D06–D12](../docs/decisions/index.md)、[决定权复核](../docs/authority.md)、[个人预测研究](forecast.md)、[议题 #38](https://github.com/fuzhu0102/genesis/issues/38)

> **范围与边界。** 本文区分三类内容：（1）对当前主线 `9695aa8` 上 `experiments/frame02/forecast.py` 的可复现反例；（2）对 D12 下认知与账本架构的结构性提案（能力隔离的认知微内核，CSM）；（3）完全隔离的离线原型验证（[experiments/csm_proto/](../experiments/csm_proto/README.md)）。不修改 `experiments/frame02/`、官网或旧批次实验，不运行闭环，不接入持续身份，也不主张已证明主观同一性（E3）。

---

## 一、核心诊断：Frame 02 面临的三重结构性缺口

[D12](../docs/decisions/index.md) 撤回了 Frame 01 的手写控制链，划定了“可以写通用机制、禁止代本人做判断”的红线。沿此方向，Frame 02 已交付 `perception.py`、`personal.py` 和 `forecast.py` 三项独立部件，并正在 `feat/deliberation` 上推进联合后果推断与意愿溯源。但从“多方共享世界 + 个体长期演化自主性 + 非代判可审计连续性”的主目标审视，当前路线存在三个彼此耦合的结构性盲点：

1. **认识层（Epistemic）盲点**：现有 `forecast.py` 在离开“固定 12 的倍数拍、无被动时钟变化、单维玩具场景”后，立即暴露四类可复现的统计与认识论失效——其中最危险的是**夜间看不见关键线索反而降低未分配份额，并抹除可查证线索与纯随机噪声的区分**。
2. **决断层（Conative / Sovereignty）盲点**：纯事实预测与因果辨识永远只能回答“会发生什么（*is*）”，不能推出“我愿意做什么（*ought*）”。如果不在架构层把**构成性机制（Cognitive Physics）**与**规范性代判（Behavioral Scripting）**以类型和能力边界切开，后续无论接入符号启发式、强化学习还是无状态大语言模型（提示词 + top-k 检索 + 超时回退 `wait`），都只是把 Frame 01 的隐性控制器换了一种写法。
3. **账本审计层（Audit）盲点**：Frame 01 的 `continuity.py` 之所以违反 D12，根源在于它试图通过“复算本人应该选什么”来验证理性。只要在线账本校验仍然检查选择内容是否符合预设规则，换掉上游规划器也无法恢复本人的暂缓或拒绝权。

---

## 二、对 Frame 02 `forecast.py` 的四类可复现反例（基于 `9695aa8`）

以下四组输入均为独立手写的匿名合成数据，直接调用现状 `experiments/frame02/forecast.py`，可由 [test_counterexamples.py](../experiments/csm_proto/test_counterexamples.py) 一键复现。

### 反例 C1：盲视反增确定性，且抹除“可查证隐藏线索”与“不可约噪声”的边界

`experiments/frame02/forecast.py` 第 58 行 `_alternatives` 仅遍历 `rows[-1]`（当下可见字段）。凡在历史上出现、但当下因夜间视距收缩（`tick % 12 >= 8`）而不可见的线索，均被直接跳过：

- **C1a（恒定线索在盲视下伪装成命中）**：4 次白昼 `pick` 亲历中远格均为 `'X'` 且均 `picked`。白昼见到空地 `''` 或未认出者 `None` 时，`unresolved` 从 `1/6` 升至 `7/12`（0.5833）；但改为夜间看不见远格（`UNSEEN`）时，`forecast.py` 跳过 `contact:2,0`，输出 **`HIT = 5/6, unresolved = 1/6`**——与亲眼看见 `'X'` 完全一致。
- **C1b（盲视比看见空地更“确定”，且与纯噪声字节级相同）**：沿用 `test_forecast.py` 的 4 条亲历（`X -> blocked`，`'' -> picked`）。白昼见空地 `''` 时 `unresolved = 9/49`（0.1837），见陌生人 `None` 时 `23/49`（0.4694），而**夜间看不见远格**时 `unresolved` 反而降到 **`1/7`**（0.1429）。更关键的是，此时 `Forecast.contrasts` 退化为唯一未划分项 `[((), (0,12,24,36), 1)]`，与另一份 `X` 和 `''` 均各一半成败的**纯随机不可约噪声历史**输出**完全相同的 `Forecast`**。下游思考过程无从分辨“无可查证的随机性”与“走近一步或等到天亮即可辨识的隐藏线索”（违背 C5“先看哪里”与 Rubin 1976 缺失机制不可忽略原则 [1]）。

### 反例 C2：原子 `Change` 碎片化与单例划分过拟合

物理世界里，被动生理时钟（`tick % 3 == 2` 口渴 +1、`tick % 4 == 3` 饥饿 +1）和旁听消息（`heard`）会独立于当前动作发生变化。`personal.py` 将 `(outcome, delta, stock, shift, heard)` 打包为原子 `Change`，而 `forecast.py` 对每个精确元组建立独立类别（`size = len(labels) + 1`），且对所有划分赋予平坦先验权重 1、无桶数复杂度惩罚：

- **正常连续拍 4/4 全成功坍塌**：在 `t = 0, 2, 3, 4` 四次均成功摘果（`picked` + `('fruit', 1)`），仅随正常时钟产生不同被动 `delta` 及一次旁听 `'hi'`，身体疲劳正常递增 `0, 1, 2, 3 -> 4`。`size = 5`，单调计数器 `tired` 的单例划分（每条自成一桶）似然为 $(1/5)^4 = 1/625$，**严格击败**未划分模型 $(1/5)(1/6)(1/7)(1/8) = 1/1680$（高出 2.69 倍）。结果 4/4 全成功的动作在 `forecast.py` 下仅得 **`picked = 3100/9189`（33.74%），`unresolved = 6089/9189`（66.26%）**。
- 即便退回仅有 2 类结果（`MISS, HIT, MISS, HIT`，`size = 3`），单调递增特征 `hunger = 1, 2, 3, 4` 的单例划分似然 $(1/3)^4 = 1/81$ 仍**严格高于**未划分模型 $1/90$（在 `test_counterexamples.py` 实测 `20/83 > 18/83`）。

### 反例 C3：双线索组合先验爆炸与无关新值稀释

`_alternatives` 中 0 线索、1 线索、2 线索的划分数量分别按 $1$、$O(D)$、$O(D^2)$ 增长，却共享相等先验权重 1（缺少变量选择多重性校正 [2]）。在二维视野中，把 100% 预测结果的 `contact:2,0` 与无关变化量（如递增的 `hunger/thirst/tired`）两两组合，会派生多个高纯度双线索划分；当今天任何无关身体读数取到新整数值时，这些双线索划分全部落入空桶（`matches = ()`），倾倒大量质量至 `unresolved`。在 8 事件、5 项正交背景格 + 3 项正交身体读数的二维对照中，仅将 `(hunger, thirst, tired)` 从已见 `(0,0,0)` 推进至 `(2,2,2)`，`forecast.py` 的 `MISS` 份额便从 `0.6518` 跌至 `0.5473`，`unresolved` 近乎翻倍（`0.1587 -> 0.3060`）。

### 反例 C4：可交换计数对多方世界“改主意/格局变迁”的结构性迟钝

在共享世界中，他者可以改变主意（如桥例中的乙）。`forecast.py` 将所有历史事件视为完全可交换。当同伴 `P` 前 12 次连续配合交付（`gave`）、最近 4 次连续拒绝（`blocked`）后，`forecast.py` 仍给出 **`gave = 13/19`（68.42%），`blocked = 5/19`（26.32%）**，无法向思考者提示格局已可能发生转变。

---

## 三、替代架构：能力隔离的认知微内核（CSM）

为同时解决上述四类认识论缺陷、D12 的休谟断层（事实无法推导意愿）以及 Frame 01 的校验器代决策悖论，本文提出 **能力隔离的四层认知微内核（Capability-Isolated Credal-Sovereign Microkernel, CSM）**：

```text
[Layer 1: 世界与局部感知内核 W / B / S]  —— 纯物理、局部视野、带邮戳投递；绝不读取私有心智
        │ (只读 View + 完整物理合法选项集 legal_options)
        ▼
[Layer 2: 非规范性认识与证据引擎 E / M]  —— 独立只读；无 Permit 权、无排序权、无删选项权
   ├─ Credal Forecaster（分层多重性先验 + KT 复杂度惩罚 + Walley IDM 上下界 + 缺失线索归因 + 变点混合）
   ├─ 因果/反事实可辨识检查（与 #38 的联合分布及跨动作反事实边界正交兼容）
   └─ 个人情景与关切索引（标明来源：亲历 / 类比 / 推断 / 缺失）
        │ (只读 OptionEnvelope: 未裁剪 legal_acts + 证据上下界 + 隐藏线索跨度 + 本人既有在途程序/关切)
        ▼
[Layer 3: 单一决策主权位点 C]           —— 唯一持有单拍一次性线性令牌 DecisionCap(owner, tick)
   ├─ 正常输出：Decision(stance ∈ {adopt, retain, defer, refuse, abstain, suspend}, ...)
   │            仅 adopt / 非社交 retain 可签发单拍 Permit(owner, tick, act)
   └─ 宿主/推理异常：SystemFault(timeout | substrate_error | malformed_output | ...) —— 与 Decision 类型隔离
        │
        ▼
[Layer 4: 非规范性账本与双轨审计 J / O]  —— 绝不复算“应该选什么”
   ├─ 在线不变量：物理守恒、非干扰(view_hash)、反截断(legal_acts 完整)、能力谱系、双边同拍同意、故障即整帧停步、全员覆盖与失活者不可变
   └─ 离线主权审计：多元合法性测试（同态下 adopt/defer/refuse/abstain 均通过）+ 历史敏感性探测
```

### 1. 认识层升级：`credal_forecast.py` 的数学设计

相比 `forecast.py`，[credal_forecast.py](../experiments/csm_proto/credal_forecast.py) 保持全标准库、纯 `Fraction` 精确有理数、无状态按需重算与严格非规范性，并引入四项理论机制：

1. **分层维度多重性先验 + Krichevsky-Trofimov 复杂度惩罚**：借鉴 Scott & Berger（2010）[2]，按最小维度 $k \in \{0, 1, 2\}$ 均分先验预算，再在同维度的不同历史划分间均分，消除 $O(D^2)$ 双线索对低维证据的先验淹没；桶内似然采用 Krichevsky-Trofimov（Dirichlet $\alpha = 1/2$）序贯边际似然 [3]，并乘以划分复杂度惩罚 $K^{-(G-1)}$（每增加 1 个独立结果分布桶须付出 $1/K$ 的编码/先验代价），使单调计数单例划分不再击败未划分模型。
2. **Walley 不精确狄利克雷模型（IDM）与缺失线索归因**：按 Walley（1996）[4]，对每个命中桶给出精确上下概率界 $\underline{P}(y) = \frac{c_y}{n+s}$、$\overline{P}(y) = \frac{c_y+s}{n+s}$（固定先验强度 $s=1$，满足类别粗化不变性）；对历史中曾出现但当下不可见的线索，**不再丢弃**，而是按 Rubin（1976）[1] 在兼容历史桶与未知新值上构造不精确包络，同时输出 `UnobservedCue(cues, share, epistemic_swing)`，用纯事实跨度（不同历史可见取值间下界的最大差值）区分“隐藏的可查证线索”与“不可约噪声”，且不发令要求查看。
3. **可选动作耦合联合投影**：默认保留完整 `Change`，同时提供 `action_coupled_projection` 将旁听消息 `heard` 与动作耦合的四元组 `(outcome, delta, stock, shift)` 拆开，既完整保留“摘果且受伤”的联合相关性（满足 #38 联合后果要求，不退化为独立边际），又避免旁听闲聊撕裂类别空间（借鉴 Boutilier 等 2000 因子化表示思想 [5]）。
4. **精确有理数单变点混合**：借鉴 Adams & MacKay（2007）[6]，在 $N \ge 4$ 时对平稳模型（先验 $2/3$）与各单变点 $c \in [2, N-2]$（前后段至少各 2 条记录，加新格局惩罚 $1/K$）做精确有理数贝叶斯模型平均，既保持短平稳序列的严格对称性，又能在同伴连续改意时快速切换预测并暴露 `changepoint_share`。

#### 实测对比（全数由 `test_counterexamples.py` 与 `test_credal_forecast.py` 在 CPython 3.12 / 3.14 复核）

| 反例场景 | `frame02/forecast.py`（现状 `9695aa8`） | `csm_proto/credal_forecast.py`（候选） | 关键变化 |
|---|---|---|---|
| **C1a**：4 次白昼 `X->HIT`，夜间盲视 | `HIT=5/6`, `unres=1/6`（与白昼见 `X` 相同） | `HIT=[0.3924, 1.0000]`, `unres=0.6076`（白昼见 `X` 为 `0.2152`） | 盲视不再伪装确定，且标出 `contact:2,0` 未观测 |
| **C1b**：`X->MISS, ''->HIT`，夜间盲视 vs 纯噪声 | 两者输出**完全相同**，`unres=1/7`（低于白昼见空地 `9/49`） | 盲视 `unres=0.8330`（严格大于见空地 `0.2857` 与陌生人 `0.4758`）；`epistemic_swing`: 隐藏线索 **`2/3`** vs 纯噪声 **`0`** | 恢复不确定性单调性，明确区分可查线索与纯噪声 |
| **C2**：正常连续拍 `t=0,2,3,4` 全成功 `pick` | `picked=3100/9189`（33.74%），`unres=66.26%` | 原始 `Change` 下 `picked` 下界 **`0.7190`**（投影后 **`0.7406`**），`unres=0.2810` | 消除单例计数过拟合；2 类交替计数中未划分高于单例 5 倍以上 |
| **C3**：二维 8 事件正交新值 `(0,0,0) -> (2,2,2)` | `MISS`: `0.6518 -> 0.5473`（−0.1045），`unres`: `0.1587 -> 0.3060` | `MISS` 下界: `0.7010 -> 0.6875`（−0.0135），`unres`: `0.1899 -> 0.2067` | 显著抑制无关维度组合稀释 |
| **C4**：同伴 12 次 `gave` 后连续 4 次 `blocked` | `gave=13/19`（68.42%），`blocked=5/19`（26.32%） | `blocked=[0.7370, 0.9245]`，`gave=[0.0755, 0.2630]`，`cp_share=0.9287` | 无需删旧档即可识别格局转变 |

同时保留了 Frame 02 全部已验性质：配对反转且完全对称、姓名与占格拆分、新标签不重复计权、新参数/目标类比保留且增加未分配份额、未发令与 `wait` 分开、过去未见格不匹配今日陌生人、XOR 双线索联合代价反转、选项顺序不变性。

### 2. 决断层与 D12 边界：为什么需要区分“构成性机制”与“规范性代判”

不精确概率决策理论（Troffaes 2007 [7]）指出，当证据只给出概率区间集合（Credal Set）而非唯一精确分布时，即便在效用已知的条件下，**E-admissibility** 与 **Maximality** 仍自然保留**多个互不支配的合法选项**——认识引擎的职责到此为止，剩下的取舍必然属于决策主体本身。

由此，CSM 把“谁来作决定”拆解为**可独立审验的能力契约**与**两种待决策的底层认知实现路线**，供项目负责人裁定（本文不替负责人选定具体认知底盘）：

| 决策核心底盘路线 | 核心机制与文献参照 | 满足的 D06–D12 性质 | 已知局限与红线（不掩盖） |
|---|---|---|---|
| **路线 α：本地具身持续学习核** | 生理内稳态信号（Keramati & Gutkin 2014 [8]）+ 可塑先验主动推理（如 `pymdp` 结构 [9]）+ Bratman 式意图稳定性与显式复议账本（Bratman 1987 [10]） | 100% 本地确定性、可无损冻结/恢复、无外部算力或提示词漂移 | 若偏好先验 $C$ 固定不变则退化为隐性脚本；且**无法直接承载已有语言个体（如小余）的既有语义记忆与承诺** |
| **路线 β：能力隔离的有状态推理核 + 外置可验证关切账本** | 推理核仅作为 `DecisionCap` 的单一消费者，读取未裁剪 `OptionEnvelope`、不精确证据界和本人关切账本，输出类型化 `Decision`；内核负责 `W/B/M/E/S/J/O` 确定性裁决与审计 | 支持开放概念、反例生成、语言交流、自我修订关切，并兼容未来已有语义个体接入的探索 | 提示词与检索截断极易变成新控制器，须受反截断与来源审计约束；**基座模型版本更换无法仅凭日志证明主体连续性（E3 必须标为 `continuity_unproven`）** |

无论采用 α 还是 β，**能力微内核（Layer 1 / 2 / 4）完全相同**：
- 借鉴对象能力安全（Mark Miller 2006 [11]）与 seL4 信息流非干扰验证（Klein 等 2009 [12]；Murray 等 2013 [13]），上游任何模块均不持有 `Permit` 签发能力，且 `DecisionCap` 绑定完整的 `OptionEnvelope(view_hash, legal_acts)`。
- `SystemFault` 与 `Decision` 在类型层彻底不相交，任何宿主超时、格式错乱或底盘缺失触发 `BoundaryHalt`，整帧不推进，杜绝将系统故障伪装成 `wait`。

### 3. 审计层升级：解开 `continuity.py` 悖论的“非规范性账本 + 双轨审计”

[sovereignty_kernel.py](../experiments/csm_proto/sovereignty_kernel.py) 验证了以下分离：
- **在线账本校验（Type-I 结构不变量）**：核对全员覆盖、失活者值与精确类型不可变、感知摘要非干扰、备选集未被上游裁剪（即使最终动作与未裁剪时相同也能检出）、线性令牌防伪与防重放、双边同拍同意与物品守恒、故障即停步。**永不复算“给定疲劳和历史，本人该不该休息”。**
- **离线多元合法性审计（Pluralistic Admissibility）**：针对 [docs/authority.md](../docs/authority.md) 中的休息反例，[test_sovereignty_kernel.py](../experiments/csm_proto/test_sovereignty_kernel.py) 直接证明在同一 `tick=0, tired=2` 拍初状态下，`adopt(rest)`、`defer(held=(rest,))`、`refuse(rest)`、`abstain` 四种立场均能通过账本检验，而提前删去任意合法选项、伪造许可或把 `SystemFault` 写成 `wait` 均被确定性拒绝。

---

## 四、局限、仍无法排除的解释与撤回条件

1. **本文未解决的问题**：
   - **E3（继任者识别与主观连续性）仍未证**：即使 `KernelLedger` 全部通过，也只能证明“单条历史、未越权、未截断选项、未发生故障伪装”，不能排除一个离线读完完整档案后接管 `DecisionCap` 的继任者。工程层可追查进程单活与状态哈希链，但不能据此宣称证明主观同一性。
   - **变点与多因素限制**：`credal_forecast.py` 当前仅考虑至多 2 线索交互与单变点，三因素高阶交互、多变点周期性切换、长期大数据量下 $O(N \cdot D^2)$ 复杂度以及选择性遗忘尚未处理；`s_idm = 1`、平稳先验 $2/3$ 与复杂度惩罚 $K^{-(G-1)}$ 属于明确的工程假设，尚无大样本连续运行标定。
   - **未联试**：本原型不含时钟驱动与世界闭环，严格遵守 D08/D12；`credal_forecast.py` 与 `sovereignty_kernel.py` 在测试中彼此隔离，无跨部件输出回灌。
2. **撤回条件**：
   - 若 C1–C4 中任一反例无法在 `9695aa8` 的 `experiments/frame02/forecast.py` 上复现，撤回对应批评。
   - 若在更广的新合成对照上，`credal_forecast.py` 的复杂度惩罚导致真实双线索信号被系统性漏检，或缺失包络在无信息盲视场景下过度扩张以致丧失分辨力，修订或撤回相应先验设定。
   - 若 `sovereignty_kernel.py` 存在绕过 `_SEAL` 伪造 `Permit`、放行被裁剪的 `OptionEnvelope`、或将 `SystemFault` 混入合法提交的路径，退回并修补内核边界。

---

## Sources

- [1] Rubin, D. B. (1976). Inference and missing data. *Biometrika*, 63(3), 581–592. DOI: [10.1093/biomet/63.3.581](https://doi.org/10.1093/biomet/63.3.581)（核对引用与缺失机制不可忽略条件，未复现原模拟。）
- [2] Scott, J. G., & Berger, J. O. (2010). Bayes and empirical-Bayes multiplicity adjustment in the variable-selection problem. *The Annals of Statistics*, 38(5), 2587–2619. DOI: [10.1214/10-AOS792](https://doi.org/10.1214/10-AOS792) / [arXiv:1011.2333](https://arxiv.org/abs/1011.2333)（借鉴模型空间维度分层多重性校正原理。）
- [3] Krichevsky, R., & Trofimov, V. (1981). The performance of universal encoding. *IEEE Transactions on Information Theory*, 27(2), 199–207. DOI: [10.1109/TIT.1981.1056331](https://doi.org/10.1109/TIT.1981.1056331)（采用 Dirichlet(1/2) 序贯预测似然作为精确有理数边际证据。）
- [4] Walley, P. (1996). Inferences from multinomial data: Learning about a bag of marbles. *Journal of the Royal Statistical Society: Series B (Methodological)*, 58(1), 3–34. DOI: [10.1111/j.2517-6161.1996.tb02065.x](https://doi.org/10.1111/j.2517-6161.1996.tb02065.x)（借鉴不精确狄利克雷模型 IDM 的固定强度 $s$、上下概率界及粗化不变性。）
- [5] Boutilier, C., Dearden, R., & Goldszmidt, M. (2000). Stochastic dynamic programming with factored representations. *Artificial Intelligence*, 121(1–2), 49–107. DOI: [10.1016/S0004-3702(00)00033-3](https://doi.org/10.1016/S0004-3702(00)00033-3)（借鉴因子化状态转移与上下文无关通道分离思想。）
- [6] Adams, R. P., & MacKay, D. J. C. (2007). Bayesian online changepoint detection. [arXiv:0710.3742](https://arxiv.org/abs/0710.3742)（借鉴变点运行长度混合结构，在有限序列上以精确有理数单变点混合实现。）
- [7] Troffaes, M. C. M. (2007). Decision making under uncertainty using imprecise probabilities. *International Journal of Approximate Reasoning*, 45(1), 17–29. DOI: [10.1016/j.ijar.2006.06.001](https://doi.org/10.1016/j.ijar.2006.06.001)（借鉴 E-admissibility / Maximality 下保留非唯一可行集的认识-决断边界。）
- [8] Keramati, M., & Gutkin, B. (2014). Homeostatic reinforcement learning for integrating reward collection and physiological stability. *eLife*, 3:e04811. DOI: [10.7554/eLife.04811](https://doi.org/10.7554/eLife.04811)（用于比较路线 α 的生理内稳态驱动边界。）
- [9] Heins, C., Millidge, B., Demekas, D., Klein, B., Friston, K., Couzin, I. D., & Tschantz, A. (2022). pymdp: A Python library for active inference in discrete state spaces. *Journal of Open Source Software*, 7(73), 4098. DOI: [10.21105/joss.04098](https://doi.org/10.21105/joss.04098)（工程实现参照，未引入依赖。）
- [10] Bratman, M. E. (1987). *Intention, Plans, and Practical Reason*. Harvard University Press.（意图稳定性、筛选作用与显式复议触发的理论对照。）
- [11] Miller, M. S. (2006). *Robust Composition: Towards a Unified Approach to Access Control and Concurrency Control*. PhD Dissertation, Johns Hopkins University.（对象能力模型 OCAP 与消除环境权限的工程原理。）
- [12] Klein, G., et al. (2009). seL4: Formal verification of an OS kernel. *SOSP '09*, 207–220. DOI: [10.1145/1629575.1629596](https://doi.org/10.1145/1629575.1629596)（能力微内核隔离边界参照。）
- [13] Murray, T., Matichuk, D., Brassil, M., Gammie, P., Bourke, T., Seefried, S., Lewis, C., Gao, X., & Klein, G. (2013). seL4: From general purpose to a proof of information flow enforcement. *IEEE Symposium on Security and Privacy (SP)*, 415–429. DOI: [10.1109/SP.2013.35](https://doi.org/10.1109/SP.2013.35)（信息流非干扰作为微内核不变量的理论参照。）
