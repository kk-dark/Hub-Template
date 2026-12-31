# 由协调者更新下游项目

> 请用可信模板副本 `E:\Templates\Hub-Template` 的 `v2.3.0` 更新下游 `E:\Projects\MyApp`（`team/MyApp`），保留项目定制，按下游规则验证、提交 PR 并在满足条件后合并。

协调者接到这类指令后负责完成以下步骤。仅要求提交 PR 时，在核实 PR 后停止。仅要求本地接入、预览或更新时，使用[离线命令](template-sync.md)。下文的路径、仓库和正式标签均为示例。每步成功并核实结果后再继续。

从[更新提醒](agent-update-checks.md)开始时，先核对下游仓库、Issue 中的版本和完整模板提交。已有开放任务将被复用。提醒后默认分支可能已变化，仍须重新计算差异。已关闭的任务先查明原因，由维护者决定是否重开。

## 确认来源和目标

使用 Python 3.11 或更高版本、Git 和已登录 `github.com` 的 `gh`。模板和下游使用独立的完整 Git 副本，各自的 `origin` 只有一个读取地址和一个推送地址，均指向自身。支持 GitHub HTTPS 和 Git SSH 地址。先核实模板历史、标签和当前工具代码可信，确认有权更新指定的下游。工具从模板副本运行，只在下游操作分支和 GitHub 记录。

```powershell
$source = (Resolve-Path 'E:\Templates\Hub-Template').Path
$project = (Resolve-Path 'E:\Projects\MyApp').Path
$repo = 'team/MyApp'
$target = 'v2.3.0'
$tool = Join-Path $source 'tools/sync_pr.py'
$common = @('--source', $source, '--project', $project, '--repo', $repo, '--version', $target)
gh auth status --hostname github.com
git -C $source show -s --oneline "refs/tags/$target^{commit}"
git -C $project status --short --branch
# 核对账号、模板标签和下游现场，防止在另一个项目或未保存的任务上启动同步。
```

先读下游 `AGENTS.md` 和 `docs/project/settings.toml`，核对默认分支、必需的 PR 检查、启用模块和发布开关。按[仓库设置](agent-github.md#确认目标仓库)核实 Squash、自动删除分支和 `人工审核` 标签。任何一项缺失时，先交项目维护者处理。不要在同步任务中修改仓库策略。

## 准备并审查差异

新任务从干净的下游默认分支开始。已有 `.hub-template.lock.json` 时沿用锁。首次接入会在内存里[识别基线](template-sync.md#首次接入)。来源有歧义时先核实历史记录，确认原来使用的标签后才在 `$common` 末尾追加 `@('--from-version', 'v2.1.0')`，后续步骤使用同一组参数。

```powershell
python -X utf8 -I $tool prepare @common
if ($LASTEXITCODE -ne 0) { throw '先核对同步停止原因' }
# 从下游最新默认分支复算三方差异，确认存在可交付的文件更新后才创建或复用 Issue 和分支。
```

- 看到 `无需更新` 时结束。仅锁有变化也不建单、不写锁、不推送。看到 `已核验` 时转到合并后核验和发布。
- 看到 `已准备` 时记录 Issue 和工作分支。版本、完整模板提交和分支名用于恢复任务。看到 `复用已提交的同步分支` 时检查现有提交，跳过重复写入和提交。
- 缺少项目信息、来源不明或冲突时整批停止。按[本地冲突处理](template-sync.md#检查和预览)核实定制，必要的项目调整先按下游流程单独交付，再重新准备。

```powershell
git -C $project status --short --branch
git -C $project diff --cached
git -C $project diff --cached --check
if ($LASTEXITCODE -ne 0) { throw '先修正暂存差异' }
# 核对新增、改名、删除和模板锁，确认保留的项目补充与计划一致，避免把其他任务一起提交。
```

按[下游同步的按需交接](agent-workflow.md#下游同步的按需交接)分派研究、实施、验证和独立审查。检查受管脚本、链接和项目验证入口后再运行下游代码。工具只允许提交复算出的文件和锁，以及启用文档版本管理时的版本字段。额外适配要独立处理。不能用手改锁的方式消除差异。

当 `release.version_docs = true` 时，按**下游自己的**[版本规范](../VERSIONING.md)从下游基线递增一次，在下游目录完成版本检查并仅追加暂存 `package.json` 和 `package-lock.json`。当开关为 `false` 时保留产品版本。目标模板标签只用来选取同步内容。

## 提交与发布 PR

以下提交示例仅用于新准备的变更。先按下游测试入口完成适用验证，核实暂存范围和版本。记录实际命令、结果与未覆盖范围。收到失败报告时停止交付。

```powershell
$baseSha = git -C $project rev-parse HEAD
git -C $project diff --cached --stat
git -C $project diff --cached --check
if ($LASTEXITCODE -ne 0) { throw '暂存区检查失败' }
# 新任务提交前记录下游基线，复核版本修改没有引入依赖或其他变化。

git -C $project commit -m "chore(sync): 同步项目模板至 $target"
if ($LASTEXITCODE -ne 0) { throw '提交失败，请核对下游检查' }
# 将受管文件和锁一同提交，确保后续可按同一提交验证和撤销。
```

复用已有提交时，从已核实的下游默认分支取得 `$baseSha`。检查所有待推送提交，确认验证和审查对应最终内容。将实际命令与结果写入 `$validation`，将保留的项目定制、下游版本选择、兼容性与风险写入 `$notes`。两者是将公开给下游协作者的文字，去除凭据、敏感日志和额外的关单指令。

```powershell
$sha = git -C $project rev-parse HEAD
git -C $project log --stat "$baseSha..$sha"
git -C $project diff --check $baseSha $sha
if ($LASTEXITCODE -ne 0) { throw '检查最终提交差异' }
# 将下游验证证据绑定到完整提交 SHA，检查中间提交是否包含无关文件。

python -X utf8 -I $tool publish @common --sha $sha --validation $validation --notes $notes
if ($LASTEXITCODE -ne 0) { throw '请先核对远端分支和 PR 记录' }
# 核对计划、内容、版本及提交范围后推送指定 SHA，用 gh 提交或复用 PR 并核实其正文和提交。
```

记录返回的 PR URL 为 `$pr`。对照版本、文件统计、项目补充、验证、回滚及 `Fixes` 关联核对完整差异。按[自审与人工审核标签](agent-github.md#自审与人工审核标签)在等待前后检查分支、SHA 和标签。有 `人工审核` 时保留现场，等待人合并或移除标签。Agent 不添加或移除该标签。

```powershell
gh pr diff $pr --repo $repo
gh pr checks $pr --repo $repo --watch
if ($LASTEXITCODE -ne 0) { throw '请核查必需的 PR 检查' }
# 对照远端实际差异等待本次 PR 的 CI，通过后才能记录自审结论。
```

## 自审、合并与恢复

协调者自行复核最新提交、讨论、验证结果和剩余风险。仅在通过时准备 `$review` 正文，写明检查范围、结论和风险，另起一行写 `自审通过 <完整下游提交 SHA>`，用实际的 40 位 `$sha` 替换占位符。提交变化后旧的验证和自审失效。

```powershell
python -X utf8 -I $tool finish @common --sha $sha --review $review
if ($LASTEXITCODE -ne 0) { throw '先核对 PR 状态和合并结果，再按受阻步骤恢复' }
# 按下游规则核对最新 SHA、讨论、CI 和保护条件，记录自审 Comment，再次检查后直接 Squash 并核验。
```

不会启用自动合并、排队或绕过保护。标签查询与合并是两个请求，存在短暂时间窗口。合并请求限定已审 SHA。核验涵盖关联 Issue 关闭、合并提交进入默认分支、父提交和文件树与审查结果一致、模板锁正确、远端分支已自动删除。保留本地工作分支，工作区允许时快进本地默认分支。启用文档版本管理时在**下游目录**按[发布流程](git-cliff.md#发布流程)为实际合并提交发布下游版本。

| 中断位置 | 恢复方法 |
| --- | --- |
| 创建 Issue、写文件或暂存后 | 用原参数重新 `prepare`。只补齐与基线或计划一致的内容。若已另行暂存版本，先核对现有差异，从提交步骤继续 |
| 已提交、已推送或创建 PR 响应丢失 | 确认分支与最新提交，复用相同证据重跑 `publish`。同名记录重复、标识不符或有人修改 PR 正文时保留现场并核对 |
| CI 失败、未解决讨论或基线前移 | 先处理原因。基线变化按下游规则同步分支、复算计划和版本。新提交重新验证、`publish` 并自审，不强推 |
| 已有同一 SHA 的自审、合并响应丢失、人已合并或清理延迟 | 重跑 `finish`。复用当前账号的有效自审，已合并时只核验。远端分支仍在时等待或排查，不手动删除 |
| 已合并后需要撤销 | 按下游流程另开任务[撤销整笔同步](template-sync.md#更新验证与回滚)，同时恢复文件和锁。已发布版本不移动，启用版本管理时另发新版本 |
