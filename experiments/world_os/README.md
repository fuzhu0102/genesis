# World-as-OS Stage 1 · 极薄确定性世界内核与窄协议原型

架构说明：[docs/world_os_architecture.md](../../docs/world_os_architecture.md) · 关联提案：[#50](https://github.com/fuzhu0102/genesis/issues/50) · [#38](https://github.com/fuzhu0102/genesis/issues/38)

本目录交付 [#50](https://github.com/fuzhu0102/genesis/issues/50) 的 **Stage 1（极薄确定性世界内核 + 唯一窄协议 + 非代判账本 + 可选只读亲历查阅工具）**，完全隔离新增，不修改 `experiments/frame01/`、`experiments/frame02/`、`experiments/b01/`、`experiments/b02/`、`docs/progress/` 或 `site/`。

> **严格遵守 D06–D12 边界**：本包不含任何闭环时钟驱动，不串联 `project_obs -> mind -> settle -> next tick`，不启动持续个体，不调用任何语言模型或外部服务，不导入 Frame 01 退役控制器，也不提供账本回档或复活接口。

## 假设、对照与模块分工

- **核心假设**：将客观世界结算与主权边界（`WorldKernel` + `EntityProtocol`）同个体私有心智状态（不透明 `private_blob` + 单调 `state_hash` 链）彻底解耦后，在线账本只需 ~200 行客观不变量即可同时保证物理守恒、视野非干扰、备选集反截断、双边同拍同意、全员覆盖与故障停步，且**永不复算本人应该作何取舍**。
- [protocol.py](protocol.py)：窄协议契约。含带唯一 `msg_id` 去重的 `Delivery`、局部视野 `Observation`、完整物理合法集 `legal_actions`、内核密封的一次性线性令牌 `DecisionCap`、`Permit`、单调哈希链 `next_state_hash`，以及与 `TurnCommit` 类型互斥的 `HostFault`。
- [kernel.py](kernel.py)：极薄世界内核。含只读局部投影 `project_obs`、单拍同步物理裁定 `settle`、6 条非规范性转换不变量 `verify_transition`、只追加单事务 SQLite 账本 `WorldLedger`、整世界序列化编解码 `encode_world`/`decode_world` 与拍边界暂停门 `BoundaryStop`。
- [epistemic_tool.py](epistemic_tool.py)：轻量只读亲历查阅辅助（约 85 行）。展示统计能力退回「可选只读工具」后的形态：按动作列出直接亲历与同动词类比计数、标出今日新线索及夜间不可见的历史区分线索；不打分、不排序、不发令。

## 失败与撤回判据

1. 若 `verify_transition` 或 `WorldLedger` 读取 `private_blob` 内容，或在同一 `tick=0, tired=2` 拍初状态下拒收 `adopt / defer / refuse / abstain / suspend` 任一合法立场，退回。
2. 若上游删掉任意物理合法选项（如 `rest` 或 `None`）后，即使最终发出相同动作仍通过校验，退回。
3. 若 `HostFault` 可伪装成 `TurnCommit` / `Act('wait')`，或在发生故障时部分个体推进/写入账本，退回。
4. 若同一 `msg_id` 重复投递未被拒收、视野外或他人 `private_blob` 修改改变了本方 `Observation`、单边交付或物品复制通过校验、遗漏远处静默个体或篡改失活者状态未被检出，退回。
5. 若静态 AST 检查发现闭环运行器、导入 Frame 01 退役控制链，或 `kernel.py` 依赖 `epistemic_tool.py`，退回。

## 代价与独立运行命令

代价：纯 Python 3.12+ 标准库（含 `sqlite3`），无外部依赖，四套独立离线检查总耗时约 0.1 秒。在仓库根目录分进程运行：

```text
python -ISB -X utf8 -m unittest discover -s experiments/world_os -p test_protocol.py -v
python -ISB -X utf8 -m unittest discover -s experiments/world_os -p test_kernel.py -v
python -ISB -X utf8 -m unittest discover -s experiments/world_os -p test_sovereignty.py -v
python -ISB -X utf8 -m unittest discover -s experiments/world_os -p test_epistemic_tool.py -v
```

以上检查全部使用各自独立手写的匿名合成材料，不构成连续运行证据，不证明主体主观同一性（E3），亦不解锁闭环试跑或接入真实模型。
