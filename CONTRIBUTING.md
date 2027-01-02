# 怎样参与创世计划

**只想讨论也可以。** 在 [Issues](https://github.com/fuzhu0102/genesis/issues/new/choose) 写下你读到的段落、你认为还成立的另一种解释，以及什么例子能分辨它们。只改一处错字可以直接开 PR。涉及接口、多人协作或方案取舍时，先在相关 Issue 说清准备改哪些文件，确认分工后再动手。

动手或评审前先读[现行架构总纲](docs/architecture.md)和[避坑指南](docs/pitfalls.md)。碰到相似问题时，把这次最能改变判断的反例和公开依据补到原条目，注明是设想、静态检查还是实测。用编程助手协作时，请一并交接 [AGENTS.md](AGENTS.md) 和相关限制。

## 怎样接手主线

1. 从[主线工作地图](docs/README.md)找问题、系统和证据。先看 [#38](https://github.com/fuzhu0102/genesis/issues/38)、[相关议题](https://github.com/fuzhu0102/genesis/issues)和 [PR](https://github.com/fuzhu0102/genesis/pulls)，包括已关闭的讨论、最新提交和退修理由。已有同题就跟帖，另开时可用[议题模板](.github/ISSUE_TEMPLATE/proposal.md)。
2. 写明 `main` 基线、要补的证据、拟改文件和接口、要与谁协调。多人改同一个类型、校验或进度条目时，先约定谁改哪部分、按什么顺序合入。接手时回到原讨论确认上次停在哪里；暂停时也留下已做、未做和重开的条件。
3. 按[有效决策](docs/decisions/index.md)核实操作范围。只做静态接线、只读展示和获准的匿名独立部件检查。各自另备输入，测试、网页、CI 都不能把前一环的输出交给下一环，不能回灌。旧命令、他人自测和合并均不扩大授权。
4. 用[PR 模板](.github/pull_request_template.md)交代改动和证据。研究、设计、实验分别从[研究索引](research/README.md)、[工作地图](docs/README.md)、[实验索引](experiments/README.md)进入；从相关正文链到新文件。改变了已知结论、问题或系统证据，按[站点说明](site/README.md)同步对应记录。只改导航不要改能力状态。

示例跟帖：「D1，基于 main 的 `<提交号>`。想在 `docs/continuity/reconsideration.md` 补一个消息迟到的纸例，区分未送达和主动暂缓。只动复议段，不改投递接口。若两份记录已经能区分，就改为说明依据。谁在改这段？」

## 贡献许可

提交 PR 前，请确认你有权将所贡献的内容按本项目的 [GNU AGPL 第 3 版](LICENSE)（`AGPL-3.0-only`）许可。涉及第三方材料时，请注明来源和适用条款，保留原有声明；不确定能否随仓库分发时，请只提供链接。

## 每件事一个分支，交付走 GitHub PR

GitHub 上的 `fuzhu0102/genesis:main` 是唯一协作基线。人和编程助手遵循同一流程，不按人分配固定目录或常驻分支。外部协作者用自己的 Fork，不需要原仓库的写权限。网页上点 **Fork → Create fork**，然后克隆自己的副本。以下命令中替换 `YOUR_LOGIN`，例子沿用上面的复议提案。

```bash
git clone https://github.com/YOUR_LOGIN/genesis.git
cd genesis
git remote add upstream https://github.com/fuzhu0102/genesis.git
git fetch upstream main
git switch --no-track -c docs/late-message upstream/main
git rev-parse HEAD
git status --short --branch
```

下一件事开始前先确认没有未提交的改动，重新执行 `git fetch upstream main`，再从 `upstream/main` 建新的议题分支。需要并行时各自在自己的 Fork 或独立克隆中工作，不共用同一份检出目录。旧内部仓库和提交历史不得直接推到公开 Fork。

修改后检查 `git diff`。提交前核对 Git 作者邮箱，需要隐藏邮箱时使用 GitHub Settings → Emails 给出的 noreply 地址，并只在当前克隆中设置。下面只暂存例子中的文件：

```bash
git add -- docs/continuity/reconsideration.md
git diff --cached --check
git diff --cached
git commit -m "docs: 区分消息未送达和本人主动暂缓"
git push -u origin HEAD
```

回到 GitHub，选择 **Compare & pull request**，目标选 `fuzhu0102/genesis:main`。尚未做完的用 Draft。退修时在原分支追加提交，推送后同一个 PR 会更新。遇到冲突先核对双方意图，保留无冲突的改动；涉及同一问题的不同结论，交给终审人裁决，不整份覆盖或强推。

## 什么算交付

- 研究：链接到来源和具体位置，写清读到的部分、反例和结论边界。
- 设计：给出一个能改变判断的例子，说明替代了什么、什么情况下应撤回。架构和实验范围由项目负责人决定。
- 实现：给出测试环境、完整命令、实测结果和未覆盖项。只提交可公开的合成例子，不上传真实经历、凭据、运行日志、封存题或独立核对材料。

涉及认知的改动要指出：本人能用什么、状态如何变化、谁在何时使用、怎样影响判断。逐条核对正常、异常、默认和退路；没找到实际消费者就写未接通。模型路线还要交代具体版本、资源、推理接口、个人状态归属、中断接续和失败处理。缺接入或许可就列阻塞，不能用手写答案验收。

## 从候选到正式版本

1. 开 PR 只代表交付候选。其他人可以评论、复核或提出反例，不自行验收和合并。提交者不能把自己的自测当作独立验证。
2. 梁小余按 PR 最新提交核对实际差异、受影响接口和证据，记录通过、退修或暂缓及理由。补交改变了受审内容就重新核对。讨论需要解决；不能验证的部分保留为未决。外部代码先检查再决定是否隔离测试，不在有凭据、私有材料的环境自动运行。
3. 由梁小余通过[仓库维护账号](.github/CODEOWNERS) `@fuzhu0102` 对已核对的提交执行 **Squash and merge**，再核对 `main`、合并提交和 PR 状态。维护者自己的 PR 也要经过独立复核并保留依据，不以自己的 GitHub 批准票代替审查。仓库不自动合并。
4. 交接凭据是 PR 链接、受审提交和验证结果。没有推送权限的助手把候选差异交给维护者审查，维护者只代提交可公开的内容，仍走 PR。旧的本地提交只供追溯，不能替代 PR。合并不会改变已冻结的实验版本，也不授予执行权限。
