# 创世计划 · 研究地图

[网页入口](https://fuzhu0102.github.io/genesis/) · [仓库概览](../README.md) · [实验核对与局限](../experiments/final-v1/index.md) · [设计约束](../docs/decisions/index.md)

项目处于规划阶段。当前只有匿名片段的离线检验。网页汇总已经公开的材料，不连接实验、世界或真实个体。打开页面无需登录，发言和提交贡献走 GitHub。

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
| 当前阶段、六个方向与实验解读 | [overview.json](overview.json) | 负责人确认阶段。六个方向是阅读分类，不是项目排期。 |
| 研究问题、状态、来源、相互关联 | [topics.json](topics.json) | 编号固定。关联表示一起阅读，不自动推定依赖或验收。每项至少一个公开依据。 |
| 分项结果与开发例数量 | [首页表格](../README.md) | 构建时读取，分项对数须与[验收摘要](../experiments/final-v1/index.md)一致。 |
| 最近动态 | 已提交的首页、设计、研究、实验和站点文件 | 从 Git 标题、日期和提交号生成，最新合并本身不改变研究结论。 |

- 新问题使用所属方向下未占用的编号，保留旧链接。状态取 `checked`（局部有核对依据）、`design`（已有方案）或 `open`（未解决）。方向卡片的整体判断单独维护。讨论、纸面推演、自测与项目方核对需要分开。
- `related` 指向其他问题，`checks` 指向相关的 P 编号，可为空。新资料路径先登记在 [build.py](build.py) 的 `SOURCES`。首页默认精选的问题编号见 [page.js](page.js) 的 `featured`。
- 后续分项的提问来自 `overview.json` 中的 `question`。有了正式报告，先复核结论与例外，再同步验收摘要和首页表格，移除对应的占位提问，更新解读、局限及受影响的问题。若出现未通过、缺测或新表格格式，须先扩展解析、状态展示和测试。当前构建会阻止把这类变化误报为通过。
- 切换分支、删除现有栏目或更改实验记录格式前，先检查链接和测试。使用公开的合成例子，不上传非公开核对材料。
- 品牌图形和方向图标由内联 SVG 绘制。河谷插画 `river.webp` 为本页生成的虚构场景，不是项目运行截图。

## 人工验收

1. 在手机与桌面检查首屏，确认能直接读出项目阶段与离线分项范围。禁用脚本后检查详情能否原生展开。
2. 通过六个方向查看问题，组合筛选、搜索问题编号、重置并打开关联实验。检查 `#C4`、`#P3`、`#area-E` 直达链接。
3. 切换桥边三方的视角。检查讨论链接只打开 GitHub 表单，不自动提交任何信息。
4. 数据变动时重新核对总数、来源、未决问题和状态。不要从通过率推导项目完成度。

## 发布条件

由维护者确认 Settings → Actions → General 允许本仓库运行工作流及所用的官方 Actions，再到 Settings → Pages 选择 GitHub Actions 作为发布源。仅合入原仓库 `main` 的相关路径变更，或手动在 `main` 运行 [Project map](../.github/workflows/project-map.yml)，才会构建发布候选。首次启用后可手动运行工作流。

工作流只打包 `site/_build` 里的静态文件。没有配置 Actions 发布源时跳过部署，入口在首次发布前可能返回 404。PR 分支不执行部署，也没有合并步骤。正式网址启用后，核对页面底部的提交链接和 [Pages 部署记录](https://github.com/fuzhu0102/genesis/deployments)。
