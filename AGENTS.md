# Agent 工作规则

## 任务入口与协作

- 所有代码、文档、配置和构建修改都必须关联 GitHub Issue。没有现成 Issue 时，先按 `.github/ISSUE_TEMPLATE/` 创建可验收的 Issue。
- 一个 Issue、工作分支和 Pull Request 只处理一个相互关联的目标。开始修改前，从最新 `main` 创建符合 `docs/branching-guidelines.md` 的工作分支。
- 涉及多个独立工作流、需要并行探索或独立审查时，按需调用 `.codex/agents/` 中的角色，并遵循 [多 Agent 工作流](docs/agent-workflow.md)。简单且紧密耦合的任务由主 Agent 连续完成。
- 主 Agent 始终负责需求范围、Issue/分支状态、任务拆分、结果汇总和 GitHub 生命周期。并行修改前划分文件所有权，交汇后再统一验证。

## 架构与测试

- 重大架构、跨模块、公共 API/ABI、协议、数据格式、依赖方向和关键技术取舍，由协调者先按 [ADR 规范](docs/adr.md) 在 `docs/adr/` 新建独立的 `Proposed` 记录。途中发现新决策时同样执行，按评审结果更新状态。
- 测试相关改动必须遵循 [测试规范](docs/testing-guidelines.md)。只在测试任务或变更需要验证时加载该文档。
- 代码和文档遵循 `CONTRIBUTING.md` 与对应的 `docs/` 规范。修改范围外发现缺陷时，记录证据并建立独立 Bug Issue。

## GitHub 与完成条件

- 遵循分支规范、PR 模板、Conventional Commits 和 Squash and merge 要求。推送、创建 PR、评论、合并或删除分支前，确认用户对该项远端操作的授权。
- 用户要求本地部署或测试时，在本地检查完成后交付分支和结果。创建 Issue 或测试分支本身不表示已授权创建 PR 或合并。
- 验证报告必须包含实际执行的命令和结果。网络、权限、CI 或模型可用性导致失败时，记录具体阻塞和下一步状态。
