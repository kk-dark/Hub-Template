# 下游更新提醒与可复用 CI

两项功能可以单独启用。提醒负责在下游发现可用更新并建单。协作 CI 负责验证调用仓库的提交和 PR。工作流文件属于项目，三方同步不会改写 `.github/`。

## 核对来源

下游先按[本地接入指南](template-sync.md)确认基线和项目设置。以下 PowerShell 示例使用两个独立的 Git 工作区。将路径和仓库名换成实际值，在下游工作分支通过 PR 安装工作流。已从整仓模板创建的项目先核对现有文件。

```powershell
$source = (Resolve-Path 'E:\Templates\Hub-Template').Path
$project = (Resolve-Path 'E:\Projects\MyApp').Path
$repo = 'team/MyApp'
$tag = 'v2.3.0'
git -C $source remote get-url origin
git -C $project remote get-url origin
$release = gh release view $tag --repo kk-dark/Hub-Template --json tagName,url,isDraft,isPrerelease | ConvertFrom-Json
if ($LASTEXITCODE -or $release.tagName -cne $tag -or $release.isDraft -or $release.isPrerelease) { throw '请核对正式发布' }
$release.url
# 确认模板来自 kk-dark/Hub-Template、下游对应 $repo，并核实所选 Release 已正式发布。

git -C $source fetch origin --tags
if ($LASTEXITCODE) { throw '无法刷新模板历史' }
$pin = git -C $source rev-parse --verify "refs/tags/$tag^{commit}"
if ($LASTEXITCODE -or $pin -cnotmatch '^[0-9a-f]{40}$') { throw '无法解析模板提交' }
$remote = git ls-remote --exit-code https://github.com/kk-dark/Hub-Template.git "refs/tags/$tag^{}"
if ($LASTEXITCODE -or !$remote -or $remote.Split("`t")[0] -cne $pin) { throw '本地与官方标签不符' }
git -C $source merge-base --is-ancestor $pin origin/main
if ($LASTEXITCODE) { throw '所选提交不在模板默认分支历史中' }
git -C $source show "${pin}:.github/workflows/agent-ci.yml"
git -C $source show "${pin}:.github/workflows/template-updates.yml"
# 将附注标签解析为完整提交，审查工作流、权限和检出动作，再决定采用哪些文件。
```

## 开启更新提醒

1. 确认下游已启用 Actions 和 Issues，`github.base_branch` 与默认分支一致。通过一次[模板同步](agent-template-sync.md)取得并审查 `tools/sync_notify.py` 及其配套工具。默认分支上的工具与工作流一同受下游评审保护。
2. 将上面审查过的 `template-updates.yml` 保存为下游 `.github/workflows/template-updates.yml`。已有同名文件时先比较差异。合入默认分支后，在 **Actions → Template updates → Run workflow** 选择默认分支。保留 `dry_run` 勾选先预览，取消勾选再运行才允许建单。
3. 在 **Settings → Secrets and variables → Actions → Variables** 新建仓库变量 `HUB_TEMPLATE_UPDATES`，值为 `true`，启用每周一 03:17 UTC 的检查。未设置或设为 `false` 时周期任务跳过，手动入口仍可用。模板仓库自身手动预览只运行隔离测试，始终禁止向模板建单。

同一仓库的提醒串行执行。提醒任务仅申请 `contents: read` 和 `issues: write`，手动预览沿用这组权限但工具不写入。检出固定到事件的下游提交，不保留凭据。公开模板使用 `git clone --no-checkout`，只读取 Git 对象。`GH_TOKEN` 仅传给下游的提醒命令。无需配置个人令牌或授予代码、PR、Actions 写权限。

工具按数字版本选取最高的正式 `vX.Y.Z` Release，排除草稿和预发布。从下游默认分支快照复算三方计划，只看项目启用的模块。无适用文件变化或仅需更新锁时直接结束。首次接入来源不清、缺项、冲突或默认分支已变化时先处理原因，再重新触发。

有更新时按模板版本和完整提交标识查找同步 Issue。已有开放任务会复用，已关闭任务不重开。创建响应中断时先查下游记录，再重跑。标题或标识不符、多条记录匹配时先核实。查重和创建是两次请求，避免与协调者的首次 `prepare` 同时运行。

需要在本机排查时使用 Python 3.11 或更高版本、Git 和已登录的 GitHub CLI。确认下游 `HEAD` 是当前默认分支最新提交，模板副本含完整历史和标签。

```powershell
python -X utf8 -I "$project/tools/sync_notify.py" --source $source --project $project --repo $repo --dry-run
# 只读查询正式发布和下游基线，在允许建单前核对受管文件清单。
```

## 调用只读协作检查

整仓模板中的 `agent-workflow.yml` 用 `./.github/workflows/agent-ci.yml`，两份文件固定在同一事件提交。跨仓库复用时，以下命令从已核实的 `$pin` 生成可直接审查的调用文件内容。将输出合入下游 `.github/workflows/agent-workflow.yml`，保留项目需要的触发范围。`uses` 中必须是实际的 40 位提交，禁止浮动分支、标签和未展开的变量。

```powershell
@"
name: Agent workflow
on:
  push:
    branches: ['**']
  pull_request:
permissions:
  contents: read
jobs:
  check:
    name: 协作
    uses: kk-dark/Hub-Template/.github/workflows/agent-ci.yml@$pin
"@
# 输出固定到已审查提交的 YAML，避免覆盖项目已有的调用配置。
```

调用方只给 `contents: read`，无需传入秘密。复用工作流检出调用仓库，用该仓库的 `tools/` 和 `test/tools/` 检查角色、链接、技术栈、版本和离线测试，PR 还校验目标提交上的版本基线。项目自己的构建、测试和提交检查仍由项目维护。

核对实际 PR 的工作流名 `Agent workflow` 和作业名 `协作 / 检查角色、ADR 和状态机`。同步更新[项目设置](project/settings.toml)的 `github.required_jobs`。若保护规则要求旧作业，先在迁移 PR 上确认新作业通过，再由维护者替换规则中的旧名称，保留其他必要检查。

## 交付与故障恢复

提醒使用 `GITHUB_TOKEN`，不依赖建单事件触发下一轮 CI。由协调者用获授权的个人身份按[下游交付流程](agent-template-sync.md)复用 Issue、复算计划并发布 PR。推送和创建或更新 PR 分别触发 `push` 与 `pull_request` 检查。合并前必须确认最新提交对应的 PR 检查成功。

```powershell
$pr = 12
$head = gh pr view $pr --repo $repo --json headRefOid --jq .headRefOid
if ($LASTEXITCODE -or !$head) { throw '无法确认 PR 提交' }
gh run list --repo $repo --commit $head --event pull_request
gh pr checks $pr --repo $repo
# 将示例编号换为下游 PR，确认本次提交实际触发了 PR 检查，再定位失败的任务。
```

若缺少检查，核对调用仓库的 Actions 策略、工作流路径、完整提交、事件过滤和发布 PR 的身份。临时故障可在原运行记录重跑失败任务。版本或内容错误先修正，在原分支重新验证、推送，复用同一 PR，按新 SHA 自审。基线前移时先重新计算计划。必要检查未通过时保持 PR 开放。

## 升级、停用与回滚

- **升级**时重新核实正式标签，比较新旧工作流、工具、权限和任务名。通过下游 PR 更新外部调用的完整提交或两份本地工作流。先手动预览，再核对真实 PR 检查。
- **停用**时将周期变量设为 `false`。需要同时停用手动入口时，在 Actions 禁用该工作流或通过 PR 移除提醒文件。停用复用 CI 前先恢复原有检查，验证替代任务并同步保护规则。
- **回滚**时通过 PR 恢复先前审定的调用提交、工作流和项目设置。若已同步文件，按[回滚说明](template-sync.md#更新验证与回滚)一并恢复受管文件和锁。已发布标签保持不变，启用文档版本管理时另发新版本。
- **离线更新**始终可用。按[本地指南](template-sync.md)使用 `adopt`、`check`、`preview` 和 `update`，只需本地模板副本和下游目录。
