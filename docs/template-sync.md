# 已有项目的本地接入与更新

适用于已经复制过部分或全部模板、希望保留自己修改的项目。下游与模板无需共同的 Git 历史。命令使用 Python 3.11 或更高版本和 Git，只读本地模板标签，不联网、不切换分支、不提交、不操作远端 PR。

需要协调者在 GitHub 上创建或复用下游 Issue、工作分支和 PR 时，使用[下游同步指南](agent-template-sync.md)。两种入口共用同一套三方比较规则。

[定时提醒与可复用 CI](agent-update-checks.md)均为可选项，工作流由下游单独维护。停用它们后，本页命令仍可使用。

## 先确认两个目录

准备可信的模板完整副本和独立的下游项目。以下 PowerShell 示例从模板根目录运行，请把项目路径、目标标签替换为实际值。先在下游按本项目的要求建立工作分支，提交或备份未保存的定制，包括未跟踪文件。两个目录不要互相包含。

```powershell
$source = (Get-Location).Path
$project = (Resolve-Path 'E:\Projects\MyApp').Path
$tool = Join-Path $source 'tools/sync_template.py'
$target = 'v2.3.0'
git -C $source tag --list 'v*' --sort=-version:refname
git -C $project status --short --branch
# 核对模板的本地发布标签和下游工作分支，避免用错目录或更新到未审查的版本。
```

先按[文件归属和迁移表](template.md)选定模块。在下游 `docs/project/settings.toml` 保留已有配置。旧项目缺少此文件时，先加入以下最小选择。只用协作规则时把 `enabled` 设为 `[]`。先选择模块才能在接入时识别旧版路径中的定制。

```toml
[stacks]
enabled = ["cpp", "qt"]
```

## 首次接入

```powershell
python -X utf8 -I $tool adopt --source $source --project $project
# 比较各正式标签与下游文件。来源明确时只新增 .hub-template.lock.json，保留所有现有文件。
```

匹配时忽略 UTF-8 文本的 CRLF 与 LF 差异。至少两份文件一致，且只有一个标签能解释所有匹配路径时才自动接入。匹配太少、多个版本并列或证据互相矛盾时，命令只列出候选和差异，返回非零。先核对历史提交、原模板备份和发布记录。确认当时使用的标签后，才用以下命令替代自动识别。

```powershell
python -X utf8 -I $tool adopt --source $source --project $project --version v1.1.0
# 明确指定最初复制的版本作为三方比较基线。这个示例仅适用于已确认来自 v1.1.0 的项目。
```

已有锁时跳过接入。格式 `1` 的锁用 `source` 记录 Git 根提交标识，换电脑后可使用同一历史的另一份完整副本。`version` 和 `commit` 记录标签与提交，`stacks` 记录启用项，`files` 记录受管路径和原模板的 Git 文件对象 ID。锁里不存本机路径、凭据或定制正文。首次接入后将已核对的设置和锁保存到下游版本库，作为更新前的恢复点。

## 检查和预览

```powershell
python -X utf8 -I $tool check --source $source --project $project --version $target
# 列出计划变更、保留的差异、缺项和冲突，先确定升级范围。
python -X utf8 -I $tool preview --source $source --project $project --version $target
# 查看拟写入的逐行差异。冲突项展示本地和目标的差异，帮助定位需要手动处理的内容。
```

两条命令均不写入工作区。省略 `--version` 时选择本地数字版本最高的 `vX.Y.Z` 正式标签，忽略预发布标签。目标须包含已锁定提交的历史。建议预览和更新明确指定同一个目标。命令成功返回 `0`，有冲突、缺项、无效基线或执行错误返回非零。`无需更新` 表示文件和锁均不需要改动。

| 情况 | 工具行为与处理方式 |
| --- | --- |
| 模板和本地修改了不同段落 | 用 `git merge-file` 三方合并 UTF-8 文本，保留本地行尾。预览后仍须审查语义 |
| 模板新增、删除或改名 | 新增遇到不同内容的同名文件时停止。删除遇到本地修改时停止。Git 识别的改名会携带定制，目标已存在时停止。改写过大的文件可能表现为删除和新增 |
| 本地已删除文件 | 上游未改时保留删除。上游更新或改名时报告冲突，先决定是否恢复该文件 |
| 同一段落冲突或二进制双方变更 | 整批停止。先备份定制，把项目规则迁至 `docs/project/`，或将冲突文件还原到已核实的基线后重试，再把保留的改动合回并验证 |
| 缺少项目必填信息 | 按提示补充目标版本的设置、项目文档和启用模块入口。C++ 项目按实际版本填写两列技术栈表并核对 `.clang-format`。工具不写项目事实 |
| 切换模块 | 新启用模块按新增处理，已有不同内容时先整理定制。停用模块从锁中移除，磁盘上原有文件保留，由项目决定是否清理 |
| 标签移动、来源或文件基线不符 | 停止并核查原始标签与历史副本。不要编辑锁来跳过冲突或重新指定已发布的标签 |

自动同步只处理[模板维护的路径](template.md#谁维护哪些内容)和通用入口，限 Git 模式 `100644` 的普通文件。`docs/adr/`、项目实际架构、技术栈、测试入口、项目补充、产品版本、`.github/` 和 `.codex/` 由项目保留。项目需要另行核实指令、工作流、权限、依赖和本地链接。模板工具不会执行目标标签中的代码。预览可能包含本地内容，分享前应检查敏感信息。

## 更新、验证与回滚

```powershell
python -X utf8 -I $tool update --source $source --project $project --version $target
if ($LASTEXITCODE -ne 0) { throw '先检查缺项、冲突或恢复提示' }
# 重新计算计划并复核工作区，文件写完后更新锁，避免完成前推进版本。

git -C $project status --short
git -C $project diff --check
python -X utf8 -I $tool check --source $source --project $project --version $target
# 核对新增、改名和删除，检查空白错误及重复更新结果。另行审查 status 中未跟踪的文件。
```

按项目的验证要求运行检查。使用完整协作工具的项目还要在下游执行[离线验证](agent-workflow.md#本地验证)。下游维护自己的产品版本时，按[独立产品版本](../VERSIONING.md#独立产品版本)调整发布工作流。将审查通过的新增、修改、删除和 `.hub-template.lock.json` 放在同一个下游提交里，避免混入其他工作。

写入出错时工具会尝试按相反顺序恢复原文件。多文件操作无法保证断电或进程被强制终止时全部恢复。遇到中断，先比对更新前的提交或备份，逐项恢复本次涉及的文件及锁，再重新预览。已经提交的更新，在干净的工作分支上按下游规则撤销整次同步。

```powershell
git -C $project log -1 --oneline -- .hub-template.lock.json
# 定位并核实需要撤销的同步提交，确认其中没有无关修改。

$syncCommit = Read-Host '输入已核实的同步提交 SHA'
git -C $project revert --no-edit $syncCommit
# 用新提交同时恢复受管文件和版本锁，保留共享历史。发生冲突时按下游流程处理。
```
