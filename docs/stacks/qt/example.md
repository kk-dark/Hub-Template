# Qt 桌面应用技术栈示例

本例假设一个使用 Qt Widgets 和 CMake 的桌面应用，另列出可选的 MCP、日志和界面组件。下文的版本、框架和依赖仅供示范。将实际选择记录到[项目技术栈](../../technology-stack.md)，按构建文件、锁文件和 CI 核对，省略未使用的组件。

启用 `cpp` 时，在项目技术栈的两列表格中单独写入语言标准，例如 `| C++ | C++17 |`，并在 `.clang-format` 中设置 `Standard: c++17`。下表用于展示选型理由，校验工具只读取项目文件。

## 基础技术栈

| 组件 | 示例选择 | 说明 |
| --- | --- | --- |
| 编程语言 | C++17 | 示例应用的编译器和标准库均需支持该标准。 |
| GUI 框架 | Qt 5.15.2 | 采用 Qt 6 时同步调整模块目标和兼容性说明。 |
| 构建系统 | CMake 3.25 或更高版本 | 将所选最低版本写入 `cmake_minimum_required()`。 |
| 编译器 | 支持 C++17 的项目指定编译器 | 实际编译器版本由 CI 和发布平台共同确定。 |
| 测试框架 | GoogleTest 与 Qt Test | 纯 C++ 核心代码使用 GoogleTest，Qt 对象和事件循环相关代码使用 Qt Test，统一由 CTest 注册。 |
| 日志 | spdlog | 业务代码通过项目统一的日志封装使用日志库。 |
| MCP 协议 | MCP + JSON-RPC 2.0 | 使用 MCP 时，消息格式和调用约定必须遵循 JSON-RPC 2.0。 |
| 提交检查 | Node.js 22、commitlint、Husky | 使用官方 Conventional Commits 规则校验 Commit 信息，并通过 `commit-msg` 钩子在本地提交前检查。 |

## Qt 版本

- 本例目标版本为 Qt 5.15.2，模块使用 `Qt5::Core`、`Qt5::Gui`、`Qt5::Widgets`、`Qt5::Network`、`Qt5::Sql` 等 CMake 目标。
- Qt 6 API 不得未经评估直接引入 Qt 5.15.2 项目。
- Qt 版本升级必须评估源码兼容性、ABI 兼容性、构建脚本、部署包和平台行为。
- Qt 代码遵循 [Qt 编码规范](qt-coding-guidelines.md)、[Qt API 设计规范](qt-api-design-guidelines.md) 和 [Qt 注释规范](qt-doxygen-guidelines.md)。

## C++ 标准

- CMake 必须显式设置 C++ 标准，例如 `CXX_STANDARD 17` 或 `target_compile_features(target PRIVATE cxx_std_17)`。
- 禁止依赖编译器默认语言标准。
- 新代码遵循 [C++ 编码规范](../cpp/cpp-coding-guidelines.md) 和 [C++ API 设计规范](../cpp/cpp-api-design-guidelines.md)。
- 更换语言标准时，同步更新项目技术栈、构建配置和 `.clang-format`，按 [C/C++ Linter 说明](../cpp/cpp-linter.md)核对配置并说明兼容性影响。

## MCP 协议

- 项目如使用 MCP 协议，消息必须遵循 JSON-RPC 2.0 的请求、响应、通知、错误和标识符约定。
- MCP 工具、资源和提示的具体语义必须遵循所采用 MCP 版本的官方规范，不得自行改变 JSON-RPC 消息字段的含义。
- 对外暴露的 MCP 方法必须明确参数结构、返回结果和错误码，并保持请求与响应的 `id` 可对应。
- 发生协议错误时，使用 JSON-RPC 规定的错误对象返回错误信息，不使用自定义的顶层错误格式替代标准响应。
- 详细格式见 [JSON-RPC 2.0 官方规范](https://www.jsonrpc.org/specification)。

## 构建系统

- 本例将 CMake 最低版本设为 3.25。
- 依赖必须通过目标级别的 `target_link_libraries()` 和 `target_include_directories()` 声明。
- 禁止通过全局目录设置隐藏模块依赖。
- 本例通过 `find_package(Qt5 5.15 REQUIRED COMPONENTS ...)` 声明 Qt 模块。
- 第三方库必须记录来源、版本、许可证和引入原因。
- 构建目录、生成文件和本地工具缓存不得提交到仓库。

示例：

```cmake
cmake_minimum_required(VERSION 3.25)

project(example LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_CXX_EXTENSIONS OFF)

find_package(Qt5 5.15 REQUIRED COMPONENTS Core Widgets)
find_package(spdlog REQUIRED)

add_executable(example
    src/app/main.cpp
)

target_link_libraries(example
    PRIVATE
        Qt5::Core
        Qt5::Widgets
        spdlog::spdlog
)
```

## 日志

- 日志实现使用 spdlog。
- 业务模块必须通过项目统一的日志封装记录日志，禁止在业务代码中散落初始化、格式配置和输出目标配置。
- 日志级别必须准确使用。调试信息使用 `debug`，普通运行信息使用 `info`，可恢复异常使用 `warn`，操作失败或系统异常使用 `error`。
- 禁止记录密码、令牌、密钥和完整个人隐私数据。
- 日志初始化、刷新策略、文件轮换和线程模型必须在应用启动和运维文档中明确。
- Domain 层不得直接依赖 GUI 日志输出。需要记录诊断信息时，使用注入的日志接口或项目统一日志封装。

## 第三方库清单

下表列出候选库。选用时在项目的依赖清单中填入锁定版本和核对后的许可信息，并同步更新构建配置。

| 库 | 用途 | 版本 | 来源 | 许可证 | 引入原因 |
| --- | --- | --- | --- | --- | --- |
| spdlog | 应用日志 | 接入时锁定 | [gabime/spdlog](https://github.com/gabime/spdlog) | [MIT](https://github.com/gabime/spdlog/blob/v1.x/LICENSE) | 统一各模块的日志级别、输出格式和文件轮转策略。 |
| nlohmann/json | 纯 C++ 核心层的 JSON 解析与序列化 | 接入时锁定 | [上游仓库](https://github.com/nlohmann/json) | MIT | 核心层可独立于 Qt 处理 JSON。 |
| Qt Advanced Docking System（ADS） | Qt Widgets 工作区的标签页 | 接入时锁定 | [上游仓库](https://github.com/githubuser0xFFFF/Qt-Advanced-Docking-System) | LGPL-2.1 | 管理文档和工具面板的标签分组、拖拽与停靠。 |
| FluentUIStyle | Windows 现代风格界面 | 接入时锁定 | [上游仓库](https://github.com/XHY-ChuJian/FluentUIStyle) | MIT | Qt Widgets 项目需要 Windows 11 Fluent 外观时使用该样式插件。 |

[Qt Advanced Stylesheets](https://github.com/githubuser0xFFFF/Qt-Advanced-Stylesheets) 用于 Qt 样式表和主题管理。标签页停靠功能由上表中的 ADS 提供。

采用 FluentUIStyle 时，对照[上游注意事项](https://github.com/XHY-ChuJian/FluentUIStyle#注意事项)确认所选版本兼容项目使用的 Qt 和 CMake，尤其注意可选无边框组件的最低版本要求。

依赖选择必须满足：

- 已有标准库或 Qt 能够满足需求时，不新增第三方库。
- 依赖必须支持所选的 C++ 标准、Qt 版本和目标平台。
- 依赖必须有明确版本约束，禁止依赖未锁定的浮动版本。
- 依赖许可证必须符合项目发布许可。
- 依赖停止维护、存在高风险漏洞或无法满足平台要求时，必须记录替代方案和迁移计划。

## 工具和质量检查

以下版本展示如何登记工具链。采用时按项目实际环境填写。

| 工具 | 用途 | 版本 | 官方链接 |
| --- | --- | --- | --- |
| CMake | 配置和生成构建文件 | `>= 3.25` | [CMake 文档](https://cmake.org/documentation/) |
| 编译器 | 编译 C++17 代码 | `<项目指定版本>` | [MSVC](https://learn.microsoft.com/zh-cn/cpp/) · [GCC](https://gcc.gnu.org/) · [Clang](https://clang.llvm.org/) |
| clang-format | C++/Qt 代码格式化 | `23.1.6` | [ClangFormat 手册](https://clang.llvm.org/docs/ClangFormat.html) |
| clang-tidy | C++17 / Qt 静态检查 | CI 使用 LLVM `23` | [Clang-Tidy 手册](https://clang.llvm.org/extra/clang-tidy/) |
| Doxygen | API 文档生成 | `1.18.0` | [Doxygen 手册](https://www.doxygen.nl/manual/) |
| commitlint | Commit 信息检查 | `@commitlint/cli` `21.3.0`、`@commitlint/config-conventional` `21.3.0` | [commitlint 文档](https://commitlint.js.org/) |
| git-cliff | 根据 Conventional Commits 生成变更记录 | `2.14.2` | [git-cliff 文档](https://git-cliff.org/docs/) |

工具配置必须提交到仓库，并在 CI 中使用相同规则。具体代码、注释和 API 约束分别见 [C++ 编码规范](../cpp/cpp-coding-guidelines.md)、[C++ 注释规范](../cpp/cpp-doxygen-introduction.md) 和 [C++ API 设计规范](../cpp/cpp-api-design-guidelines.md)。

## 变更规则

- 升级 C++ 标准、Qt、CMake 或第三方库时，同步更新项目技术栈、构建配置和 CI 配置。
- 影响 ABI、部署环境或公共 API 的升级必须补充迁移说明。
- 依赖版本变更必须在 PR 正文中说明变更原因、兼容性影响和验证结果。
- 应用版本按项目发布规则管理。模板文档使用独立的[版本控制规范](../../../VERSIONING.md)。
