# Agent 工作规则

## 任务入口与协作

- 修改代码、文档、配置或构建前必须关联 GitHub Issue。缺少 Issue 时，协调者先按 `.github/ISSUE_TEMPLATE/` 建立可验收的任务。只读调查可直接开始。
- 一个 Issue、工作分支和 Pull Request 只处理一个目标。新任务从最新 `main` 按[分支规范](docs/branching-guidelines.md)建分支，续做时核对并沿用对应分支。
- 主 Agent 负责范围、决策、汇总和 GitHub 操作。需要并行探索、隔离实现或独立验证与审查时，按[多 Agent 工作流](docs/agent-workflow.md)调用 `.codex/agents/` 中的角色。简单任务可单路完成。
- 默认向新上下文只发任务卡。每个文件同时只有一个写入者，汇合后统一验证。子 Agent 不再分派，不暂存、提交、切换分支或改变远端状态。

## 架构与测试

- 重大架构、跨模块、公共 API/ABI、协议、数据格式、依赖方向和关键技术取舍，由协调者先按 [ADR 规范](docs/adr.md) 在 `docs/adr/` 新建独立的 `Proposed` 记录。途中发现新决策时同样执行，按评审结果更新状态。
- C++/Qt 测试、替身、测试构建及文档必须遵循[测试规范](docs/testing-guidelines.md)，修改前和评审时逐项核对清单。
- 代码和文档遵循 `CONTRIBUTING.md` 与适用的 `docs/` 规范。范围外缺陷保留证据，交协调者另建 Bug Issue 和分支，不混入本次改动。

## GitHub 与完成条件

- 协调者在管理 Issue、分支、提交和 PR 前按需读取 [GitHub 操作手册](docs/agent-github.md)。每组逻辑变更检查范围、运行适用验证及 `git diff --check`，用中文描述按 Conventional Commits 提交，按授权推送并核实远端 SHA。
- 遵循用户已给的操作范围。仅本地任务交付本地结果，测试分支授权不含建 PR 或合并。禁止直推 `main`、强推或改写共享历史。
- 在授权范围内，协调者对最新提交自审通过并留下 Comment，必要 CI 通过、讨论已解决且 PR 无 `人工审核` 标签时，直接 Squash 合并。该标签仅由人手动添加或移除。带标签时 Agent 不合并、不排队，等待人合并或移除标签后重新检查。合并后核实 GitHub 已自动删除远端工作分支。
- 验证报告必须包含实际执行的命令和结果。网络、权限、CI 或模型可用性导致失败时，记录具体阻塞和下一步状态。
