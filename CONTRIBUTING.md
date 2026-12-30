# 贡献指南

## 提交 Issue

提交前先搜索相关讨论，选择[对应模板](.github/ISSUE_TEMPLATE/)，在正文写清目标、范围和验收条件。人工提交时可自由调整标题，已有 Issue 保留原标题。Agent 新建 Issue 必须按[操作手册](docs/agent-github.md#关联或新建-issue)校验后提交。CI 离线测试模板和校验工具，不检查真实 Issue 的标题。

标题使用 `type(scope): 描述` 或 `type: 描述`。类型用下表的小写英文，英文冒号后留一个空格。描述用一行说清问题或目标，首尾不留空白。Agent 优先填写受影响的模块名 `scope`，其中不含空白和括号。范围不明确时省略整对括号。

| Issue 类型 | 任务意图 | 默认分支前缀 | 常见 Commit / PR 类型 |
| --- | --- | --- | --- |
| `bug` | 报告缺陷 | `fix/` | `fix` |
| `feat` | 提出功能 | `feat/` | `feat` |
| `docs` | 更新文档 | `docs/` | `docs` |
| `refactor` | 重构代码 | `refactor/` | `refactor` |
| `perf` | 优化性能 | `perf/` | `perf` |
| `test` | 补充或修正测试 | `test/` | `test` |
| `build` | 调整构建或依赖 | `build/` | `build` |
| `ci` | 调整持续集成 | `ci/` | `ci` |
| `chore` | 其他工程维护 | `chore/` | `chore` |
| `research` | 调研技术问题 | 按产物决定 | `docs`，仅交付结论时无需提交 |
| `design` | 评估设计方案 | 按产物决定 | `docs`、`feat` 或 `refactor` |

Issue 记录提出任务时的意图，分支按预计改动命名，Commit 和 PR 按实际改动选择类型。例如 `bug(export): 导出遗漏最后一笔订单` 修复后可提交 `fix(export): 补全导出的最后一笔订单`。`research: 比较两种导出格式` 可以只交付调研结论。`bug`、`research` 和 `design` 仅用于 Issue，不加入 Commitlint 类型。

标签用于管理优先级、阻塞等状态。协调者按仓库已有标签补充分类，提交者无需重复填写类型。`人工审核` 由人按需添加到 PR。

### 正文要点

- 报告缺陷时说明实际现象，并附上版本和复现步骤。
- 提出功能建议时说明遇到的问题和期望的变化。
- 安排工程任务时写明目标和完成标准。
- 调研时列出待核实的问题、来源范围和预期交付物。
- 疑似安全漏洞请私下联系维护者。
- 涉及重大架构变更、跨模块影响、公共接口或关键技术取舍时，先阅读[架构决策记录规范](docs/adr.md)。

## Commit 和 PR 规范

本仓库采用 [Conventional Commits 1.0.0](https://www.conventionalcommits.org/zh-hans/v1.0.0/)。Commit 和 PR 标题均使用以下格式：

原文：

```swift
<type>[optional scope]: <description>

[optional body]

[optional footer(s)]
```

译文：

```text
<类型>[可选 范围]: <描述>

[可选 正文]

[可选 脚注]
```

类型使用小写英文，范围表示受影响的模块，可以省略。描述应说明具体变化，正文用于补充背景和实现细节，脚注用于记录关联议题或破坏性变更。

Commit 格式由 [commitlint 官方 Conventional 配置](https://github.com/conventional-changelog/commitlint/tree/master/%40commitlint/config-conventional)校验。保证提交记录可以直接用于 Conventional Changelog。

提交类型、冒号后的空格、标题非空、标题长度、正文和脚注空行等规则均采用官方预设。新提交必须使用 `type: description` 格式。

| 改动类型 | 示例 |
| --- | --- |
| 新增功能 | `feat(export): 支持按日期导出订单` |
| 修复问题 | `fix(export): 修复导出时遗漏订单的问题` |

更多提交类型、Commit 和 PR 示例见 [Commit 与 PR 案例](docs/commit-and-pr-examples.md)。

破坏兼容性时，在类型后或 scope 后加 `!`，并在提交信息中使用 `BREAKING CHANGE:` 说明迁移办法：

```text
feat(api)!: 将导出接口改为异步任务

BREAKING CHANGE: 导出请求现在返回任务 ID。
```

如果提交用于撤销之前的提交，应以 `revert: ` 开头，后面接被撤销提交的标题。正文应写明 `This reverts commit <hash>.`，其中 `<hash>` 是被撤销提交的 SHA。

## 提交 PR

PR 标题概括整组改动的最终结果，类型按主要目的确定，并由 commitlint 工作流自动检查。一个 PR 解决一个问题。较大功能、公共接口或数据结构变更、新增重要依赖，请先通过 Issue 确认范围。

按 [PR 模板](.github/pull_request_template.md)说明变更动机、最终行为和验证结果。仅引用 Issue 时填写 `#<议题编号>`。完整解决时使用 `Fixes #<议题编号>` 或 `Closes #<议题编号>`，PR 合并到默认分支后，GitHub 会自动关闭对应 Issue。

Agent 解决 Issue 时默认按[操作手册](docs/agent-github.md)用 `gh` 直接提交或复用 PR，核实远端后继续自审和合并。用户明确限定交付范围时按其要求执行。自审最新提交只能选择 **Comment**，不得选择 **Approve**。CI 通过、无阻塞讨论、满足仓库保护规则且 PR 没有 `人工审核` 标签时，直接使用 **Squash and merge** 合并。

只有人可以手动添加或移除 GitHub PR 标签 `人工审核`。带此标签时，Agent 不合并、不启用自动合并、不加入合并队列，也不移除标签。等待人工合并，或在人工移除标签后重新核对最新提交和全部合并条件。

## 版本号规范

版本号规则见 [版本控制规范](VERSIONING.md)，变更记录生成和发布流程见 [git-cliff 变更记录](docs/git-cliff.md)。

## 分支规范

禁止直接向 `main` 推送。所有修改都应在符合命名规范的工作分支中完成，通过 Pull Request 并使用 Squash and merge 合并。完整流程见 [分支规范](docs/branching-guidelines.md)。

## 架构决策记录

重大架构变更、公共 API/ABI、协议、数据格式和关键技术取舍必须先按 [ADR 规范](docs/adr.md) 在 `docs/adr/` 新建独立的 `Proposed` 记录。实施中遇到新的架构级选择时，先补充提案。按评审结果更新状态，关联 Issue 和 PR，并在 PR 正文列出状态变化与验证结果。

## 编码规范

本地检查最近一次 Commit：

```powershell
nvm on
nvm use 22
# 启用 Node.js 22，统一提交检查的运行环境。
npm ci
# 按锁文件安装依赖并启用提交钩子，确保本地检查使用仓库指定的版本。
npm run lint:commit
# 检查最近一次提交，尽早发现提交信息格式问题。
```

首次克隆或删除 `node_modules` 后先运行 `npm ci`。`@commitlint/cli` 检查提交信息，`@commitlint/config-conventional` 提供校验规则，`husky` 通过 `prepare` 脚本启用 Git 钩子。VS Code、命令行和其他 Git 客户端共用 `.husky/commit-msg`，无需单独配置。钩子使用 `npx --no`，缺少本地依赖时不会联网安装，提交信息不符合规则时会拒绝提交。

完整的 Commit 和 PR 案例见 [Commit 与 PR 案例](docs/commit-and-pr-examples.md)。

提交 C++ 或 Qt 代码前，按 [C/C++ Linter 说明](docs/cpp-linter.md) 完成本地格式检查和 clang-tidy 检查。

C++ 编码规范见 [C++ 编码规范](docs/cpp-coding-guidelines.md)。

公共 C++ 头文件 API 设计见 [C++ API 设计规范](docs/cpp-api-design-guidelines.md)。

Qt 公共 API 设计见 [Qt API 设计规范](docs/qt-api-design-guidelines.md)。

C++ 注释规范见 [C++ 注释规范](docs/cpp-doxygen-introduction.md)。

生成 API 文档见 [Doxygen 文档生成说明](docs/doxygen.md)。

项目分层、依赖方向和模块边界见 [Qt 项目架构规范](docs/architecture.md)。

语言、Qt、CMake 和第三方库基线见 [技术栈规范](docs/technology-stack.md)。

CMake 构建文件编写见 [CMake 编码规范](docs/cmake-guidelines.md)。

Qt 编码规范见 [Qt 编码规范](docs/qt-coding-guidelines.md)。

Qt 注释规范见 [Qt 注释规范](docs/qt-doxygen-guidelines.md)。
