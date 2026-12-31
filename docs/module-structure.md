# 项目目录结构

本文由项目维护。新增目录或工具时更新目录树和职责说明。当前仓库交付规范及配套工具，下游按实际代码和模块边界补充本页。

```text
.
├── AGENTS.md
├── CONTRIBUTING.md
├── README.md
├── VERSIONING.md
├── .codex/
│   ├── config.toml
│   └── agents/
├── .github/
│   ├── ISSUE_TEMPLATE/
│   ├── pull_request_template.md
│   └── workflows/
├── docs/
│   ├── template.md
│   ├── template-sync.md
│   ├── agent-github.md
│   ├── agent-template-sync.md
│   ├── agent-update-checks.md
│   ├── agent-workflow.md
│   ├── diagrams/
│   ├── adr.md
│   ├── adr/
│   │   └── NNNN-kebab-case-title.md
│   ├── branching-guidelines.md
│   ├── commit-and-pr-examples.md
│   ├── changelog-template.md
│   ├── git-cliff.md
│   ├── stacks/
│   │   └── <模块>/README.md
│   ├── architecture.md
│   ├── module-structure.md
│   ├── technology-stack.md
│   ├── testing-guidelines.md
│   └── project/
│       ├── settings.toml
│       ├── agent-rules.md
│       ├── coding-rules.md
│       └── testing.md
├── tools/
│   ├── check_agents.py
│   ├── check_issue.py
│   ├── check_pr.py
│   ├── check_stack.py
│   ├── check_version.py
│   ├── sync_template.py
│   ├── sync_pr.py
│   ├── sync_notify.py
│   ├── sync_identity.py
│   ├── sync_github.py
│   ├── sync_source.py
│   ├── sync_merge.py
│   └── sync_workspace.py
└── test/tools/
    ├── test_check_*.py
    └── test_sync_*.py
```

## 入口与职责

| 路径 | 用途 |
| --- | --- |
| `README.md`、`AGENTS.md`、`CONTRIBUTING.md` | 项目介绍、Agent 任务入口与贡献流程 |
| `VERSIONING.md`、`cliff.toml` | 文档版本、标签和发布说明分组 |
| `.nvmrc`、`package.json`、`package-lock.json` | 工具环境、版本元数据、提交检查依赖及命令 |
| `.husky/commit-msg`、`commitlint.config.mjs` | 本地提交钩子与标题规范 |
| `.clang-format`、`.clang-tidy`、`Doxyfile` | 可选的格式、静态分析和 API 文档配置 |
| `.github/` | Issue 和 PR 模板、协作检查、提交检查、发布和可选技术栈工作流 |
| `.codex/` | 并发、角色注册、模型选择和操作边界，见[多 Agent 工作流](agent-workflow.md) |
| `docs/` | 通用协作规则、状态图、ADR 规范与项目记录。文件归属见[分层说明](template.md) |
| `docs/stacks/` | 每个可选模块从自己的 `README.md` 进入，启用情况见[项目设置](project/settings.toml) |
| `docs/project/` | 项目自有设置、任务边界、编码和测试补充 |
| `tools/check_agents.py` | 离线检查角色、ADR、文档链接和状态机 |
| `tools/check_issue.py`、`tools/check_pr.py` | 建单前检查标题，合并前通过 `gh` 核实 PR 状态 |
| `tools/check_stack.py`、`tools/check_version.py` | 核对项目入口、技术栈、版本递增和发布标签。`--context` 按启用项列出模块入口 |
| `tools/sync_notify.py` | [定时或手动检查](agent-update-checks.md)已发布的模板变化，在下游创建或复用同步 Issue |
| `tools/sync_template.py` | [接入、检查、预览和更新](template-sync.md)命令入口，核实锁和项目必填信息，生成同步计划 |
| `tools/sync_pr.py`、`tools/sync_identity.py`、`tools/sync_github.py` | [下游同步交付](agent-template-sync.md)入口、仓库身份核对与 GitHub 操作，复用本地计划和 PR 合并检查 |
| `tools/sync_source.py`、`tools/sync_merge.py`、`tools/sync_workspace.py` | 分别读取模板标签与文件对象、合并单个文件、复核并写入下游工作区 |
| `test/tools/` | 各工具的离线回归测试，文件名与被测脚本对应 |

生成的 `docs/api/` 和本地依赖不提交。项目自己的运行时代码及测试路径由[架构说明](architecture.md)和[测试入口](testing-guidelines.md)共同约定。
