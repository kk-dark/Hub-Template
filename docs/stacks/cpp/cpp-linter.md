# C/C++ Linter

模板的 `cpp-linter/cpp-linter-action` 同时运行 clang-format 和 clang-tidy。前者检查排版一致性，后者执行静态分析。两者共用工作流指定的 LLVM 工具链，按[项目技术栈](../../technology-stack.md)声明的语言标准解析代码。

## 配置文件

| 文件 | 用途 |
| --- | --- |
| `docs/technology-stack.md` | 启用 `cpp` 时，用唯一的两列表格行 `\| C++ \| C++NN \|` 声明实际项目基线，`NN` 为两位数字。 |
| `.clang-format` | clang-format 的排版规则，供本地工具、编辑器和 CI 共用。 |
| `.clang-tidy` | clang-tidy 的检查集合，按低、中、高误报风险分类。空的 `tidy-checks` 让 CI 读取此文件。 |
| `.github/workflows/cpp-linter.yml` | GitHub Actions 中的 C/C++ Linter 入口。 |

更换标准时同步修改技术栈、构建配置和 `.clang-format` 中唯一的 `Standard: c++NN`。在仓库根目录检查两处声明是否一致。

```powershell
python tools/check_stack.py --cpp-standard
# 核对项目基线与格式配置，提前发现版本冲突并查看 CI 将采用的标准。
```

例如，项目声明 `| C++ | C++20 |` 时，`.clang-format` 应写 `Standard: c++20`。校验通过后，工作流把 `c++20` 转为 `-std=c++20` 传给 clang-tidy。未启用 `cpp` 时该命令不输出标准。编译器和构建选项仍需通过项目构建验证。

## clang-format

### 项目排版基线

模板的 `.clang-format` 以 LLVM 风格为基线。

| 配置 | 约定 |
| --- | --- |
| `BasedOnStyle: LLVM` | 使用 LLVM 风格作为默认值 |
| `Standard: c++NN` | 用项目声明的两位标准编号替换 `NN` |
| `IndentWidth: 4` | 使用四个空格缩进 |
| `AccessModifierOffset: -4` | `public:`、`private:`、`protected:`、`signals:` 和 `slots:` 相对类体左移四格 |
| `ColumnLimit: 120` | 单行目标宽度为 120 列 |
| `BreakBeforeBraces: Attach` | 左花括号与控制语句或声明保持同行 |
| `PointerAlignment: Right` | 指针星号靠近变量名，例如 `int *value` |
| `DerivePointerAlignment: false` | 不根据已有代码推断指针星号位置 |
| `SortIncludes: Never` | 不自动调整头文件顺序 |
| `AllowShortFunctionsOnASingleLine: Inline` | 仅允许类内联短函数保持单行 |
| `AllowShortIfStatementsOnASingleLine: Never` | `if` 语句体始终换行 |

`.clang-format` 中以 `#` 开头的 `BinPackArguments` 和 `BinPackParameters` 仍是注释，不参与格式化，当前继续使用 LLVM 默认值。

使用 Qt 时，按项目启用的 Qt 编码规范处理元对象宏和翻译宏。`moc_*.cpp`、`ui_*.h` 和 `qrc_*.cpp` 属于 Qt 自动生成文件，提交前不应手工修改。

### Windows 本地安装

使用 Windows Package Manager 安装 LLVM。需要指定版本时在安装命令中增加 `--version <版本号>`。

```powershell
winget install --id LLVM.LLVM --exact
# 安装 LLVM.LLVM，提供接下来用于排版检查和静态分析的 clang-format 与 clang-tidy。
```

如果安装程序未更新 `PATH`，可按实际安装目录为当前 PowerShell 会话补充路径。

```powershell
$env:Path = "C:\Program Files\LLVM\bin;$env:Path"
# 优先使用刚安装的 LLVM，避免后续检查调用其他版本。
```

在同一会话中验证安装结果。

```powershell
clang-format --version
clang-tidy --version
# 记录两项工具的版本，在检查代码前确认与 CI 的工具链一致。
```

若本地版本与 CI 不一致，应按工作流的 `version` 选择对应的 LLVM 版本，避免产生不同诊断。

### 本地格式检查

在仓库根目录执行：

```powershell
clang-format --dry-run --Werror --style=file path\to\file.cpp
# 只检查排版差异，先确定需要修改的文件。
```

自动修复单个文件：

```powershell
clang-format -i --style=file path\to\file.cpp
# 按项目规则原地格式化该文件，提交前复查差异。
```

`--style=file` 会从当前文件所在目录向上查找 `.clang-format`。提交前应对本次修改涉及的 C/C++ 文件逐个执行检查。

## clang-tidy

### 本地使用

`.clang-tidy` 是唯一的规则来源。检查规则前可先验证配置：

```shell
clang-tidy --version
clang-tidy --verify-config
# 先确认工具版本和规则有效，以免配置错误影响源码诊断。
```

使用编译数据库时，先为真实构建目标生成 `build/compile_commands.json`。

```shell
clang-tidy -p build path/to/file.cpp
# 使用该目标的包含目录、编译宏和编译参数检查指定源文件。
```

CI 从 `.clang-format` 的 `Standard: c++NN` 取值，核对项目声明后通过 `extra-args` 传入 `-std=c++NN`。缺少编译数据库时，仍需单独提供目标所需的头文件路径和预处理宏。

### 当前规则分级

`.clang-tidy` 当前启用的低风险规则包括核心静态分析、未使用 RAII 对象、`nullptr`、`override`、容器判空、无效的空指针删除判断和可简化布尔表达式。

当前启用的中风险规则包括移动后使用、`using` 类型别名、避免 C 风格转换、`make_unique`、`make_shared`、公共声明中的顶层 `const`、显式构造函数、多态类虚析构、匿名命名空间和头文件定义检查。涉及 Qt 父子对象所有权、隐式共享、生成代码、平台封装或公共 ABI 时，必须人工复核诊断。

高风险规则仍保持关闭，包括完整的 `bugprone-*`、`performance-*`、`portability-*`、所有权模型、枚举布局、命名风格、参数可交换性、异常传播和尾置返回类型检查。新增规则应先在样例代码上验证，再纳入 CI。

每条规则的用途、风险说明和启用状态以根目录 `.clang-tidy` 的中文注释为准。规则清单见 [Clang-Tidy 检查列表](https://clang.llvm.org/extra/clang-tidy/checks/list.html)。

## GitHub Actions

### 触发条件

模板的 `.github/workflows/cpp-linter.yml` 在分支推送以及 PR 打开、更新和重新打开时按路径触发。检查范围包括 C/C++ 文件、`.clang-format`、`.clang-tidy`、技术栈记录、项目设置、`tools/check_stack.py` 和该工作流。

工作流先运行技术栈检查。项目基线与 `.clang-format` 不一致时，检查失败。未启用 `cpp` 时，工作流跳过 Linter 步骤。

### 当前 Action 参数

工作流使用 `cpp-linter/cpp-linter-action@v2`，并设置：

| 参数 | 当前值 | 含义 |
| --- | --- | --- |
| `version` | 工作流指定的 LLVM 版本 | 选择配套的 clang-format 和 clang-tidy |
| `extensions` | `c,h,C,H,cpp,hpp,cc,hh,c++,h++,cxx,hxx` | 参与检查的扩展名 |
| `style` | `file` | 从仓库中的 `.clang-format` 读取排版规则 |
| `tidy-checks` | 空字符串 | 仅使用根目录 `.clang-tidy` 的 `Checks` 配置 |
| `extra-args` | `-std=c++NN` | 将校验通过的项目标准传给 clang-tidy |
| `ignore-format` | 空字符串 | 当前没有额外的 clang-format 排除路径 |
| `ignore-tidy` | 空字符串 | 当前没有额外的 clang-tidy 排除路径 |
| `format-review` | `false` | 不创建 clang-format 的 PR Review |
| `step-summary` | `false` | 不写入 GitHub Actions Job Summary |

工作流声明了 `contents: read` 和 `pull-requests: write` 权限。当前 `thread-comments` 配置被注释，因此不会发布或更新 PR 汇总线程评论。`format-review` 和 `tidy-review` 都未启用，也不会产生行内 Review。

### 失败条件

Action 步骤使用 `id: linter`。最后一步读取 `steps.linter.outputs.checks-failed`，只要 clang-format 或 clang-tidy 报告失败项，作业就以退出码 1 结束。分支保护规则可以把该工作流设置为合并前的必需检查。

clang-format 和 clang-tidy 共用同一个 Action 步骤，具体执行顺序和输出格式以其版本文档为准。

### 权限与评论

如果以后启用 `format-review: true` 或 `tidy-review: true`，需要保留 `pull-requests: write`。如果只希望在同仓库 PR 中更新一个已有线程评论，可使用：

```yaml
thread-comments: ${{ github.event.pull_request.head.repo.full_name == github.repository && 'update' }}
```

来自 fork 的 PR 使用只读令牌时应跳过线程评论。开启 Review 或线程评论后，还应在实际 PR 上验证权限、评论更新和 fork 行为。

## 参考

- [ClangFormat 文档](https://clang.llvm.org/docs/ClangFormat.html)
- [ClangFormatStyleOptions](https://clang.llvm.org/docs/ClangFormatStyleOptions.html)
- [Clang-Tidy 检查列表](https://clang.llvm.org/extra/clang-tidy/checks/list.html)
- [cpp-linter Action 输入和输出](https://cpp-linter.github.io/cpp-linter-action/inputs-outputs/)
- [GitHub Actions 分支保护](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-protected-branches/about-protected-branches)
