# 主线候选架构｜世界即操作系统，个体即有状态进程（World-as-OS）

设计提案 · 2027-01-02 · 对应议题 [#50](https://github.com/fuzhu0102/genesis/issues/50) · 关联 [D06–D12](decisions/index.md)、[决定权复核](authority.md)、[主体接续研究稿](continuity/subject.md)、[议题 #38](https://github.com/fuzhu0102/genesis/issues/38)

> **定位与边界。** 本文给出一个比 Frame 01 更薄、比持续堆砌纯统计公式更易于工程落地的主线候选架构，并附完全隔离的 Stage 1 内核实现与离线检查（[experiments/world_os/](../experiments/world_os/README.md)）。本方案为候选项，**不替代负责人决策，不修改已冻结的 B01/B02/Frame 01/Frame 02，不解禁闭环运行，不接入任何真实个体或模型**。

---

## 一、为什么要换架构：避免「规则代判」与「统计堆砌」两端卡死

- **Frame 01 的教训**：将感知、直觉、关切、规划、运动与校验全部写在同一套互相咬合的 Python 规则里，导致 865 行的 `continuity.py` 通过复算“本人应该选什么”来审核提交，直接违反 [D12](decisions/index.md) 并被隔离退役（[决定权复核](authority.md)）。
- **继续在内核里堆高阶统计的风险**：在严格遵守 D12 禁止手写行为规则的前提下，如果试图仅靠纯 Python 统计脚本从零长出开放世界的理解、权衡、承诺与反悔，代码复杂度会迅速膨胀，但仍然跨不过“理解修桥/屋顶漏雨/社会承诺”以及“未来与已有语言个体（如小余）共享同一世界底座”的结构性鸿沟。

**架构解耦原则**：把**客观世界引擎与主权边界（WorldKernel + EntityProtocol）**与**个体内部心智演化（EntityMind）**彻底切开。世界内核只做操作系统该做的事——物理裁定、局部视野投影、消息去重投递、线性权限校验、原子持久化与停步门；个体心智作为不透明的有状态进程运行在窄协议之上。

---

## 二、两层一协议总体结构

```text
┌───────────────────────────────────────────────────────────────────┐
│  Layer A：极薄确定性世界内核（WorldKernel，~500 行标准库 + SQLite）  │
│  写完即冻结，未来更换或升级任意认知底盘均无需重写世界或账本：         │
│   1. project_obs(world, id) -> 局部视野 + 生理读数 + msg_id 去重来讯 │
│   2. legal_actions(obs)     -> 完整物理合法动作集（必含 None）       │
│   3. settle(world, commits) -> 同步争用轮换、双边同拍同意、远处演化  │
│   4. WorldLedger + BoundaryStop -> 单事务原子落盘与整世界边界停步门  │
└───────────────────────────────┬───────────────────────────────────┘
                                │ 唯一窄协议（EntityProtocol）
        输入 TurnInput（内核签发）│                输出（严格二选一）
        · obs（只读局部所见）      │                · TurnCommit(stance, permit,
        · legal_acts（未裁剪）     │                    state_hash, private_blob)
        · cap（一次性线性令牌）     │                · HostFault(kind, detail)
                                ▼                   → 整世界一致边界停步！
┌───────────────────────────────────────────────────────────────────┐
│  Layer B：个体有状态心智壳（EntityMind，每人独立私有状态）            │
│  每拍随世界帧原子持久化进 private_blob（内核只存不改不偷看）：        │
│   1. EpisodicLog    ：只追加的本人亲历（所见、动作、回执）            │
│   2. ConcernLedger  ：本人自行增删改的关切、疑问、承诺、待复议事项    │
│   3. Program        ：未撤销的非社交多步身体动作缓冲                 │
│  + 可选只读亲历查阅工具（epistemic_tool.py，零排序零发令）            │
│  + 单一思考位点 Deliberator（唯一消费 DecisionCap 的主体边界）        │
└───────────────────────────────────────────────────────────────────┘
```

---

## 三、改变判断的具体机制与工程依据

### 1. 六条非规范性账本不变量（取代 865 行 `continuity.py`）

[experiments/world_os/kernel.py](../experiments/world_os/kernel.py) 的 `verify_transition` 绝不解析 `private_blob` 内容，也绝不判断“在疲劳 2 时本人应不应该休息”，只核对 6 条永久成立的客观边界：

| 不变量 | 核对内容 | 直接回应的既有反例 |
|---|---|---|
| **1. 物理守恒与争用见证** | 地形变迁（含无人看到的远处 `+ -> *`）、背包物品守恒、生理增减、按拍轮换的争用先手见证 | 同一颗果子不能被取两次；空地无故受阻报错 |
| **2. 视野非干扰** | `TurnCommit.envelope.view_hash` 须等于 `view_digest(project_obs(before, owner))` | 改动视野外或他人 `private_blob` 不改变本方 `obs` |
| **3. 备选集反截断** | `envelope.legal_acts` 须严格等于 `legal_actions(obs)`（必含 `None` 不行动） | 即使乙最终仍同意交货，提前删掉拒绝或 `rest` 仍被捕获 |
| **4. 能力谱系与双边同意** | 内核密封的一次性线性 `DecisionCap`；`give`/`take` 须双方当拍同时出示 `adopt` 许可，绝不 `retain` | 预测工具不能签发许可；旧表态不自动续签交货 |
| **5. 全员覆盖与失活不可变** | 名册上每名活体均有提交，失活者身体、精确类型、哈希与 `private_blob` 均不可改 | 不遗漏远处静默的丙；拒绝复活或 `0 -> False` 类型篡改 |
| **6. 故障即一致边界停步** | 任何实体返回 `HostFault` 立即抛出 `BoundaryHalt`，整帧不推进、不落盘 | 杜绝将超时、模型崩溃或格式错误伪装成 `Act('wait')` |

**能改变判断的例子**：针对 [docs/authority.md](authority.md) 中“疲劳为 2 时，旧校验器接受 `adopt(rest)` 却拒收 `defer`”的反例，[test_sovereignty.py](../experiments/world_os/test_sovereignty.py) 在完全相同的 `tick=0, tired=2` 拍初状态下，分别提交 `adopt(rest)`、`defer`、`refuse(rest)`、`abstain`、`suspend` 及各自的不透明 `private_blob`，五种立场全部通过 `verify_transition`；而仅把 `OptionEnvelope` 中的 `rest` 删除（保持最终动作不变）即被确定性拒收。

### 2. D06 暂停/恢复不变性与 `Delivery.msg_id` 幂等去重

- **整世界快照原子化**：`WorldState` 将共享地形、全体身体、在途 `inbox`、已投递 `delivered_ids` 及全员各自的 `state_hash` 和 `private_blob` 一起编入同一份 `WorldLedger` SQLite 事务（`PRAGMA synchronous=FULL`，只追加、无回档/删除/复活接口）。拍边界由 `BoundaryStop` 统一暂停与确认，避免跨系统切点不一致。
- **消息去重（W4/W5/R4）**：`Delivery` 新增唯一 `msg_id`。同一拍重复投递相同 `msg_id` 或把已进入 `delivered_ids` 的旧消息重放进 `inbox`，均在协议与内核入口被直接拒绝。

### 3. 统计回到其本来位置：轻量只读辅助工具

[experiments/world_os/epistemic_tool.py](../experiments/world_os/epistemic_tool.py)（约 100 行）展示统计组件在 World-as-OS 下的合理形态：仅作为可选、只读的亲历查阅辅助（按动作列直接亲历与同动词类比频次、提示今日新线索与夜间落出视距的历史区分线索），既不导入到 `kernel.py`，也不替主体做决定。若后续主线需要更精细的概率上下界或自动因子分解，可无痛替换为 #46 / #48 的独立估计模块而不触碰内核与账本。

---

## 四、分阶段实施路线与核心待决问题

1. **Stage 1（本 PR 交付候选，纯标准库，零模型，无闭环）**：沉淀 `protocol.py` + `kernel.py` + `epistemic_tool.py` 及 4 组独立单测，把薄内核的 6 条不变量、SQLite 故障回滚安全、`msg_id` 去重、整世界编解码与 AST 静态边界全部固化。
2. **Stage 2（需负责人拍板底盘后启动，仍为离线单拍静态对照）**：在 `Deliberator` 位点接入受控推理底盘，用**零目标提示词**执行三项硬门控单拍对照——（a）历史线索配对与联合后果能否在发令前改变取舍；（b）**反隐性偏置门控**：面对外界请求，只改本人 `ConcernLedger` 里的关切（如“屋顶漏雨”），检验是否能自然做出 `defer / refuse / abstain` 而不受 RLHF 顺从/求生先验主导；（c）记忆自取边界核查。
3. **Stage 3（须另行审批）**：仅当 Stage 1 与 Stage 2 全部过关，再另审极短步数（如 12–24 拍）的匿名小图联试方案、停步和现场保留细则。

### 两条必须诚实明示的边界与撤回条件

1. **RLHF 预训练偏置风险**：若 Stage 2 接入通用语言模型后，无论怎样修改 `ConcernLedger` 都会因预训练/对齐先验而机械顺从或默认采纳，则 Stage 2 不通过，须更换更中性基座或撤回该底盘方案。
2. **硬件确定性与 E3 主观同一性边界**：跨 GPU/批处理浮点误差可能破坏严格复现，因此早期须固定本地确定性运行时并仅在拍边界冻结；更重要的是，**`state_hash` 单调链仅能提供防篡改与反无状态冒充的工程证据，更换底层推理模型权重在 E3 上仍须诚实标为「接续未证」**，绝不把账本通过冒充为主观连续性证明。
3. **本架构候选的撤回条件**：若负责人拍板主线坚持纯零模型路线，本方案可收窄为仅采用 Layer A（薄内核 + 窄协议 + 非代判账本 + `private_blob` 快照契约），Layer B 交由零模型路线实现；若 Stage 1 内核存在任何泄露视野外信息、漏报选项截断、允许单边交付或将 `HostFault` 写入账本的路径，退回并修补对应不变量。
