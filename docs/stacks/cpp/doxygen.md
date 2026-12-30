# Doxygen 文档生成

采用模板根目录的 `Doxyfile` 时，Doxygen 从 `src/` 生成公共 C++ API 文档，也能处理 Qt 接口。按[项目技术栈](../../technology-stack.md)选择工具版本，同步调整输入目录和 CI 配置。

## 安装

Windows 示例使用 WinGet。项目固定工具版本时，在对应的安装命令中增加 `--version <版本号>`。

```powershell
winget install --id DimitriVanHeesch.Doxygen --exact
# 安装 DimitriVanHeesch.Doxygen，供下一步从源码注释生成 API 文档。
winget install --id Graphviz.Graphviz --exact
# 安装 Graphviz.Graphviz，为 Doxygen 提供绘制类图和依赖图的 dot 工具。
doxygen -v
dot -V
# 确认两个工具可用，并在生成前对照项目和 CI 的版本。
```

仅需普通 HTML 文档时可跳过 Graphviz 的安装和版本检查，并将 `HAVE_DOT` 设为 `NO`。

## 生成文档

在仓库根目录执行：

```powershell
doxygen Doxyfile
# 读取项目配置，生成供本地检查的 HTML 文档和警告日志。
```

生成结果位于 `docs/api/html/`，入口文件为 `docs/api/html/index.html`。警告写入 `docs/api/warnings.log`。

`Doxyfile` 使用以下范围：

- `src/` 及其子目录中的 C、C++ 和 QML 文件。
- 头文件和源文件中的公共实体。
- Qt 元对象宏按声明语义解析，不展开为实现细节。
- 排除 `test/`、`third_party/`、`thirdparty/` 和 `build/` 目录。
- 排除 `moc_*.cpp`、`moc_*.h`、`ui_*.h`、`qrc_*.cpp` 等自动生成文件。

## 编写要求

- 公共 API 在头文件中添加 Doxygen 注释，遵循 [C++ 注释规范](cpp-doxygen-introduction.md)。
- 启用 Qt 规范的项目还应按其注释要求说明属性、信号、槽、模型角色和 QML 可见接口。
- `@param`、`@return`、`@throws` 等参数必须与实际声明一致。
- 私有实现默认不生成文档。需要公开说明的接口必须放在公共头文件中。
- 生成目录只用于本地或 CI 构建，不应提交生成的 HTML、XML 和警告文件。

完整关键字和高级用法见 [Doxygen 详细参考](cpp-doxygen-reference.md)。

## CI 使用建议

CI 可以使用与本地相同的 Doxygen 版本执行：

```powershell
doxygen Doxyfile
# 按相同配置重新生成文档，供 CI 检查入口文件和新增警告。
```

检查 `docs/api/warnings.log`。新增公共 API 时，应修复文档错误和未记录公共实体的警告。当前配置将 `WARN_AS_ERROR` 保持为 `NO`，项目可以在稳定后将其改为 `YES`，再把文档警告作为必需检查。

## GitHub Pages

`.github/workflows/doxygen.yml` 先调用 `tools/check_stack.py --doxygen-pages` 检查[项目设置](../../project/settings.toml)。默认跳过构建和部署。启用 `cpp` 且设置 `release.doxygen_pages = true` 后，以下操作会构建文档。

- 向分支推送，且修改了 `src/**`、`Doxyfile`、Doxygen 说明文档、项目设置或该工作流。
- 提交修改了上述路径的 Pull Request。
- 从已有该工作流的分支手动运行。

仅向 GitHub 默认分支推送或在默认分支手动运行时上传产物并发布到 GitHub Pages。Pull Request 和其他分支只构建并检查文档。

首次启用时，在仓库设置中将 **Pages → Build and deployment → Source** 设置为 **GitHub Actions**。工作流使用 `github-pages` 环境，并需要 `pages: write` 和 `id-token: write` 权限。相关配置遵循 [GitHub Pages 自定义工作流说明](https://docs.github.com/en/pages/getting-started-with-github-pages/using-custom-workflows-with-github-pages)。

工作流使用 Doxygen 官方 GitHub Release 中的 Linux 二进制包，并校验固定的 SHA-256 摘要。Pages 发布使用 GitHub 官方的 [configure-pages](https://github.com/actions/configure-pages)、[upload-pages-artifact](https://github.com/actions/upload-pages-artifact) 和 [deploy-pages](https://github.com/actions/deploy-pages) Actions。
