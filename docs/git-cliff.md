# git-cliff 变更记录

本项目使用 [git-cliff](https://git-cliff.org/) 根据 Conventional Commits 自动生成变更记录和 GitHub Release 发布说明。配置文件位于仓库根目录的 [`cliff.toml`](../cliff.toml)。

## Commit 分组

配置与 [commitlint 官方 Conventional 配置](https://github.com/conventional-changelog/commitlint/tree/master/%40commitlint/config-conventional)保持一致：

| Commit 类型 | 变更记录分组 |
| --- | --- |
| `feat` | 功能 |
| `fix` | 修复 |
| `perf` | 性能 |
| `refactor` | 重构 |
| `docs` | 文档 |
| `test` | 测试 |
| `build` | 构建 |
| `ci` | 持续集成 |
| `chore`、`style` | 维护 |
| `revert` | 撤销 |

历史上不符合 Conventional Commits 的提交仍会保留，并归入“其他”。新提交必须遵循 [贡献指南](../CONTRIBUTING.md) 中的格式。更多示例见 [Commit 与 PR 案例](commit-and-pr-examples.md)。

## 本地使用

Windows 使用以下命令安装：

```powershell
winget install git-cliff
# 安装 git-cliff，用于按标签和提交记录生成发布说明。
git-cliff --version
# 核对工具可用后再预览变更，避免发布时才发现环境缺失。
```

其他平台安装与当前平台匹配的 git-cliff 后，在仓库根目录执行：

```powershell
git-cliff --output CHANGELOG.md
# 按需在本地生成完整历史，便于比对已发布版本。

git-cliff --unreleased
# 检查上个标签以来的变更，防止遗漏待发布内容。

git-cliff --latest --strip header
# 预览最近标签对应的说明，核对发布范围。
```

配置文件只按 `vX.Y.Z` 正式标签划分版本，预发布标签不会截断正式版的变更记录。版本选择见[版本控制规范](../VERSIONING.md)。

## GitHub Actions

推送 `v*` 标签时，`.github/workflows/changelog.yml` 执行以下步骤。

1. 检出完整历史，确认标签所指提交已进入默认分支，并核对该提交内的发布开关和两份包元数据。
2. 用 `git-cliff --current --use-branch-tags` 生成当前标签相对上个正式标签的变更记录，核对版本标题。破坏性变更从 Squash 提交的 `BREAKING CHANGE:` 脚注提取迁移说明。
3. 创建或更新对应的 GitHub Release。

工作流使用 `contents: write` 创建 Release，仓库设置必须允许 Actions 创建和更新 Release。设置 `release.version_docs = false` 的下游项目应停用本工作流或维护自己的发布工作流。

## 发布流程

启用文档版本管理时，协调者在[合并核验](agent-github.md#合并和核验)后发布。沿用核验得到的 `$merged`、`$repo` 和 `$base`。仅在干净的目标分支工作区为实际合并提交打标签。基线已前移时，在独立工作区核验目标提交。

```powershell
git fetch origin --tags
if ($LASTEXITCODE -ne 0) { throw '无法读取标签基线' }
git tag --merged "origin/$base" --sort=-version:refname
git show "origin/${base}:package.json"
# 核对默认分支、最新标签和源码版本，确认 PR 批准发布的目标版本。

$commit = $merged.mergeCommit.oid
if (!$commit -or (git rev-parse HEAD) -ne $commit -or (git status --porcelain)) { throw '核对发布提交及工作区' }
git merge-base --is-ancestor $commit "origin/$base"
if ($LASTEXITCODE -ne 0) { throw '合并提交不在默认分支历史中' }
# 只对已合入且与工作区一致的提交生成发布说明。

$tag = 'v' + (Get-Content -Raw -Encoding utf8 package.json | ConvertFrom-Json).version
python -X utf8 -I tools/check_version.py --base "$commit^"
if ($LASTEXITCODE -ne 0) { throw '版本已占用或递增有误' }
python -X utf8 -I tools/check_version.py --tag $tag
if ($LASTEXITCODE -ne 0) { throw '标签名和源码版本不匹配' }
git-cliff --unreleased --use-branch-tags --tag $tag --strip header
if ($LASTEXITCODE -ne 0) { throw '变更说明生成失败' }
# 在创建标签前核对父提交、递增幅度和标签名，预览完整的未发布范围。

git tag -a $tag $commit -m "chore(release): 发布 $tag"
if ($LASTEXITCODE -ne 0) { throw '本地标签创建失败' }
python -X utf8 -I tools/check_version.py --tag $tag --commit $commit
if ($LASTEXITCODE -ne 0) { throw '标签、版本或合并提交不匹配' }
# 创建本地附注标签，解析实际指向并读取该提交的版本元数据，确认无误后再推送。

git push origin "refs/tags/$tag"
if ($LASTEXITCODE -ne 0) { throw '核对远端标签后再恢复' }
$remoteTag = git ls-remote --exit-code origin "refs/tags/$tag^{}"
if ($LASTEXITCODE -ne 0 -or !$remoteTag -or $remoteTag.Split("`t")[0] -ne $commit) { throw '远端标签与合并提交不符' }
# 只推送本次标签，核实远端解引用后的 SHA 与合并提交一致。

gh run list --repo $repo --workflow changelog.yml --commit $commit --limit 5
# 找到该提交和标签对应的发布任务，供下一步核验。
```

任务尚未出现时再查。核对该标签任务 `$runId` 后监控并检查发布说明。

```powershell
gh run watch $runId --repo $repo --exit-status
if ($LASTEXITCODE -ne 0) { throw '发布未成功，请核对任务日志' }
gh release view $tag --repo $repo --json tagName,isDraft,isPrerelease,url,body
# 确认任务成功、Release 标签准确、发布说明属于该版本且不是草稿或预发布。
```

中断恢复先比较本地标签、远端标签和合并提交。若标签已远端存在且指向正确，只核验或重试失败的 Release 工作流。本地标签存在但远端没有时，只在指向一致的情况下重试推送。指向不一致时停止，不强推、不删除标签。下游独立管理产品版本时须同时停用或调整此发布工作流，详见[分层说明](template.md)。发布正文参考[发布说明模板](changelog-template.md)。
