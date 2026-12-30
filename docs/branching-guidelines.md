# 分支规范

本文规定分支的创建、命名、合并和删除方式。所有修改都应在工作分支中完成，并通过 Pull Request 合并到默认分支。

## 默认分支

- 以[项目设置](project/settings.toml)的 `github.base_branch` 为准，核对 GitHub 默认分支与保护规则。
- 禁止直接向默认分支推送提交。
- 禁止在默认分支上直接修改、提交或强制推送。
- 需要修改仓库内容时，先从最新的默认分支创建工作分支。

## 开发流程

1. 从最新的默认分支创建工作分支。
2. 在工作分支中完成代码、文档或配置修改。
3. 使用符合 [Commitlint 规范](../CONTRIBUTING.md#commit-和-pr-规范)的提交信息。
4. 在本地完成适用的格式检查、静态分析和测试。
5. 推送工作分支。Agent 解决 Issue 时默认用 `gh` 直接提交或复用目标为默认分支的 PR，核实 PR 编号、URL 和提交 SHA 后继续。
6. 根据评审意见修改并推送到同一工作分支，对最新提交重新验证和自审。
7. 满足下文的合并条件后，按授权使用 **Squash and merge** 合并。
8. 核验合并结果和远程分支删除情况，再按授权清理本地工作分支。

一个分支只处理一个相互关联的问题。发现范围明显扩大时，应拆分为多个 Issue、分支和 Pull Request。

```powershell
$base = gh repo view --json defaultBranchRef --jq .defaultBranchRef.name
if ($LASTEXITCODE -ne 0 -or !$base) { throw '无法确认默认分支' }
# 先确认项目的实际默认分支，避免向其他分支提交修改。
git switch $base
if ($LASTEXITCODE -ne 0) { throw '切换失败' }
git pull --ff-only origin $base
if ($LASTEXITCODE -ne 0) { throw '同步失败' }
# 在干净的工作区快进同步默认分支，确保新任务基于最新版本。
git switch -c docs/branching-guidelines
# 同步成功后按任务类型创建工作分支，避免直接修改默认分支。
```

完成提交与本地验证后，按 [GitHub 操作手册](agent-github.md)推送分支并核对远端 SHA。

## 分支命名

分支名使用以下格式：

```text
<type>/<short-description>
```

`<type>` 使用与 Commitlint 一致的小写类型，`<short-description>` 使用简短、明确、便于搜索的英文短语，并使用连字符分隔单词。

| 用途 | 前缀 | 示例 |
| --- | --- | --- |
| 新增功能 | `feat/` | `feat/export-by-date` |
| 修复问题 | `fix/` | `fix/export-last-order` |
| 更新文档 | `docs/` | `docs/branching-guidelines` |
| 构建系统 | `build/` | `build/update-cmake` |
| 工程维护 | `chore/` | `chore/update-dependencies` |
| 持续集成 | `ci/` | `ci/check-pr-title` |
| 代码重构 | `refactor/` | `refactor/date-parser` |
| 性能优化 | `perf/` | `perf/batch-order-query` |
| 代码样式 | `style/` | `style/format-cpp` |
| 测试修改 | `test/` | `test/export-date-range` |
| 撤销修改 | `revert/` | `revert/remove-date-filter` |

按 [Issue 类型映射](../CONTRIBUTING.md#提交-issue)和预计改动选前缀。缺陷用 `fix/`，调研和设计按产物选择，例如沉淀设计文档用 `docs/`，仅交付调研结论时无需建分支。`bug/`、`research/` 和 `design/` 均不作为分支前缀。

同一目标的实现方式发生变化时，沿用已有分支，在 PR 正文说明变化，Commit 和 PR 类型按实际改动确定。若出现独立目标，另建 Issue 和分支。

分支名还应遵守以下规则：

- 只使用小写英文、数字和连字符。
- 不使用空格、中文、下划线和连续斜杠。
- 不使用个人姓名、机器名或临时编号作为唯一标识。
- 不使用默认分支及其他受保护分支名称。
- 分支名应简短，并能表达改动目标。

## Pull Request 与合并

PR 目标分支为默认分支。PR 和 Squash 提交的标题均须符合 Commitlint 规范并概括整组改动。正文使用[仓库模板](../.github/pull_request_template.md)，完整解决议题时使用 `Fixes #<议题编号>`。

Agent 须对最新提交进行自审，只能选择 **Comment**，不得选择 **Approve**。合并前复核最新提交 SHA 和 GitHub PR 标签。验证完成、必要 CI 全部通过、无阻塞讨论、满足分支保护规则且没有 `人工审核` 标签时，Agent 可在授权范围内直接 **Squash and merge**。

只有人可以手动添加或移除 `人工审核` 标签。带此标签时，Agent 不合并、不启用自动合并、不加入合并队列，也不移除标签。等待人工合并，或在人工移除标签后重新检查全部合并条件。

## 同步默认分支

Pull Request 生命周期较长时，应及时将默认分支的最新变更同步到工作分支，并重新运行本地检查。同步方式遵循项目维护者要求，禁止使用强制推送覆盖他人提交。

## 分支删除

同仓库 PR 合并后，由 GitHub 的 **Automatically delete head branches** 自动删除远程工作分支。用模板创建新仓库时，须在新仓库单独核实该设置已启用、`人工审核` 标签已创建。具体核验步骤见 [GitHub 操作手册](agent-github.md)。

1. 确认 PR 状态为 `MERGED`，合并时的源分支 SHA 与已验证的提交一致，且合并提交 SHA 已进入默认分支。
2. 确认远程工作分支已删除。若仍存在或查询失败，保留分支并报告原因。不得删除默认分支、其他受保护分支、未合并分支或合并后有新提交的分支。
3. 获得清理授权后，确认工作区干净、本地工作分支仍指向合并时的源分支 SHA。切回默认分支并快进同步，再用 `git branch -d` 删除本地工作分支。Squash 会生成新提交，`-d` 可能拒绝删除。此时保留分支并复核，禁止直接改用 `-D`。

## 最小检查清单

- [ ] 修改不在默认分支直接完成。
- [ ] 分支从最新的默认分支创建。
- [ ] 分支前缀符合命名规范，交付类型发生变化时已在 PR 说明。
- [ ] Commit 和 PR 标题符合 Commitlint 规范。
- [ ] 已完成适用的本地检查和测试。
- [ ] 最新提交已有自审 Comment，必要 CI 通过，无阻塞讨论。
- [ ] 已复核 `人工审核` 标签、授权和保护规则，按规定完成 Squash 合并。
- [ ] 已核实 `MERGED`、源分支与合并提交的 SHA、远程分支删除情况，并记录本地清理结果。
