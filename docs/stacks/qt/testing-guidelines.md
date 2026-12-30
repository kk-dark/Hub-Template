# C++/Qt 测试示例

本例为采用[分层架构](architecture.md)的桌面应用演示测试目录、测试替身、框架和构建接入。项目可选择其他框架、目录或执行方式，在[项目测试入口](../../testing-guidelines.md)和[验证方式](../../project/testing.md)中记录。下文约束仅适用于项目采纳的部分，修改前先对照第 9 节核对适用项。

修改前关联 Issue。测试框架、测试构建架构或依赖方向发生重大变化时，先按 [ADR 规范](../../adr.md) 创建 `Proposed` 记录。

## 1. 测试目录位置

正式测试代码放在与 `src/` 同级的 `test/` 目录中：

```text
project/
├── src/
└── test/
```

`test/` 不属于运行时架构层，生产代码不得依赖测试代码。测试专用的 fake、mock、fixture 和测试资源也放在 `test/` 下，禁止混入 `src/`。

## 2. 测试分层

测试目录按测试目的划分为三层。目录名称固定使用小写英文：

| 目录 | 测试对象 | 主要约束 |
| --- | --- | --- |
| `test/unit/` | 单个类、函数、实体或服务 | 使用内存数据和测试替身，不访问真实数据库、网络或设备 |
| `test/component/` | 多个模块协作的组件 | 验证模块之间的接口、状态转换和 Qt 对象交互 |
| `test/integration/` | 外部依赖或完整业务流程 | 使用隔离数据库、临时目录、测试服务器或明确的测试环境 |

端到端测试只有在项目确实需要验证完整用户流程时才增加。它们应放在 `test/e2e/`，只覆盖关键流程，不替代单元测试和组件测试。

## 3. 目录层级和源码映射

测试目录应先按测试层划分，再按被测架构层或模块划分。项目规模较小时可以省略中间层，但同一测试层中的目录必须保持一致。

推荐结构：

```text
src/
├── domain/
│   ├── entities/order.cpp
│   └── services/order_service.cpp
├── presentation/
│   └── view_models/order_view_model.cpp
└── infrastructure/
    └── database/order_repository.cpp

test/
├── unit/
│   └── domain/
│       ├── entities/order_test.cpp
│       └── services/order_service_test.cpp
├── component/
│   └── presentation/
│       └── view_models/order_view_model_test.cpp
└── integration/
    └── infrastructure/
        └── database/order_repository_test.cpp
```

目录映射规则如下：

- `src/domain/` 对应 `test/unit/domain/`，需要跨模块协作时使用 `test/component/domain/`。
- `src/presentation/` 对应 `test/component/presentation/`。
- `src/infrastructure/` 对应 `test/integration/infrastructure/`，不依赖外部资源时可补充 `test/unit/infrastructure/`。
- `src/ui/` 的 Widget 或 QML 交互测试放在 `test/component/ui/`。
- `src/app/` 通常只在 `test/e2e/` 验证组合根行为，不为 `main.cpp` 单独编写单元测试。

不要求测试目录逐字复制 `src/` 的全部层级。只有当层级能表达被测模块边界或改善定位时才保留。

## 4. 文件和测试命名

测试文件名必须以被测源文件的基础名称开头，并以 `_test.cpp` 结尾：

| 被测文件 | 测试文件 |
| --- | --- |
| `src/domain/entities/order.cpp` | `test/unit/domain/entities/order_test.cpp` |
| `src/domain/services/order_service.cpp` | `test/unit/domain/services/order_service_test.cpp` |
| `src/presentation/view_models/order_view_model.cpp` | `test/component/presentation/view_models/order_view_model_test.cpp` |

命名规则如下：

- 文件名使用小写英文和下划线。
- 按被测模块拆分文件，每个文件只覆盖一个被测类或一组紧密相关的自由函数。
- 测试类、fixture 或测试套件使用被测类型名称加 `Test`，例如 `OrderServiceTest`。
- 测试名称描述行为和条件，不描述实现细节，例如 `RejectsExpiredOrder` 或 `ReturnsEmptyResultWhenNoMatch`。
- 不使用 `test1`、`new_test`、`temp` 等无法表达测试对象的名称。

## 5. 测试框架选择

本例根据被测代码是否依赖 Qt 选择测试框架。

| 被测代码 | 示例方案 | 适用范围 |
| --- | --- | --- |
| 纯 C++ 核心代码 | GoogleTest | `domain/` 中不依赖 Qt 的实体、值对象、服务和算法，以及不依赖 Qt 的基础设施适配逻辑。 |
| Qt 代码 | Qt Test | `QObject`、Widget、Model、Signal/Slot、事件循环、线程亲和性和 Qt 元对象行为。 |
| 同时包含两类代码的功能 | 拆分为两个测试目标 | 纯逻辑使用 GoogleTest，Qt 适配层使用 Qt Test，通过接口或 fixture 验证两者之间的边界。 |

纯 C++ 测试应能独立运行，避免为了使用断言而引入 Qt 或启动应用对象。Qt 组件测试可以调用纯 C++ 核心，业务规则仍应由独立单元测试覆盖。

### GoogleTest 示例

以下测试只验证纯 C++ 服务，不包含 Qt 类型或事件循环：

```cpp
#include <gtest/gtest.h>

// 提交过期订单时，服务拒绝接单并返回 false。
TEST(OrderServiceTest, RejectsExpiredOrder)
{
    EXPECT_FALSE(order_service.accept(expired_order));
}
```

### Qt Test 示例

以下测试验证 Qt 对象的信号行为：

```cpp
#include <QtTest/QSignalSpy>
#include <QtTest/QTest>

class OrderModelTest : public QObject
{
    Q_OBJECT

private slots:
    // 订单内容发生变化时，模型发出变更信号。
    void emitsChangedSignal();
};
```

测试目标应只链接实际需要的框架。以下示例采用 CMake，GoogleTest 使用 `GTest::gtest_main`，Qt Test 使用 `Qt5::Test`。Qt 6 项目可改用 `Qt6::Test`。测试名称应体现测试层和被测模块。

```cmake
# 为纯 C++ 单元测试链接被测目标和 GoogleTest 主程序。
target_link_libraries(order_test PRIVATE order GTest::gtest_main)

# 为 Qt 组件测试链接被测目标和 Qt Test 模块。
target_link_libraries(order_model_test PRIVATE order_model Qt5::Test)
```

## 6. 测试内容要求

- 新增公共 API 必须覆盖正常路径、边界条件和可观察的错误路径。
- 修复缺陷必须先有能够复现原问题的测试，再修改实现。
- Domain 测试不得启动 `QApplication`、访问真实网络或连接真实数据库。Domain 单元测试必须保持纯 C++，不得访问真实文件系统或 GUI。
- 依赖外部服务的代码必须通过接口注入 `test/` 下的 fake、mock 或内存实现。Domain 单元测试的所有外部依赖均按此方式隔离。
- 测试函数、测试替身和必要的测试分组必须有简短注释，说明公开行为、输入条件、预期结果及适用的错误语义。
- 只能断言返回值、错误码、状态变化和信号等公开结果，禁止依赖私有成员、内部调用次数、容器布局等实现细节。测试替身的内部状态只能通过公开接口间接验证。
- 每个测试只验证一个主要行为。失败时必须输出测试名称和失败原因，不能只返回数字退出码。
- 测试数据应在测试中创建或由明确的 fixture 提供，禁止依赖开发者本机路径、时间和环境变量。
- 测试必须可重复运行，不能依赖测试执行顺序。

## 7. Qt 测试

- Widget、Model、Signal/Slot 和 QObject 生命周期测试可使用 Qt Test。
- GUI 测试只验证展示、输入和状态通知，业务规则应在 Domain 或 Service 测试中覆盖。
- 需要事件循环的测试必须明确创建和销毁 Qt 应用对象，并避免依赖真实窗口显示。
- 异步操作必须等待明确的信号、状态或超时结果，禁止使用无条件延时掩盖竞态。
- Qt 自动生成的 `moc_*.cpp`、`ui_*.h` 和 `qrc_*.cpp` 不属于手写测试文件。

## 8. CMake 和 CTest 接入示例

采用此方案时，用 `BUILD_TESTING` 控制测试目标，并通过 CTest 注册。测试目标只链接被测目标、测试框架和测试替身，不复制生产源文件列表。

测试名称应能表达测试层和被测模块，例如：

```cmake
# 注册 Domain 单元测试目标。
add_test(NAME unit_domain_order COMMAND order_test)
# 注册 Presentation 组件测试目标。
add_test(NAME component_presentation_order_view_model COMMAND order_view_model_test)
```

## 9. 提交前检查

提交前和评审时均须逐项核对清单，测试通过不能替代合规检查。

- [ ] 测试代码位于与 `src/` 同级的 `test/` 目录。
- [ ] 测试目录按 `unit`、`component`、`integration` 或必要的 `e2e` 划分。
- [ ] 目录与源码映射清晰，文件和测试命名符合第 4 节要求。
- [ ] 新增 API、修复缺陷和边界行为都有对应测试。
- [ ] 测试不依赖本机路径、执行顺序或真实外部服务。
- [ ] 注释、公开行为断言和失败输出符合第 6 节要求。
- [ ] 测试已接入项目选用的运行工具，并能在干净构建目录中运行。采用第 8 节方案时核对 `BUILD_TESTING` 和 CTest 注册。
- [ ] 框架选择与项目记录一致，纯 C++ 单元测试独立于 Qt 运行时，Qt 组件测试覆盖对象和事件循环行为。
- [ ] 提交前运行适用的构建、测试、格式检查及 `git diff --check`，并在 PR 中记录命令和结果。

## 参考资料

- [CMake/CTest 官方文档](https://cmake.org/cmake/help/latest/manual/ctest.1.html)
- [GoogleTest Primer](https://google.github.io/googletest/primer.html)
- [Qt Test 模块文档](https://doc.qt.io/qt-5.15/qttest-index.html)
- [项目架构](../../architecture.md)
- [项目目录结构](../../module-structure.md)
