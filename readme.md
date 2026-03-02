# 能力单元（Capability Unit, CapUnit）规范设计说明书（修订增强版）
为了实现自动编程项目中能力单元的自动化生成，需要为能力单元定义一套**标准化、可校验、LLM 友好**的描述规范。本规范融合 OpenAPI、JSON Schema、Python 类型注解、语义化版本、PEP 规范，指导大语言模型准确理解能力单元功能、接口、依赖与状态，稳定生成工业级 Python 代码。

## 主要修订（对比上一版）
- 统一命名：原子库 → **能力单元（CapUnit）**
- 文件后缀：`.wst` → **`.capunit`**
- 强化 **LLM 生成确定性**：细化字段、约束、状态行为
- 补充 **__init__ 显式定义**、参数校验、返回值示例、依赖分类
- 增加 **changelog、code_standards、python_version** 等工程化字段
- 完善 **多文件输出规范**（主代码 + 测试 + 文档）
- 配套 **JSON Schema 校验** 机制

---

# 1 总体规范
## 1.1 文件约定
- 能力单元说明文件：`<能力单元名称>.capunit`
- 主实现文件：`<能力单元名称>.py`
- 测试文件：`test_<能力单元名称>.py`
- 文档文件：`<能力单元名称>.md`
- 编码：**UTF-8**
- 格式：**YAML 1.2**（优先，支持注释与多行），兼容 JSON

## 1.2 命名约束
- `name`：与文件名一致，遵循 Python 标识符规范
- `class_name`：**大驼峰**
- 方法/参数/变量：**小写 + 下划线**
- 版本：**语义化版本 2.0.0**：`主版本.次版本.修订号`

---

# 2 `.capunit` 文件完整字段定义
## 2.1 顶层字段（全量规范）
| 字段名                | 类型     | 必需 | 说明                                                                 |
|-----------------------|----------|------|----------------------------------------------------------------------|
| `name`                | string   | 是   | 能力单元名称，与文件名一致                                           |
| `version`             | string   | 是   | 语义化版本                                                           |
| `python_version`      | string   | 是   | 支持 Python 版本，如 `>=3.8,<3.14`                                    |
| `description`         | string   | 是   | 一句话功能描述                                                       |
| `long_description`    | string   | 否   | 详细描述，支持 Markdown                                              |
| `status`              | string   | 是   | 生命周期：`planning/developing/testing/completed/deprecated`          |
| `author`              | string   | 否   | 作者与邮箱                                                           |
| `created`             | string   | 否   | 创建日期 ISO8601 `YYYY-MM-DD`                                        |
| `updated`             | string   | 否   | 更新日期 ISO8601                                                     |
| `license`             | string   | 否   | 许可证：MIT/Apache-2.0 等                                            |
| `built_in_deps`       | list     | 否   | Python 内置依赖，如 `pathlib` `os` `typing`                          |
| `dependencies`        | list     | 否   | 运行时依赖，PEP 508 格式                                             |
| `dev_dependencies`    | list     | 否   | 开发/测试依赖：pytest/black 等                                       |
| `code_standards`      | object   | 是   | 代码质量与风格约束                                                   |
| `changelog`           | list     | 否   | 版本变更记录                                                         |
| `interface`           | object   | 是   | 核心接口定义                                                         |
| `examples`            | list     | 否   | 使用示例                                                             |
| `tests`               | list     | 否   | 测试用例描述                                                         |

## 2.2 code_standards（代码标准）
| 字段              | 类型    | 必需 | 默认 | 说明                               |
|-------------------|---------|------|------|------------------------------------|
| `pep8`            | bool    | 是   | true | 严格遵循 PEP 8                     |
| `typing`          | bool    | 是   | true | 强制类型注解                       |
| `logging`         | bool    | 是   | true | 添加标准 logging 日志              |
| `error_handling`  | string  | 是   | detailed | `basic`/`detailed` 异常处理级别 |
| `coverage`        | int     | 否   | 90   | 测试覆盖率目标（%）                |

## 2.3 interface（接口对象）
| 字段名         | 类型    | 必需 | 说明                                   |
|----------------|---------|------|----------------------------------------|
| `class_name`   | string  | 是   | 主类名                                 |
| `doc`          | string  | 否   | 类文档字符串                           |
| `methods`      | list    | 是   | 方法列表，**必须包含 __init__**         |
| `properties`   | list    | 否   | 只读属性（@property）|
| `exceptions`   | list    | 否   | 自定义异常类                           |

## 2.4 方法定义（含 __init__）
| 字段名           | 类型    | 必需 | 说明                                                         |
|------------------|---------|------|--------------------------------------------------------------|
| `name`           | string  | 是   | 方法名，`__init__` 必须显式定义                               |
| `description`    | string  | 否   | 功能描述                                                     |
| `parameters`     | list    | 是   | 参数列表                                                     |
| `returns`        | object  | 是   | 返回值（`__init__` 设为 `type: None`）|
| `raises`         | list    | 否   | 可能抛出的异常                                               |
| `is_async`       | bool    | 否   | 是否 async 方法，默认 false                                  |
| `is_static`      | bool    | 否   | 是否静态方法，默认 false                                     |
| `is_classmethod` | bool    | 否   | 是否类方法，默认 false                                       |

## 2.5 参数定义
| 字段名          | 类型     | 必需 | 说明                                      |
|-----------------|----------|------|-------------------------------------------|
| `name`          | string   | 是   | 参数名                                    |
| `type`          | string   | 是   | Python 类型注解：`str/List[int]/Optional` |
| `description`   | string   | 否   | 参数说明                                  |
| `required`      | bool     | 是   | 是否必传                                  |
| `default`       | any      | 否   | 默认值                                    |
| `example_value` | any      | 否   | 示例值                                    |
| `kind`          | string   | 否   | 参数类型：`positional/keyword-only`        |
| `validators`    | list     | 否   | 校验规则：`min_length`/`max_length`/`range` |

## 2.6 返回值定义
| 字段名          | 类型    | 必需 | 说明                          |
|-----------------|---------|------|-------------------------------|
| `type`          | string  | 是   | 返回类型                      |
| `description`   | string  | 否   | 返回说明                      |
| `example_value` | any     | 否   | 示例返回值                    |
| `nullable`      | bool    | 否   | 是否可为 None，默认 false     |

## 2.7 changelog 结构
```yaml
changelog:
  - version: 1.0.1
    date: 2025-03-01
    changes: 修复空文件统计问题
```

---

# 3 状态驱动生成规则（LLM 严格执行）
| 状态          | LLM 生成行为                                                                 |
|---------------|-----------------------------------------------------------------------------|
| `planning`    | 仅骨架，所有方法抛 `NotImplementedError` + TODO                              |
| `developing`  | 基础逻辑 + 关键 TODO + 基础异常                                             |
| `testing`     | 完整逻辑 + 生成 test_*.py + 待测试标注                                      |
| `completed`   | 最终代码 + 校验 + 日志 + 完整测试用例 + 示例                                |
| `deprecated`  | 完整代码 + `warnings.warn` 弃用警告 + 推荐替代方案                          |

---

# 4 完整示例：FileProcessor.capunit
```yaml
name: FileProcessor
version: 1.1.0
python_version: ">=3.8,<3.14"
description: 文本文件读写与单词统计工具
long_description: |
  提供文本文件的同步读写、单词统计、行数统计。
  统一异常处理，支持多种编码，适合自动化流水线使用。
status: completed
author: Alice <alice@example.com>
created: 2025-01-15
updated: 2025-02-28
license: MIT

built_in_deps:
  - pathlib
  - os
  - typing
  - logging

dependencies: []
dev_dependencies:
  - pytest>=7.0.0
  - pytest-cov>=4.0.0

code_standards:
  pep8: true
  typing: true
  logging: true
  error_handling: detailed
  coverage: 90

changelog:
  - version: 1.1.0
    date: 2025-02-28
    changes: 新增行数统计、编码校验、完善日志
  - version: 1.0.0
    date: 2025-01-15
    changes: 初始版本，支持读写与单词统计

interface:
  class_name: FileProcessor
  doc: 文本文件处理器，提供读写、单词统计、行数统计能力
  methods:
    - name: __init__
      description: 初始化文件路径
      parameters:
        - name: file_path
          type: str
          description: 文件路径
          required: true
          example_value: "./data.txt"
          validators:
            - min_length: 1
      returns:
        type: None
        description: 无返回
      raises: []

    - name: read
      description: 读取文件全部内容
      parameters:
        - name: encoding
          type: str
          description: 文件编码
          required: false
          default: utf-8
          example_value: utf-8
      returns:
        type: str
        description: 文件内容
        example_value: "hello world"
      raises:
        - exception: FileNotFoundError
          description: 文件不存在
        - exception: PermissionError
          description: 权限不足
        - exception: UnicodeDecodeError
          description: 编码不匹配

    - name: write
      description: 覆盖写入文件
      parameters:
        - name: content
          type: str
          description: 写入内容
          required: true
          example_value: "test content"
          validators:
            - max_length: 1000000
        - name: encoding
          type: str
          required: false
          default: utf-8
      returns:
        type: int
        example_value: 12
      raises:
        - exception: PermissionError
        - exception: OSError

    - name: count_words
      description: 按空格统计单词数
      parameters: []
      returns:
        type: int
        example_value: 3
      raises:
        - exception: FileNotFoundError

  properties:
    - name: path
      type: pathlib.Path
      description: 文件路径（只读）
      readonly: true

examples:
  - description: 基础使用示例
    code: |
      proc = FileProcessor("test.txt")
      print(proc.read())
      print(proc.count_words())

tests:
  - 测试正常文件读写
  - 测试空文件、不存在文件、权限异常
  - 测试不同编码
```

---

# 5 LLM 输出规范
## 5.1 必须生成的文件
1. `<name>.py`              # 主实现
2. `test_<name>.py`         #  pytest 用例
3. `<name>.md`              # 自动文档

## 5.2 代码强制要求
- 完整模块注释、类注释、方法注释（**PEP 257**）
- 全量类型注解
- 按 `validators` 生成参数校验
- 按 `raises` 显式抛出异常
- 按 `code_standards` 开启 logging
- 提供 `if __name__ == "__main__"` 演示

---

# 6 工程化保障
## 6.1 JSON Schema 校验
- 提供官方 `capunit.schema.json`
- 所有工具/LLM 输入前**必须校验**
- 防止字段缺失、类型错误、枚举非法值

## 6.2 依赖管理
- `built_in_deps`：明确导入，避免 LLM 漏写
- `dependencies`：用于生成 `requirements.txt`
- `dev_dependencies`：用于生成 `requirements-dev.txt`

## 6.3 版本与兼容
- `python_version` 约束生成代码语法
- 低版本兼容 `from __future__ import annotations`
- 泛型统一使用 `typing` 兼容写法

---

# 7 总结
本规范是**面向 LLM 自动代码生成的工业级能力单元标准**，具备：
- **确定性**：字段精细、行为明确，LLM 不歧义
- **工程化**：版本、依赖、测试、日志、风格全覆盖
- **可扩展**：支持校验、异步、自定义异常、复杂类型
- **可工具化**：支持 Schema 校验、CLI 生成、IDE 插件、自动化流水线

可直接作为自动编程平台的**核心接口标准**落地使用。

---

如果你需要，我可以继续为你生成：
1. 配套的 **JSON Schema 文件**
2. **test_FileProcessor.py 测试用例**
3. 用于 LLM 的 **系统提示词（System Prompt）**
4. 一个可直接运行的 **CapUnit 解析/生成脚手架**