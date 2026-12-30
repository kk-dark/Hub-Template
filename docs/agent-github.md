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

从模板创建新仓库时，管理员在 GitHub 的 **Settings → General → Pull Requests** 启用 **Allow squash merging** 和 **Automatically delete head branches**，在 **Labels** 中创建 `人工审核`。核对 `main` 的保护规则。若要求额外批准，Agent 必须遵守，不能绕过。

```powershell
gh repo view $repo --json deleteBranchOnMerge,squashMergeAllowed
gh api "repos/$repo/labels/人工审核" --jq .name
# 首次使用时确认两个开关均为 true 且标签可用，避免沿用源仓库的设置假设。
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

已有 PR 时沿用其数字编号 `$pr`。新建时，`$title` 概括整组改动，`$bodyFile` 指向按 [PR 模板](../.github/pull_request_template.md)填写的正文文件。写清动机、最终行为、验证命令和结果，链接适用的 [ADR](adr.md) 并说明状态变化。完整解决时填写 `Fixes #<议题编号>`，仅引用时写 `#<议题编号>`。

```powershell
$prUrl = gh pr create --repo $repo --base main --head $branch --title $title --body-file $bodyFile
if ($LASTEXITCODE -ne 0) { throw '创建 PR 失败' }
$pr = [int]($prUrl -split '/')[-1]
# 从新 PR 的 URL 提取编号，后续查询与合并都指向这一条 PR。
```

有 ADR 时，在对应记录补上 PR 链接并核对 Issue、PR 与 ADR 的相互引用。更新后重新验证、提交、推送并复审最新差异。

## 自审与人工审核标签

默认由协调者自审最新差异，必要 CI 通过、讨论解决且满足仓库保护规则后，在授权范围内直接 Squash 合并。作者自审使用 **Comment**，不得 **Approve**。

需要人工把关时，由人手动给 PR 添加 `人工审核` 标签。只要标签还在，Agent 就暂停合并，不启用自动合并、不排队，也不自行移除标签。即使已有批准也要等待人合并，或由人移除标签后重新检查。人已合并时直接进入合并核验。

```powershell
function Get-VerifiedPullRequest {
    $info = gh pr view $pr --repo $repo --json state,isDraft,isCrossRepository,baseRefName,headRefName,headRefOid,labels | ConvertFrom-Json
    if ($LASTEXITCODE -ne 0 -or $info.state -ne 'OPEN' -or $info.isDraft -or $info.isCrossRepository -or
        $info.baseRefName -cne 'main' -or $info.headRefName -cne $branch -or $info.headRefOid -ne $sha) {
        throw '无法确认 PR 分支与验证版本，请核对远端并重新汇合'
    }
    if ($info.labels.name -contains '人工审核') { throw '暂停，等待人处理人工审核标签' }
}
Get-VerifiedPullRequest
gh pr checks $pr --repo $repo --watch
if ($LASTEXITCODE -ne 0) { throw 'CI 尚未通过' }
Get-VerifiedPullRequest
# 等待 CI 前后都核对目标、来源、提交和标签，及时发现新改动或人工介入。
```

必要 CI 缺失或仍在运行时等待。CI 失败回到验证，评审要求修改时回到实现。新提交必须重新验证和自审。核对 PR 的最终差异、讨论、验证证据和标题后，将检查范围、结果与剩余风险写入 `$reviewFile`。自审通过时，单独一行写 `自审通过 <完整提交 SHA>`，用 `$sha` 的实际值替换占位符。

```powershell
gh pr review $pr --repo $repo --comment --body-file $reviewFile
if ($LASTEXITCODE -ne 0) { throw '自审记录提交失败' }
# 将自审结论留在 PR 的评审记录中，供合并前检查和事后追溯。
```

## 合并和核验

先确认授权和 Squash 提交标题。合并前用[只读脚本](../tools/check_pr.py)核对同仓库 PR 的最新 SHA、标签、当前账号的自审 Comment、讨论、CI 和可合并状态。CI 总状态须为成功，且 `Agent workflow` 和 `commitlint` 在当前 PR 上的检查均已通过。仅有推送检查或早于本次 PR 的结果时继续等待。若项目调整必需任务，同步维护脚本的 `REQUIRED_JOBS` 和[测试](../test/tools/test_check_pr.py)。

```powershell
python -X utf8 -I tools/check_pr.py --repo $repo --pr $pr --branch $branch --sha $sha
if ($LASTEXITCODE -ne 0) { throw '合并条件未满足，停止合并' }
# 重新读取 GitHub 当前状态，标签、讨论或检查变化时立即停止。
gh api --method PUT "repos/$repo/pulls/$pr/merge" -f merge_method=squash -f sha=$sha
if ($LASTEXITCODE -ne 0) { throw '合并请求失败，请核对远端状态' }
# 直接提交 Squash 请求并锁定已验证的 SHA，避免排队后按过时条件合并。
```

标签检查和合并是两个请求。两步之间不要等待，若被打断就重新检查。不要使用 `--auto`、合并队列或管理员绕过。合并后按以下步骤核验。

```powershell
$merged = gh pr view $pr --repo $repo --json state,headRefName,headRefOid,baseRefName,isCrossRepository,mergeCommit | ConvertFrom-Json
if ($LASTEXITCODE -ne 0 -or $merged.state -ne 'MERGED' -or !$merged.mergeCommit.oid -or
    $merged.isCrossRepository -or $merged.baseRefName -cne 'main' -or
    $merged.headRefName -cne $branch -or $merged.headRefOid -ne $sha) { throw '请核对实际合并版本' }
gh issue view $issue --repo $repo --json state,url
# 确认合并的是已验证的提交，Issue 按关联方式关闭或保留。

git ls-remote --exit-code origin "refs/heads/$branch"
if ($LASTEXITCODE -ne 2) { throw '远端分支仍存在或查询失败，暂停清理' }
# 只有返回码 2 表示远端已无该引用，不能把网络故障当成自动删除成功。
```

GitHub 自动删除可能稍有延迟。若远端分支仍在，稍后重查，核对设置、分支保护和是否已有新提交，保留异常分支。工作区干净时同步本地 `main`。

```powershell
git switch main
if ($LASTEXITCODE -ne 0) { throw '切换主分支失败' }
git pull --ff-only origin main
if ($LASTEXITCODE -ne 0) { throw '快进同步失败' }
git merge-base --is-ancestor $merged.mergeCommit.oid origin/main
if ($LASTEXITCODE -ne 0) { throw '尚未确认合并提交进入远端 main' }
# 快进同步后确认合并提交已进入主分支，再考虑清理本地工作分支。
```

按[分支规范](branching-guidelines.md)核对本地工作分支 SHA 和清理权限。禁止直接推送 `main`、强制推送、改写共享历史或绕过保护。合并后发现的问题另提 Issue。

提交检查、身份验证、权限、网络、分支保护或合并队列阻塞时，保留本地成果和远程分支。记录失败命令、具体原因、当前 SHA、Issue 或 PR 链接、下一步和负责人。恢复后先核对远端实际状态，再从受阻步骤继续。
