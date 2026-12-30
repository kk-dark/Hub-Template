# 版本控制规范

文档、可选规范和协作工具作为一套交付物，采用 [Semantic Versioning 2.0.0](https://semver.org/spec/v2.0.0.html)。[项目设置](docs/project/settings.toml)中的 `release.version_docs = true` 启用文档版本检查。每个合入默认分支的 PR 递增一次。分支上的修正、补测和复审提交沿用同一目标版本。

[package.json](package.json) 的 `version` 是源码版本。`package-lock.json` 中顶层版本和根包版本必须一致。正式发布使用 `vX.Y.Z` 标签，指向已验证的 Squash 合并提交。GitHub Release 记录本版本包含的变更。文档正文和每条提交标题不重复维护版本号。

## 如何选择版本

| 影响 | 递增 | 示例 |
| --- | --- | --- |
| 需要下游修改现有入口、脚本调用或配置才能继续使用 | 主版本，次版本和修订号归零 | 移动公开规范路径、引入不兼容的必填配置 |
| 兼容现有使用方式的新能力 | 次版本，修订号归零 | 增加可选技术栈或新的检查命令 |
| 兼容性修复与日常维护 | 修订号 | 更正链接、修复校验误报、澄清规则 |

同一 PR 有多种变更时取影响最大的一项。主版本变化要在 PR 和 Squash 标题加 `!`，正文写明 `BREAKING CHANGE:` 和迁移路径。发布前审查实际兼容性，CI 只检查数字和版本一致性。

## 在工作分支准备版本

```powershell
git fetch origin --tags
if ($LASTEXITCODE -ne 0) { throw '无法读取版本基线' }
$base = gh repo view --json defaultBranchRef --jq .defaultBranchRef.name
if ($LASTEXITCODE -ne 0 -or !$base) { throw '无法确认目标分支' }
git tag --merged "origin/$base" --sort=-version:refname
git show "origin/${base}:package.json"
# 核对目标分支已有的正式标签和源码版本，按两者较高值确定递增起点。
```

若已有提交更新了版本，保留本 PR 的目标值。首次更新时在工作分支选择 `patch`、`minor`、`major` 之一，历史元数据落后于标签时直接指定算出的 `X.Y.Z`。以下以修订号为例。

```powershell
npm version patch --no-git-tag-version --ignore-scripts
if ($LASTEXITCODE -ne 0) { throw '版本写入失败' }
# 仅更新包和锁文件中的版本，避免合并之前创建分支标签或额外提交。
python -X utf8 -I tools/check_version.py --base "origin/$base"
if ($LASTEXITCODE -ne 0) { throw '版本无效，请核对基线或标签冲突' }
# 检查一次递增、版本冲突与锁文件。通过后把两个文件随变更一起提交。
```

PR 检查针对目标提交和已合入的正式标签运行。并行 PR 占用同一版本时，同步默认分支后重新选择版本、验证和自审。合并前确认目标未前移。按[发布流程](docs/git-cliff.md#发布流程)创建标签并核对 Release。已经发布的标签不得移动、覆盖或重复使用。回滚代码也要通过新 PR 递增版本。

## 独立产品版本

下游自行管理产品发布时设置 `release.version_docs = false`，保留产品自身的包版本和标签。此设置只关闭模板版本检查，不会停用现有的 `v*` 发布工作流。产品另有发布渠道时应同时调整或移除该工作流。产品可按自己的规则使用预发布版本和构建信息，例如 `1.2.0-rc.1` 和 `1.2.0+build.42`。文档管理模式只发布正式版。
