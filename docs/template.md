# 模板文档的维护与迁移

使用模板时先区分哪些规则由大家共用，哪些选择只有项目自己能决定。一个文件只交给一方维护。下游保留自己的文件，在独立文件里补充规则。已有项目可按[本地接入与更新](template-sync.md)锁定历史版本并预览三方差异，也可按下表手工核对。

## 谁维护哪些内容

| 内容 | 维护方 | 更新时的处理 |
| --- | --- | --- |
| `docs/` 下的 `agent-*.md`、`branching-guidelines.md`、`adr.md`、`diagrams/`、`template.md`、`template-sync.md`、提交和发布指南，以及 `tools/` 和 `test/tools/` | 模板 | 比较版本差异，连同配套检查更新 |
| `.hub-template.lock.json` | 下游项目的同步工具 | 首次接入时生成。后续更新与受管文件一起审查、提交和回滚 |
| `docs/stacks/<模块>/` | 模板 | 仅选取已启用模块及其依赖。范例供参考，不作为项目事实 |
| `AGENTS.md`、`CONTRIBUTING.md`、`VERSIONING.md` | 模板提供公共入口 | 新项目可直接采用。在已有入口中保留本地规则，迁到项目扩展后再对齐公共入口 |
| 根 `README.md` 和 `docs/` 下的 `technology-stack.md`、`architecture.md`、`module-structure.md`、`testing-guidelines.md`、`project/`、`adr/` | 项目 | 初始化后自己维护。新增必填项单独补充，保留原文、决策编号和引用 |
| 业务代码、产品测试、产品版本、依赖、构建和部署配置 | 项目 | 不从模板引入历史、编号、版本或业务决策 |
| `.codex/`、`.github/`、`.clang-*`、`Doxyfile`、`cliff.toml`、提交钩子 | 项目 | 按下表核对行为差异，保留模型、分支、权限、版本和平台等选择。`check_stack.py` 要求启用项均有入口。 |

`docs/adr.md` 规定记录格式，`docs/adr/` 属于当前项目。新项目初始化时排除仅属于模板的历史 ADR，需查阅时回到对应模板标签。项目还没有决策时可以不建目录，首个编号为 `0001`。已有项目保留全部本地记录和关联，按现有序号续写。模板仓库本身也保留自己的 ADR。

## 接入与补充

1. 从模板创建的仓库先改项目简介。核对复制的 ADR，项目从自己的决策开始编号。已有项目保留原有 ADR、Issue 和 PR 关联。确认原模板版本，用工作分支比较差异。基线不明时逐文件核对归属，尤其不要按文件名覆盖本地内容。
2. 编辑 [项目设置](project/settings.toml)。`stacks.enabled` 列出启用目录，`qt` 依赖 `cpp`，`cmake` 可独立使用。只需要公共协作时设为 `[]`，自有技术约定写在项目文件里。新模块使用小写英文目录名并提供 `README.md`。移除未选目录前清理项目中的相关链接和专用工作流。
3. 在[技术栈](technology-stack.md)记录实际版本、工具、支持平台和依赖来源。启用 `cpp` 时保留两列表格中的 `| C++ | C++20 |` 形式，数值按项目填写，同时调整 `.clang-format` 的 `Standard` 和真实构建选项。CI 用相同版本做静态分析。Qt、编译器、构建和平台兼容性仍需项目构建验证。
4. 填好[架构](architecture.md)、[目录](module-structure.md)和[测试入口](testing-guidelines.md)。把额外限制分别写入[任务边界](project/agent-rules.md)、[编码约定](project/coding-rules.md)和[验证方式](project/testing.md)。通用规则明确允许配置的选项以项目设置为准。项目补充不能放宽授权、审查或分支保护要求。冲突时报告具体条款并先解决，重大取舍按 [ADR 规范](adr.md)记录。
5. 对照 GitHub 实际设置核实目标分支、自动删除、合并策略、标签和必要检查。下游独立管理产品版本时将 `release.version_docs` 设为 `false`，按[发布策略](../VERSIONING.md#独立产品版本)处理 `.github/workflows/changelog.yml`。Doxygen Pages 默认关闭。要部署时启用 `cpp`、设 `release.doxygen_pages = true`，并核实 Pages 环境和权限。

在 `.codex/config.toml` 中启用 Agent、设置并发上限并注册角色。模型与推理强度按账号和运行时选择。新仓库需要独立核实 Issue、PR、标签、分支基线和产品事实。

### 示例

| 项目 | `stacks.enabled` | 项目补充 |
| --- | --- | --- |
| 桌面应用 | `["cpp", "qt", "cmake"]` | 技术栈记录 C++20、Qt 6 和实际 CMake 版本，格式配置为 `c++20`。在测试扩展中写清界面测试命令 |
| Python 服务 | `["python"]` | 从 `docs/stacks/python/README.md` 进入，按项目记录解释器、依赖和测试命令。可运行该模块的 `example.md` 示例。仅运行协作检查工具无需启用此模块 |
| 只采用协作规则的服务 | `[]` | 技术栈记录服务语言及运行时，测试扩展写本项目的命令。移除 C++ Linter、Doxygen 工作流和不需要的工具文件 |

首次从整仓模板创建项目时，按上表移除不需要的模块和专用配置。后续三方同步只分发启用的模块，停用不会自动删除本地文件。用[角色入口清单](agent-workflow.md#上下文分层)核对实际选择。

已有项目新增模块时，在下游工作分支用原设置[建立或核对模板锁](template-sync.md#首次接入)。再修改 `stacks.enabled`，从含该模块的正式版本在本地执行 `preview` 和 `update`。将设置、模块文件和锁放入同一 PR，避免检查遇到已启用却缺少入口的模块。合并后提醒按新设置运行。

## 升级时一起检查

| 变更 | 配套文件和验证 |
| --- | --- |
| 角色与交接 | `.codex/`、`AGENTS.md`、`docs/agent-workflow.md`、`docs/diagrams/` 和 `tools/check_agents.py`。角色注册要匹配，图和交接表要一致 |
| Issue 分类 | `.github/ISSUE_TEMPLATE/`、贡献指南、`tools/check_issue.py`、`test/tools/test_check_issue.py`。本地化模板时保留任务类型，核对本地标签 |
| 合并条件 | `github.base_branch`、`github.required_jobs`、GitHub 保护规则、工作流触发分支与任务名、`tools/check_pr.py` 和测试。不要仅为通过检查而移除必要任务 |
| 更新提醒与复用检查 | 按[调用指南](agent-update-checks.md)在下游单独审查工作流文件、固定提交、仓库变量和权限。更换 CI 时以实际 PR 检查名更新必需任务 |
| 技术栈 | `docs/stacks/`、项目技术栈、构建配置、`.clang-format`、检查与文档工作流。执行 `tools/check_stack.py` 和本项目测试 |
| 版本 | [版本控制规范](../VERSIONING.md)、版本元数据、`tools/check_version.py`、发布工作流。下游保留自己的发布历史 |

### 从旧版目录迁移

| 旧路径 | 新位置 |
| --- | --- |
| `docs/cpp-*.md`、`docs/doxygen.md` | `docs/stacks/cpp/`，保留文件名 |
| `docs/qt-*.md` | `docs/stacks/qt/`，保留文件名 |
| `docs/cmake-guidelines.md` | `docs/stacks/cmake/cmake-guidelines.md` |
| `docs/architecture.md` | 原位保留项目模块与依赖。旧模板的 Qt 分层示例移至 `docs/stacks/qt/architecture.md` |
| `docs/testing-guidelines.md` | 原位保留项目测试规则与命令。旧模板的 Qt 测试示例移至 `docs/stacks/qt/testing-guidelines.md` |
| `docs/technology-stack.md` | 原位保留技术与依赖事实。旧模板的 Qt 技术栈示例移至 `docs/stacks/qt/example.md` |
| `tools/check_pr.py` 的旧调用 | 传入 `--base-sha`，取值为[合并前核验版本用的目标提交](agent-github.md#合并和核验) |

迁移前确认工作区干净并保留原文件，在工作分支逐项合并差异。调整旧引用后执行[离线验证](agent-workflow.md#本地验证)。如果新规范要求补充平台或兼容性等信息，先从构建、依赖或 ADR 查证。没有可靠依据时明确写明待确认项及影响。升级失败时撤回本次变更，保留原有项目文件和已发布的标签。
