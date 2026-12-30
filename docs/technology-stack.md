# 项目技术栈

此文件由项目维护。当前仓库交付协作规范和工具，没有产品构建目标。下表的 C++ 行用于验证随附的静态分析配置。启用模块见[项目设置](project/settings.toml)。

| 组件 | 项目选择 |
| --- | --- |
| C++ | C++17 |
| 工具运行时 | Python 3.11 或更高版本，仅使用标准库 |
| 提交检查 | Node.js 版本见 `.nvmrc`，commitlint 与 Husky 版本见 `package-lock.json` |
| 协作与发布 | Git、GitHub CLI、GitHub Actions、git-cliff |
| 平台 | PowerShell 本地操作，GitHub Actions 在 Linux 上验证 |

Qt 与 CMake 文档供选用，本仓库不指定产品的 Qt、CMake、编译器或第三方库版本。创建项目后按实际构建和依赖清单填写，声明兼容范围、来源、许可和引入原因。未启用 C++ 时可以删除 C++ 行。迁移方法见[文档分层](template.md)。
