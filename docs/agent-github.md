# 协调者的 GitHub 操作手册

主 Agent 负责 Issue、分支和 PR。按用户已授权的范围连续完成操作，无需逐步重复确认。仅要求改文件、本地部署或测试时，在约定范围内交付分支和验证结果。创建 Issue 或测试分支本身不授权推送、创建 PR、评论、合并或删除分支。

以下 PowerShell 命令按阶段选用，每步成功后再继续。示例按同仓库工作分支编写。若使用 fork，分别核对推送仓库、PR 目标仓库和来源分支。

## 确认任务和提交范围

```powershell
gh auth status
git remote -v
$repo = gh repo view --json nameWithOwner --jq .nameWithOwner
$repo
# 核对登录身份、origin 和目标仓库，防止向模板源仓库误发请求。
```

先按编号 `$issue` 用 `gh issue view $issue --repo $repo` 核实目标和验收条件。缺少 Issue 时按 [Issue 模板](../.github/ISSUE_TEMPLATE/) 用 `gh issue create --repo $repo` 建立。按[分支规范](branching-guidelines.md)从最新 `main` 创建工作分支，一个 Issue、分支和 PR 只处理一个目标。

范围外缺陷用 [Bug 模板](../.github/ISSUE_TEMPLATE/Bug提交.md)另建 `[Bug]` Issue，记录复现条件、影响、相关文件和阻塞关系，另开分支修复。

每次只暂存一个逻辑变更，运行适用检查并记录命令与结果。

```powershell
$branch = git branch --show-current
if (!$branch -or $branch -eq 'main') { throw '请切换到当前 Issue 的工作分支' }
git status --short --branch
git diff --check
git diff --cached --check
git diff --cached --stat
# 核对分支、工作区和暂存区，排除无关文件、生成物和空白错误。
```

通过后按[贡献指南](../CONTRIBUTING.md)提交。Commit、PR 和 Squash 标题遵循 Conventional Commits，使用小写英文类型和中文描述，如 `docs(agent): 补充合并检查步骤`。破坏性变更加 `!`，在正文或脚注用 `BREAKING CHANGE:` 说明迁移方法。

## 推送与创建 PR

```powershell
$sha = git rev-parse HEAD
git push -u origin $branch
$remoteRef = git ls-remote --exit-code origin "refs/heads/$branch"
if (!$remoteRef -or $remoteRef.Split("`t")[0] -ne $sha) { throw '远端与本地 HEAD 不一致' }
# 比对远端提交与 $sha，确保推送的是已验证的 HEAD。
```

已有 PR 时沿用其编号 `$pr`。新建时，`$title` 概括整组改动，`$bodyFile` 指向按 [PR 模板](../.github/pull_request_template.md)填写的正文文件。写清动机、最终行为、验证命令和结果，链接适用的 [ADR](adr.md) 并说明状态变化。完整解决时填写 `Fixes #123`，仅引用时将模板的 `Closes #` 换成实际编号，如 `#123`。

```powershell
$pr = gh pr create --repo $repo --base main --head $branch --title $title --body-file $bodyFile
# 保存新 PR 的 URL，后续命令直接使用它跟踪同一条 PR。
```

有 ADR 时，在对应记录补上 PR 链接并核对 Issue、PR 与 ADR 的相互引用。更新后重新验证、提交、推送并复审最新差异。

## 检查最新提交与评审

```powershell
function Get-VerifiedPullRequest {
    $info = gh pr view $pr --repo $repo --json baseRefName,headRefName,headRefOid,statusCheckRollup,reviewDecision,latestReviews | ConvertFrom-Json
    if ($LASTEXITCODE -ne 0 -or $info.baseRefName -cne 'main' -or $info.headRefName -cne $branch -or $info.headRefOid -ne $sha) {
        throw '无法确认 PR 分支与验证版本，请核对远端并重新汇合'
    }
    $info
}
Get-VerifiedPullRequest
gh pr checks $pr --repo $repo --watch
if ($LASTEXITCODE -ne 0) { throw 'CI 尚未通过' }
Get-VerifiedPullRequest
# 等待 CI 前后都核对目标、来源和提交，防止将旧结论用于新的改动。
```

必要 CI 必须全部通过，缺失、等待中或失败时不得合并。CI 失败回到验证，评审要求修改时回到实现。向同一分支追加提交后，重新验证、核对最新 HEAD 并复审。

```powershell
gh pr review $pr --repo $repo --comment --body-file $reviewFile
# 用自审正文文件记录检查范围、提交 SHA、验证结果和结论，供维护者复核。
```

有合并权限的维护者自审使用 **Comment**，作者不得 **Approve**。合并前确认至少一名具备权限的维护者已独立完成人工审核，所有讨论已解决。自审和 Agent 审查均不能替代人工审核。

## 合并和核验

只用 **Squash and merge**。先核对 PR 标题和最终提交信息，确认仍符合提交规范。

```powershell
gh pr merge $pr --repo $repo --squash --match-head-commit $sha
# 将合并限定到已验证的提交，避免合入评审后新增的改动。
```

```powershell
gh pr view $pr --repo $repo --json state,mergedAt,mergeCommit
gh issue view $issue --repo $repo --json state,url
# 确认状态为 MERGED、合并提交已生成，且 Issue 按关联方式关闭或保留。
```

若启用自动合并（`--auto`）或进入合并队列，继续跟踪直到确认合并。工作区允许切换时同步本地 `main`。

```powershell
git switch main
git pull --ff-only origin main
# 仅快进同步主分支，保留可能存在的本地分歧以便检查。
```

仅在合并已确认、分支没有新增改动且清理已获授权时，按分支规范先清理远端工作分支，再清理本地分支。禁止直接推送 `main`、强制推送、改写共享历史或绕过保护。

提交检查、身份验证、权限、网络、分支保护或合并队列阻塞时，保留本地成果和远程分支。记录失败命令、具体原因、当前 SHA、Issue 或 PR 链接、下一步和负责人。恢复后先核对远端实际状态，再从受阻步骤继续。
