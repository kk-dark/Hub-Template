# Hub-Template

这套模板提供 GitHub 协作流程、按需调用的 Agent 和可选技术栈规范。已有项目先核对[文件归属](docs/template.md)，再按[本地接入与更新](docs/template-sync.md)识别历史版本、预览差异和合并定制。新项目先填写[技术栈](docs/technology-stack.md)和[项目设置](docs/project/settings.toml)。

也可以用一句话请协调者[同步下游项目并交付 PR](docs/agent-template-sync.md)。将示例中的两个路径、仓库名和本地正式标签换成实际值。

> 请用可信模板副本 `E:\Templates\Hub-Template` 的 `v2.3.0` 更新下游 `E:\Projects\MyApp`（`team/MyApp`），保留项目定制，按下游规则验证、提交 PR 并在满足条件后合并。

只需在本地操作时，`adopt`、`check`、`preview` 和 `update` 均不联网。

多个项目可以分别选用[更新提醒和可复用 CI](docs/agent-update-checks.md)。定时提醒默认关闭，可先在 Actions 手动预览。有适用更新才在下游建单，已有同版本任务时复用。

整套文档按 `vX.Y.Z` 发布。当前源码版本见 [package.json](package.json) 的 `version`，稳定版以 Git 标签和 GitHub Releases 为准。下游项目可[独立管理产品版本](VERSIONING.md#独立产品版本)。

## 文档入口

- [贡献指南](CONTRIBUTING.md)
  Issue、Commit、PR 和代码规范的入口说明。
- [Codex 多 Agent 工作流](docs/agent-workflow.md)
  按任务选择角色，查看交接卡、三张状态图和本地委派测试。
- [协调者的 GitHub 操作手册](docs/agent-github.md)
  从 Issue 到分支、提交、PR、审核与合并的操作清单。
- [版本控制规范](VERSIONING.md)
  版本号、版本发布和变更说明规则。
- [分支规范](docs/branching-guidelines.md)
  分支创建、命名、Pull Request 合并和分支删除规则。
- [架构决策记录规范](docs/adr.md)
- [目录结构](docs/module-structure.md)
  仓库目录和文件职责说明。

## 项目与开发规范

- [项目架构](docs/architecture.md)、[目录结构](docs/module-structure.md)、[验证方式](docs/testing-guidelines.md)
- [项目任务边界](docs/project/agent-rules.md)、[编码约定](docs/project/coding-rules.md)
- [发布说明模板](docs/changelog-template.md)、[git-cliff 变更记录](docs/git-cliff.md)

按项目设置只读取启用模块的 `docs/stacks/<模块>/README.md`。模板附带 `cpp`、`qt`、`cmake`、`python`，可从[维护与迁移说明](docs/template.md)查看选用条件。实际版本、架构和依赖由项目维护。

## 协作案例

- [Commit 与 PR 案例](docs/commit-and-pr-examples.md)

提交前按[贡献指南](CONTRIBUTING.md#编码规范)配置提交检查并运行[离线验证](docs/agent-workflow.md#本地验证)。每个 PR 的版本选择和发布步骤见[版本控制规范](VERSIONING.md)。
