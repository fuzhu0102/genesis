# 怎样参与创世计划

**只想讨论也可以。** 在 [Issues](https://github.com/fuzhu0102/genesis/issues/new/choose) 写下你读到的段落、你认为还成立的另一种解释，以及什么例子能分辨它们。只改一处错字可以直接开 PR。涉及接口、多人协作或方案取舍时，先开 Issue 说清准备改哪些文件，确认分工后再动手。

## 每人一个工作区，每件事一个分支

GitHub 上的 `fuzhu0102/genesis:main` 是公开基线。外部协作者用自己的 Fork，不需要原仓库的写权限。网页上点 **Fork → Create fork**，然后克隆自己的副本。以下命令中替换 `YOUR_LOGIN`；分支名用自己的议题，例子是完善回执文档。

```bash
git clone https://github.com/YOUR_LOGIN/genesis.git
cd genesis
git remote add upstream https://github.com/fuzhu0102/genesis.git
git fetch upstream main
git switch -c docs/receipt-example upstream/main
git status --short --branch
```

并行做第二件事时，也可在同一个克隆里运行 `git worktree add -b research/alternative ../genesis-alternative upstream/main`。工作区共用提交历史，不能用来隔离私密数据。不要把旧的内部仓库、工作分支或历史直接推到公开 Fork。

修改后检查 `git diff`。提交前核对 Git 作者邮箱，需要隐藏邮箱时使用 GitHub Settings → Emails 给出的 noreply 地址，并只在当前克隆中设置。下面只暂存例子中的文件：

```bash
git add -- docs/final-v1/body.md
git diff --cached --check
git diff --cached
git commit -m "docs: 补充回执迟到的例子"
git push -u origin HEAD
```

回到 GitHub，选择 **Compare & pull request**，目标选 `fuzhu0102/genesis:main`。尚未做完的用 Draft。退修时在原分支追加提交，推送后同一个 PR 会更新。遇到冲突先核对双方意图，保留无冲突的改动；涉及同一问题的不同结论，交给终审人裁决，不整份覆盖或强推。

## 什么算交付

- 研究：链接到来源和具体位置，写清读到的部分、反例和结论边界。
- 设计：给出一个能改变判断的例子，说明替代了什么、什么情况下应撤回。架构和实验范围由项目负责人决定。
- 实现：给出测试环境、完整命令、实测结果和未覆盖项。只提交可公开的合成例子，不上传真实经历、凭据、运行日志、封存题或独立核对材料。

## 从候选到正式版本

1. 开 PR 只代表交付候选。其他人可以评论、复核或提出反例，不自行验收和合并。提交者不能把自己的自测当作独立验证。
2. 梁小余按 PR 最新提交核对实际差异、受影响接口和证据，记录通过、退修或暂缓及理由。补交改变了受审内容就重新核对。讨论需要解决；不能验证的部分保留为未决。外部代码先检查再决定是否隔离测试，不在有凭据、私有材料的环境自动运行。
3. 由梁小余通过仓库维护账号 `@fuzhu0102` 对已核对的提交执行 **Squash and merge**，再核对 `main`、合并提交和 PR 状态。维护者自己的 PR 也要保留复核依据，不以自己的 GitHub 批准票代替审查。仓库不自动合并。
4. 内部工作区继续在各自分支交付，由整合者从最新公开基线另开分支，仅带入审核过的公开差异，走同样的 PR 流程。公开变更回到内部时按 PR 和提交逐项核对。合并不会改变已冻结的实验版本，也不授予执行权限。
