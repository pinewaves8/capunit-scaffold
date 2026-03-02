# Smart CapUnit Generator 功能说明与使用指南
## 一、功能说明
### 1. 核心定位
Smart CapUnit Generator 是一款基于**规则+LLM双阶段策略**的CapUnit文件智能生成工具，能够将自然语言描述的能力需求，自动转换为结构合规、内容专业的CapUnit配置文件，大幅提升CapUnit开发效率和标准化程度。

### 2. 核心功能
| 功能模块 | 详细说明 |
|----------|----------|
| **规则驱动基础生成** | 1. 从自然语言描述中自动识别能力类型（文件/网络/数据/数据库/ML等）<br>2. 提取核心方法和属性，生成符合CapUnit Schema的基础结构<br>3. 自动推断依赖项（内置库/第三方包）、代码规范要求<br>4. 生成场景化的使用示例和测试用例 |
| **LLM智能优化** | 1. 调用大语言模型（默认通义千问）优化CapUnit内容专业性<br>2. 完善方法参数、返回值、异常说明的领域化描述<br>3. 优化示例代码和测试用例，提升可落地性<br>4. 自动修复不合规的字段（如类名命名规范、错误处理级别） |
| **多场景适配** | 深度适配数据库连接池、网络API、文件操作、数据解析等常见场景，生成专属的方法、属性和示例：<br>- 数据库连接池：自动生成连接获取/释放/重连方法、连接池参数配置<br>- 网络API：自动生成GET/POST方法、API密钥/基础地址属性<br>- 文件操作：自动生成读写方法、文件路径属性 |
| **合规性保障** | 1. 基于JSON Schema校验CapUnit文件结构合规性<br>2. 强制类名符合大驼峰命名规范（首字母大写，仅字母数字）<br>3. 自动修复LLM生成的不合规内容（如错误处理级别、类名格式） |
| **灵活配置** | 支持自定义输出路径、作者信息、许可证类型，可禁用LLM优化仅使用规则生成，适配不同使用场景。 |

### 3. 核心特性
- **易用性**：仅需输入自然语言描述，一键生成完整CapUnit文件；
- **专业性**：规则阶段保障结构合规，LLM阶段提升领域专业性；
- **鲁棒性**：包含完善的异常处理、超时控制、依赖检查；
- **扩展性**：可通过环境变量配置LLM模型、API地址，适配不同大模型；
- **标准化**：生成的CapUnit完全符合工业级Python开发规范和CapUnit Schema约束。

## 二、使用说明
### 1. 环境准备
#### 1.1 依赖安装
```bash
# 核心依赖
pip install pyyaml httpx jsonschema argparse

# LLM优化依赖（启用LLM时需安装）
pip install openai>=1.0.0

# 数据库场景额外依赖（生成后安装）
pip install DBUtils>=3.0.0 sqlalchemy>=2.0.0
```

#### 1.2 环境变量配置（启用LLM时）
```bash
# Windows（cmd）
set OPENAI_API_KEY=你的通义千问API密钥
set OPENAI_MODEL=qwen-plus
set OPENAI_API_BASE=https://dashscope.aliyuncs.com/compatible-mode/v1

# Linux/Mac（bash）
export OPENAI_API_KEY=你的通义千问API密钥
export OPENAI_MODEL=qwen-plus
export OPENAI_API_BASE=https://dashscope.aliyuncs.com/compatible-mode/v1

# 可选：自定义输出目录
set DEFAULT_OUTPUT_DIR=./generated_capunits
```

#### 1.3 前置文件
确保CapUnit Schema文件存在（默认路径：`./metadata/capunit_schema.json`），可通过`--schema`参数指定自定义路径。

### 2. 快速使用
#### 2.1 命令行基本用法
```bash
# 基础用法（启用LLM优化）
python -m utils.smart_capunit_generator "数据库连接池管理器，支持MySQL和PostgreSQL，自动重连和连接回收"

# 禁用LLM优化，仅规则生成
python -m utils.smart_capunit_generator "数据库连接池管理器，支持MySQL和PostgreSQL，自动重连和连接回收" --no-llm

# 指定能力单元名称
python -m utils.smart_capunit_generator "天气API客户端，支持获取实时天气数据" --name WeatherApiClient

# 指定输出路径
python -m utils.smart_capunit_generator "JSON数据解析工具" -o ./my_capunits/JsonParser.capunit

# 自定义作者和许可证
python -m utils.smart_capunit_generator "文件读写工具" -a "张三 <zhangsan@example.com>" -l "Apache-2.0"

# 指定自定义Schema文件
python -m utils.smart_capunit_generator "文本处理工具" -s ./custom_schema/capunit_schema.json
```

#### 2.2 代码调用示例
```python
from utils.smart_capunit_generator import SmartCapUnitGenerator

# 初始化生成器
generator = SmartCapUnitGenerator(
    schema_path="./metadata/capunit_schema.json",
    use_llm_optimize=True  # True启用LLM，False禁用
)

# 生成CapUnit数据
capunit_data = generator.generate_capunit_from_description(
    description="数据库连接池管理器，支持MySQL和PostgreSQL，自动重连和连接回收",
    cap_name="DatabasePoolManager",  # 可选，不指定则自动生成
    author="李四 <lisi@example.com>",
    license="MIT"
)

# 保存CapUnit文件
saved_path = generator.save_capunit(capunit_data, output_path="./capunits/DatabasePoolManager.capunit")
print(f"CapUnit文件已保存至：{saved_path}")
```

### 3. 参数说明
| 参数 | 简写 | 说明 | 必填 | 默认值 |
|------|------|------|------|--------|
| `description` | - | 能力单元的自然语言描述 | 是 | - |
| `--name` | `-n` | 能力单元名称（自动生成如果未指定） | 否 | 自动生成（大驼峰格式） |
| `--output` | `-o` | 输出文件路径 | 否 | `./capunits/<name>.capunit` |
| `--author` | `-a` | 作者信息 | 否 | `User <user@example.com>` |
| `--license` | `-l` | 许可证类型 | 否 | `MIT` |
| `--schema` | `-s` | CapUnit Schema文件路径 | 否 | `./metadata/capunit_schema.json` |
| `--no-llm` | - | 禁用LLM优化阶段，仅使用规则生成 | 否 | False |

### 4. 输出说明
#### 4.1 输出文件格式
生成的CapUnit文件为YAML格式，包含以下核心字段：
- 基础信息：名称、版本、作者、许可证、创建时间；
- 依赖信息：内置库、第三方依赖、开发依赖；
- 代码规范：PEP8、类型注解、日志、错误处理、测试覆盖率要求；
- 接口定义：类名、方法（参数/返回值/异常）、属性；
- 示例代码：场景化的使用示例；
- 测试用例：核心测试点描述。

#### 4.2 输出示例（数据库连接池）
生成的`DatabasePoolManager.capunit`文件包含：
- 自动生成`get_connection`/`release_connection`/`reconnect`等核心方法；
- 包含`max_connections`/`min_idle_connections`等连接池属性；
- 自动推断`DBUtils`/`PyMySQL`/`psycopg2-binary`等依赖；
- 生成可直接运行的连接池使用示例；
- 包含连接池专属测试用例（最大连接数限制、自动重连等）。

### 5. 常见问题
#### 5.1 LLM调用失败
- 检查`OPENAI_API_KEY`是否正确配置；
- 确保网络可访问通义千问API地址；
- 可添加`--no-llm`参数禁用LLM优化，仅使用规则生成。

#### 5.2 Schema验证失败
- 检查生成的类名是否符合大驼峰规范（首字母大写，仅字母数字）；
- 确保Schema文件路径正确，文件内容符合JSON Schema规范；
- 升级`jsonschema`库至最新版本：`pip install --upgrade jsonschema`。

#### 5.3 依赖缺失
- 运行时提示缺少依赖时，根据提示安装对应包；
- 数据库场景需额外安装`DBUtils`/`PyMySQL`/`psycopg2-binary`等依赖。

### 三、总结
1. **核心价值**：Smart CapUnit Generator通过规则+LLM双阶段策略，既保证了CapUnit文件的结构合规性，又提升了内容的领域专业性，大幅降低CapUnit编写成本；
2. **适用场景**：适用于数据库连接池、网络API、文件操作、数据解析等各类Python能力单元的快速生成；
3. **灵活扩展**：支持自定义Schema、禁用LLM、配置输出路径等，适配不同开发场景和需求。

使用示例
. 基本使用 

# 输出: FileProcessorTool.capunit (或类似名称)
python -m utils.smart_capunit_generator  "文本文件读写与单词统计工具，提供同步读写、单词统计、行数统计，统一异常处理，支持多种编码"

# 天气API客户端
python -m utils.smart_capunit_generator  "天气API客户端，获取当前天气信息" --name WeatherClient


# 数据库连接池
python -m utils.smart_capunit_generator "数据库连接池管理器，支持MySQL和PostgreSQL，自动重连和连接回收"

# 异步网页爬虫  
python -m utils.smart_capunit_generator "异步网页爬虫，支持并发抓取、自动重试、数据提取和存储" --no-llm

# JSON数据验证器
python -m utils.smart_capunit_generator  "JSON数据验证器，根据JSON Schema验证数据结构，提供详细的错误报告"
python -m utils.smart_capunit_generator "JSON数据验证器，根据JSON Schema验证数据结构，提供详细的错误报告" --name JsonValidator

# 文件压缩工具
python -m utils.smart_capunit_generator "文件压缩工具，支持多种压缩格式，提供压缩和解压缩功能"

# 日志记录器
python -m utils.smart_capunit_generator "日志记录器，支持多种日志级别，提供日志格式化、文件输出和远程日志传输"

# 网络请求库读取并解析JSON配置文件"
python -m utils.smart_capunit_generator "网络请求库读取并解析JSON配置文件，支持多种HTTP方法，提供请求参数设置和响应处理"

pytest ./generated/test_Dbcon.py -v
python cli.py generate capunits/Dbcon.capunit --schema metadata/capunit_schema.json

python cli.py generate capunits/FileIoTool.capunit --schema metadata/capunit_schema.json
