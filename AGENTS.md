# Agent 工作规则

## 任务入口与协作

- 修改代码、文档、配置或构建前必须关联 GitHub Issue。只读调查可直接开始。新建 Issue 时，协调者按[建单步骤](docs/agent-github.md#关联或新建-issue)查重，用 `tools/check_issue.py` 校验[标题](CONTRIBUTING.md#提交-issue)，通过后用 `gh` 提交并核实。已有 Issue 以正文和验收条件为准。
- 一个 Issue、工作分支和 Pull Request 只处理一个目标。新任务按[分支规范](docs/branching-guidelines.md)从最新默认分支建分支，续做时核对并沿用对应分支。
- 主 Agent 负责范围、决策、汇总和 GitHub 操作。需要并行探索、隔离实现或独立验证与审查时，按[多 Agent 工作流](docs/agent-workflow.md)调用 `.codex/agents/` 中的角色。简单任务可单路完成。
- 默认向新上下文只发任务卡。每个文件同时只有一个写入者，汇合后统一验证。子 Agent 不再分派，不暂存、提交、切换分支或改变远端状态。
- 收到下游模板同步请求时，协调者按[下游同步指南](docs/agent-template-sync.md)核对可信模板副本、独立的下游目录、`OWNER/REPO` 和模板本地正式标签。先基于下游最新默认分支复算差异，缺项、冲突或无适用更新时不建单、不写远端。仅要求[本地操作](docs/template-sync.md)时保持离线。

## 架构与测试

- 重大架构、跨模块、公共 API/ABI、协议、数据格式、依赖方向和关键技术取舍，由协调者先按 [ADR 规范](docs/adr.md) 在 `docs/adr/` 新建独立的 `Proposed` 记录。途中发现新决策时同样执行，按评审结果更新状态。
- 先核对[项目任务边界](docs/project/agent-rules.md)。技术任务按[项目设置](docs/project/settings.toml)和[实际技术栈](docs/technology-stack.md)运行 `python -X utf8 -I tools/check_stack.py --context`，从输出中选读相关模块入口、[编码约定](docs/project/coding-rules.md)与[测试入口](docs/testing-guidelines.md)。只向子 Agent 传递本次任务需要的规则。
- 按[分层说明](docs/template.md)保留项目记录和本地补充。启用文档版本管理时每个 PR 按[版本规范](VERSIONING.md)递增一次，合并后由协调者核验合并提交、发布标签和 Release。
- 代码和文档遵循 `CONTRIBUTING.md` 与适用的 `docs/` 规范。范围外缺陷保留证据，交协调者另建 Bug Issue 和分支，不混入本次改动。

## GitHub 与完成条件

- 解决 Issue 的开发任务默认由协调者按 [GitHub 操作手册](docs/agent-github.md)完成提交、推送、创建 PR、自审、合并与核验。用户明确限定仅本地、仅测试分支或仅提交 PR 时，按指定范围停止。禁止直推默认分支、强推或改写共享历史。
- 每组逻辑变更检查范围、运行适用验证及 `git diff --check`，用中文描述按 Conventional Commits 提交。推送并核实远端 SHA 后，使用 `gh pr create` 非交互提交 PR，已有 PR 则复用。不得停在创建表单等待用户提交。用 `gh pr view` 确认 PR 编号、URL 和 SHA 后继续。
- 协调者自审最新提交并用 `gh pr review --comment` 记录结论。自审和 CI 通过、讨论已解决且 PR 无 `人工审核` 标签时，直接 Squash 合并。该标签仅由人手动添加或移除。带标签时 Agent 不合并、不排队，等待人合并或移除标签后重新检查。合并后核实 GitHub 已自动删除远端工作分支。
- 验证报告必须包含实际执行的命令和结果。网络、权限、CI 或模型可用性导致失败时，记录具体阻塞和下一步状态。
