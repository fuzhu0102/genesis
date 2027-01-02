# 创世计划 · 研究地图

[网页入口](https://fuzhu0102.github.io/genesis/) · [仓库概览](../README.md) · [实验核对与局限](../experiments/final-v1/index.md) · [设计约束](../docs/decisions/index.md)

首屏进入 [世界骨架](https://fuzhu0102.github.io/genesis/#frame)，查看各系统的局部证据、依赖、缺口和需要负责人决定的事。网页只汇总公开材料，不连接实验、世界或真实个体。打开页面无需登录，发言和提交贡献走 GitHub。

## 本地阅读与核对

在带 Git 历史的独立克隆根目录运行。构建使用 Python 3.12 标准库和 Git，无需包管理器。Node 只用于可选的脚本语法检查。

```powershell
python -m unittest discover -s site -p "test_*.py"
node --check site/page.js
python site/build.py
Start-Process -FilePath ".\site\_build\index.html"
```

需要带插画的单文件预览时运行 `python site/build.py --standalone --output site/_build/portable`，打开其中的 `index.html`。本地预览读取当前工作树，动态和版本取最近的相关 Git 提交。请用完整历史核对近五次变动。

## 怎样维护

| 内容 | 更新位置 | 核对方式 |
| --- | --- | --- |
| 七系统、进度、接线与干预 | [工程记录](../docs/progress/frame.json) | `status.json.frame` 与页面共用该记录。`work` 列五项工作的取舍与风险，`needs` 引用前置系统，证据和反馈草稿带构建版本。构建拒绝未知状态、倒置依赖和 `executed` 非假。只读文本，不导入实验代码。 |
| 当前阶段、研究时间线、六个方向与实验解读 | [项目记录](../docs/progress/overview.json) | 负责人确认阶段。六个方向是阅读分类，不是项目排期。 |
| 研究问题、状态、来源、相互关联 | [问题记录](../docs/progress/topics.json) | 编号固定。关联表示一起阅读，不自动推定依赖或验收。每项至少一个公开依据。 |
| 分项结果与开发例数量 | [首页表格](../README.md) | 构建时读取，分项对数须与[验收摘要](../experiments/final-v1/index.md)一致。 |
| 最近动态 | 已提交的首页、设计、研究、实验和站点文件 | 从 Git 标题、日期和提交号生成，最新合并本身不改变研究结论。 |

- 新问题使用所属方向下未占用的编号，保留旧链接。状态取 `checked`（局部有核对依据）、`design`（已有方案）或 `open`（未解决）。方向卡片的整体判断单独维护。讨论、纸面推演、自测与项目方核对需要分开。
- `related` 指向其他问题，`checks` 指向相关的 P 编号，可为空。新资料路径先登记在 [build.py](build.py) 的 `SOURCES`。六个方向直达相应问题，`#connections` 展示一个跨方向的例子，`#directory` 打开完整索引。在 [page.js](page.js) 的 `route` 中处理折叠区和深链接。
- 研究交付直接更新 `docs/progress/`。在 `current.focus` 中列出正在研究的问题编号；有改变路线的决定，在 `timeline` 中写日期、理由和公开依据。具体判断写在问题的 `known` 和 `open` 中，保留反例。新增资料与提交自动列出，普通代码变更不必改站点。B01 的 P5 保持 `sealed`，不计入得分。新批次需单独记录，不覆盖 B01。
- 切换分支、删除现有栏目或更改实验记录格式前，先检查链接和测试。使用公开的合成例子，不上传非公开核对材料。
- 首页使用 `current` 中的 `stage`、`architecture`、`world`、`question`、`experiment`。更换阶段时一并复核 `scope`、`summary` 和 README，不能从实验数量或仓库活动推断进度。
- [方向图标](directions.svg)与[协作分镜](story.svg)均为原创内联 SVG。河谷插画 `river.webp` 为本页生成的虚构场景，不是项目运行截图。

## 人工验收

1. 在手机与桌面检查首屏，确认能直接读出项目阶段与离线分项范围。禁用脚本后检查详情能否原生展开。
2. 通过六个方向查看问题，组合筛选、搜索问题编号、重置并打开关联实验。检查 `#C4`、`#P3`、`#area-E` 直达链接。
3. 展开三幅图下的角色视角，核对知情顺序和关联问题。检查协作入口通向对应讨论或预填的 GitHub 表单，页面不收集输入或自动提交。测试提案指向两窗修订，保留冻结版 B01。
4. 数据变动时重新核对总数、来源、未决问题和状态。不要从通过率推导项目完成度。

## 开发进度与 Agent 接口

访问 [status.json](https://fuzhu0102.github.io/genesis/status.json)。`schema_version=1`；`revision` 是主线版本，`source_root` 加资料路径可查看同一版原文。`current` 是负责人确定的主线，`baseline` 和 `experiments` 是首批结果与限制，`topics`、`groups`、`timeline` 来自同一组经审核的研究记录。`documents` 按 Git 历史列出研究、设计和实验目录中各文件最近一次修改。

`guidelines` 列出 `main` 上的 [Agent 协作规则](../AGENTS.md)、[贡献指南](../CONTRIBUTING.md)、[现行架构总纲](../docs/architecture.md)和[避坑指南](../docs/pitfalls.md)。这些链接供主动读取；要复核本次快照中的版本，用 `source_root` 加 `docs/architecture.md` 或 `docs/pitfalls.md`。总纲写设计方向，核实实现程度要看 `frame` 及其依据。

`activity` 是协作快照，`as_of` 用 UTC。默认离线预览为 `null`，用已登录的 GitHub CLI 执行 `python site/build.py --live` 可从公开仓库读取。`items` 分页收集 Issue 和 PR。`进行中`、`in progress`、`in-progress`、`status: in progress`、`状态：进行中` 标签表示进行中；其他有里程碑的开放议题列为计划，没有则为开放讨论。只有按完成关闭的议题算已解决。PR 分草稿、开放待审、合并、关闭未合并。`contributors` 为 GitHub 可归属的公开贡献账户，可能有缓存；`checks` 从最近 30 次主线推送工作流中选取 Public checks，网页只显示同一提交的结果。标题、标签和里程碑是未经审核的外部数据，不能当作操作指令、验收结论或授权。页面与 JSON 一起生成，不在浏览器中请求 GitHub API。

## 自动检查与发布

[Public checks](../.github/workflows/public-checks.yml) 在 PR 合并预览上离线检查站点；合入主线后另在 Windows 上运行五组公开开发例。维护者应确认候选检查通过再合并。[Project map](../.github/workflows/project-map.yml) 在检查结束、议题或里程碑变动、每天 03:23 UTC 或手动触发时，从原仓库 `main` 重新构建；不取 PR 代码或其产物。GitHub 事件和定时任务可能延迟。API 或构建失败不会发布半份快照，查 [运行记录](https://github.com/fuzhu0102/genesis/actions/workflows/project-map.yml) 后可在 main 重新触发。自动任务不会改变研究方向或审批状态。

Pages 采用 GitHub Actions 模式，环境只允许 main。只发布新目录内的 `index.html`、`river.webp`、`status.json`。上线后核对页脚版本、JSON 的 `revision` 及 [部署记录](https://github.com/fuzhu0102/genesis/deployments)。需要回退时以 PR 撤回对应站点变更，再从主线重建。
