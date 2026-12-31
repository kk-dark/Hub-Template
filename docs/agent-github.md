# 协调者的 GitHub 操作手册

主 Agent 负责 Issue、分支和 PR。用户要求解决 Issue 时，默认连续完成开发、推送、用 `gh` 提交 PR、自审、等待 CI、合并和核验，无需逐步确认。用户明确要求仅本地、仅测试分支或仅提交 PR 时，按指定范围停止。单独创建 Issue 或只读调查不触发开发流程。

以下 PowerShell 命令按阶段选用，每步成功后再继续。示例按同仓库工作分支编写。若使用 fork，分别核对推送仓库、PR 目标仓库和来源分支。

## 从模板同步到下游

收到[下游同步指令](agent-template-sync.md)时，协调者从可信模板副本调用 `tools/sync_pr.py`，显式指定独立的下游目录、`OWNER/REPO` 和模板本地正式标签。所有写入都限定在核实的下游仓库。

1. `prepare` 基于下游最新默认分支复算差异。缺项、冲突或无适用更新时不建单。有适用更新时创建或复用下游 Issue 和工作分支。
2. 协调者按[下游版本规则](../VERSIONING.md)准备版本，按[角色分工](agent-workflow.md#下游同步的按需交接)组织验证和审查。提交后核对最新 SHA 和验证证据，再用 `publish` 推送并创建或复用 PR。仅交付 PR 时在核实后停止。
3. 协调者自审最终差异，用 `finish` 将自审结论绑定到最新 SHA，复查下游合并条件。带 `人工审核` 标签时等待人处理。条件满足后直接 Squash 合并并核验。

中断后先核对已有 Issue、分支、PR 和提交，再从受阻步骤恢复。下游启用文档版本管理时，合并核验后发布文档版本。独立管理产品版本的项目沿用自己的发布流程。

## 确认目标仓库

```powershell
gh auth status
git remote -v
$repo = gh repo view --json nameWithOwner --jq .nameWithOwner
$base = gh repo view $repo --json defaultBranchRef --jq .defaultBranchRef.name
if ($LASTEXITCODE -ne 0 -or !$base) { throw '无法确认默认分支' }
$repo
$base
# 核对登录身份、origin 和目标仓库，防止向模板源仓库误发请求。
```

从模板创建新仓库时，管理员在 GitHub 的 **Settings → General → Pull Requests** 启用 **Allow squash merging** 和 **Automatically delete head branches**，在 **Labels** 中创建 `人工审核`。以下设置在首次处理 PR 前核对，创建 Issue 无需等待这些设置。确认 `$base` 与[项目设置](project/settings.toml)中的 `github.base_branch` 一致并核对保护规则。若要求额外批准，Agent 必须遵守，不能绕过。

```powershell
gh repo view $repo --json deleteBranchOnMerge,squashMergeAllowed
gh api "repos/$repo/labels/人工审核" --jq .name
# 首次使用时确认两个开关均为 true 且标签可用，避免沿用源仓库的设置假设。
```

## 关联或新建 Issue

已有编号时，用 `gh issue view $issue --repo $repo` 核对目标、范围和验收条件。沿用人工或历史标题，跳过新建步骤。缺少编号时，选取现象或目标中的关键词作为 `$keyword`，先查重。

```powershell
$env:GH_PROMPT_DISABLED = '1'
foreach ($state in 'open', 'closed') {
    $matchesJson = gh issue list --repo $repo --state $state --limit 100 --search "$keyword in:title,body" --json number,title,state,url
    if ($LASTEXITCODE -ne 0 -or !$matchesJson) { throw '查重失败，请先核对远端' }
    $candidates = @($matchesJson | ConvertFrom-Json)
    $candidates
    if ($candidates.Count -ge 100) { throw '结果可能被截断，请细化关键词后再查' }
}
# 先查开放任务，再查已关闭的记录，避免历史结果挤掉仍在处理的任务。
```

找到同一目标的开放 Issue 时核对正文并复用。已关闭的问题再次出现时，在新任务中引用旧记录。确认需要新建后，按[标题规范](../CONTRIBUTING.md#提交-issue)准备 `$issueTitle`，按[模板](../.github/ISSUE_TEMPLATE/)将填好的正文保存到 `$issueBodyFile`，不含模板头和提示注释。

```powershell
$task = python -X utf8 -I tools/check_issue.py $issueTitle | ConvertFrom-Json
if ($LASTEXITCODE -ne 0 -or !$task.type) { throw '请修正 Issue 标题并重新校验' }
# 在写入 GitHub 前检查标题，读取任务类型、范围、默认分支前缀和建议标签。

$labelArgs = @()
if ($task.label) {
    $labels = @(gh api --paginate "repos/$repo/labels?per_page=100" --jq '.[].name')
    if ($LASTEXITCODE -eq 0 -and $labels -contains $task.label) {
        $labelArgs = @('--label', $task.label)
    }
}
# 只传目标仓库已有的分类标签，缺少标签或无法列出时省略，保证新仓库也能建单。

$issueRef = gh issue create --repo $repo --title $issueTitle --body-file $issueBodyFile @labelArgs
if ($LASTEXITCODE -ne 0 -or !$issueRef) { throw '创建结果不明，重试前先查重' }
# 直接提交已校验的标题和正文，保留返回的 URL 供核对。

$record = gh issue view $issueRef --repo $repo --json number,url,title,state,body,labels | ConvertFrom-Json
if ($LASTEXITCODE -ne 0 -or !$record.number -or $record.url -ne $issueRef -or
    $record.state -ne 'OPEN' -or $record.title -cne $issueTitle -or !$record.body) {
    throw '无法确认新建的 Issue，请核对远端'
}
$issue = $record.number
$record
# 核对实际编号、标题、正文、标签和验收条件，后续分支与 PR 沿用此编号。
```

范围外缺陷按 [Bug 模板](../.github/ISSUE_TEMPLATE/Bug提交.md)另建 `bug(scope): 现象`，记录复现条件、影响、相关文件和阻塞关系，另开分支修复。

## 分支与提交范围

按[分支规范](branching-guidelines.md)从最新默认分支创建工作分支。新建 Issue 时可参考 `$task.branch` 返回的默认前缀，沿用已有 Issue 或前缀为空时按交付物选择。一个 Issue、分支和 PR 只处理一个目标。

若项目启用文档版本管理，按[版本规范](../VERSIONING.md)在工作分支递增并验证版本。每次只暂存一个逻辑变更，运行适用检查并记录命令与结果。

```powershell
$branch = git branch --show-current
if (!$branch -or $branch -eq $base) { throw '请切换到当前 Issue 的工作分支' }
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
if ($LASTEXITCODE -ne 0) { throw '推送失败，请核对远端状态' }
$remoteRef = git ls-remote --exit-code origin "refs/heads/$branch"
if ($LASTEXITCODE -ne 0 -or !$remoteRef -or $remoteRef.Split("`t")[0] -ne $sha) { throw '远端与本地 HEAD 不一致' }
# 比对远端提交与 $sha，确保推送的是已验证的 HEAD。
```

协调者自行准备 `$title` 和 `$bodyFile`，用标题概括整组改动，按 [PR 模板](../.github/pull_request_template.md)填写动机、最终行为、验证命令和结果，链接适用的 [ADR](adr.md) 并说明状态变化。完整解决时填写 `Fixes #<议题编号>`，仅引用时写 `#<议题编号>`。

直接使用 `gh` 非交互提交，不打开网页或让用户提交表单。若先前只生成了表单、请求超时或会话中断，先查远端，复用同仓库、同来源和目标分支的开放 PR。

```powershell
$env:GH_PROMPT_DISABLED = '1'
$existing = @(gh pr list --repo $repo --state open --base $base --head $branch --json number,isCrossRepository --jq '.[] | select(.isCrossRepository == false) | .number')
if ($LASTEXITCODE -ne 0 -or $existing.Count -gt 1) { throw '无法确定现有 PR，请核对远端' }
# 禁用终端交互并查重，避免重试时重复提交或误用同名 fork 分支。

if ($existing.Count -eq 1) {
    $prRef = $existing[0]
} else {
    $prRef = gh pr create --repo $repo --base $base --head $branch --title $title --body-file $bodyFile
    if ($LASTEXITCODE -ne 0 -or !$prRef) { throw '创建结果不明，重试前先查远端' }
}
# 已有 PR 沿用原编号，新 PR 使用命令返回的 URL，确保后续检查指向同一条 PR。

$created = gh pr view $prRef --repo $repo --json number,url,state,isCrossRepository,baseRefName,headRefName,headRefOid | ConvertFrom-Json
if ($LASTEXITCODE -ne 0 -or !$created.number -or !$created.url -or $created.state -ne 'OPEN' -or
    $created.isCrossRepository -or $created.baseRefName -cne $base -or
    $created.headRefName -cne $branch -or $created.headRefOid -ne $sha) { throw 'PR 或提交与预期不符' }
$pr = $created.number
$created.url
# 以 GitHub 返回的编号、URL 和最新 SHA 确认提交成功，随后继续自审和 CI 检查。
```

有 ADR 时，在对应记录补上 PR 链接并核对 Issue、PR 与 ADR 的相互引用。更新后重新验证、提交、推送并复审最新差异。

## 自审与人工审核标签

默认由协调者自审最新差异，必要 CI 通过、讨论解决且满足仓库保护规则后，在授权范围内直接 Squash 合并。作者自审使用 **Comment**，不得 **Approve**。

需要人工把关时，由人手动给 PR 添加 `人工审核` 标签。只要标签还在，Agent 就暂停合并，不启用自动合并、不排队，也不自行移除标签。即使已有批准也要等待人合并，或由人移除标签后重新检查。人已合并时直接进入合并核验。

```powershell
function Get-VerifiedPullRequest {
    $info = gh pr view $pr --repo $repo --json state,isDraft,isCrossRepository,baseRefName,headRefName,headRefOid,labels | ConvertFrom-Json
    if ($LASTEXITCODE -ne 0 -or $info.state -ne 'OPEN' -or $info.isDraft -or $info.isCrossRepository -or
        $info.baseRefName -cne $base -or $info.headRefName -cne $branch -or $info.headRefOid -ne $sha) {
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

先核对任务范围和 Squash 提交标题。合并前用[只读脚本](../tools/check_pr.py)核对同仓库 PR 的最新 SHA、标签、当前账号的自审 Comment、讨论、CI 和可合并状态。CI 总状态须为成功，且 `github.required_jobs` 列出的工作流与任务在当前 PR 上均已通过。仅有推送检查或早于本次 PR 的结果时继续等待。若项目调整必需任务，同步核对工作流、保护规则、项目设置和[测试](../test/tools/test_check_pr.py)。

合并前在已自审的干净工作分支复核版本。将已审定的 Squash 正文写入 `$squashBody`，保留议题关联和必要的 `BREAKING CHANGE:` 迁移说明。若标题或正文有变动，先复核后再继续。

```powershell
git fetch origin --tags
if ($LASTEXITCODE -ne 0) { throw '无法刷新目标分支和标签' }
$baseSha = git rev-parse "origin/$base"
if ($LASTEXITCODE -ne 0 -or !$baseSha -or (git rev-parse HEAD) -ne $sha -or (git status --porcelain)) { throw '请核对工作区与提交' }
git merge-base --is-ancestor $baseSha $sha
if ($LASTEXITCODE -ne 0) { throw '目标已前移，先同步、验证并重新自审' }
# 确认工作分支包含最新目标提交，避免把过期检查用于新的合并结果。

python -X utf8 -I tools/check_version.py --base $baseSha
if ($LASTEXITCODE -ne 0) { throw '文档版本或标签冲突' }
# 检查并行任务是否占用版本。独立管理产品版本的项目会跳过此项。

python -X utf8 -I tools/check_pr.py --repo $repo --pr $pr --branch $branch --sha $sha --base-sha $baseSha
if ($LASTEXITCODE -ne 0) { throw '合并条件未满足，停止合并' }
# 重新读取 GitHub 当前状态，核对两端提交、标签、讨论和检查。
gh api --method PUT "repos/$repo/pulls/$pr/merge" -f merge_method=squash -f sha=$sha -f "commit_title=$title (#$pr)" -f "commit_message=$squashBody"
if ($LASTEXITCODE -ne 0) { throw '合并请求失败，请核对远端状态' }
# 直接提交 Squash 请求并锁定已验证的 SHA，避免排队后按过时条件合并。
```

标签检查和合并是两个请求。两步之间不要等待，若被打断就重新检查。不要使用 `--auto`、合并队列或管理员绕过。合并后按以下步骤核验。

```powershell
$merged = gh pr view $pr --repo $repo --json state,headRefName,headRefOid,baseRefName,isCrossRepository,mergeCommit | ConvertFrom-Json
if ($LASTEXITCODE -ne 0 -or $merged.state -ne 'MERGED' -or !$merged.mergeCommit.oid -or
    $merged.isCrossRepository -or $merged.baseRefName -cne $base -or
    $merged.headRefName -cne $branch -or $merged.headRefOid -ne $sha) { throw '请核对实际合并版本' }
gh issue view $issue --repo $repo --json state,url
# 确认合并的是已验证的提交，Issue 按关联方式关闭或保留。

git ls-remote --exit-code origin "refs/heads/$branch"
if ($LASTEXITCODE -ne 2) { throw '远端分支仍存在或查询失败，暂停清理' }
# 只有返回码 2 表示远端已无该引用，不能把网络故障当成自动删除成功。
```

GitHub 自动删除可能稍有延迟。若远端分支仍在，稍后重查，核对设置、分支保护和是否已有新提交，保留异常分支。工作区干净时同步本地默认分支。

```powershell
git switch $base
if ($LASTEXITCODE -ne 0) { throw '切换主分支失败' }
git pull --ff-only origin $base
if ($LASTEXITCODE -ne 0) { throw '快进同步失败' }
git merge-base --is-ancestor $merged.mergeCommit.oid "origin/$base"
if ($LASTEXITCODE -ne 0) { throw '尚未确认合并提交进入远端默认分支' }
# 快进同步后确认合并提交已进入主分支，再考虑清理本地工作分支。
```

启用文档版本管理时，每次合并后按[发布流程](git-cliff.md#发布流程)对已核验的 Squash 提交打标签，等待并核对 Release。失败时保留合并结果并从发布步骤恢复。

按[分支规范](branching-guidelines.md)核对本地工作分支 SHA 和清理权限。禁止直接推送默认分支、强制推送、改写共享历史或绕过保护。合并后发现的问题另提 Issue。

提交检查、身份验证、权限、网络、分支保护或合并队列阻塞时，保留本地成果和远程分支。记录失败命令、具体原因、当前 SHA、Issue 或 PR 链接、下一步和负责人。恢复后先核对远端实际状态，再从受阻步骤继续。
