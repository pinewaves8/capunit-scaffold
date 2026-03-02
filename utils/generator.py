import os
import json
import time
import ast
import hashlib
from pathlib import Path
from dotenv import load_dotenv
from openai import OpenAI, APITimeoutError, APIError, APIConnectionError, RateLimitError
from colorama import Fore, Style
import httpx

# 加载环境变量
load_dotenv()

class CapUnitGenerator:
    """CapUnit 代码生成器（基于 LLM）"""
    
    def __init__(self):
        """初始化生成器，加载 LLM 配置"""
        self.api_key = os.getenv("OPENAI_API_KEY")
        self.model = os.getenv("OPENAI_MODEL", "qwen-plus")
        self.base_url = os.getenv(
                "OPENAI_API_BASE",
                "https://dashscope.aliyuncs.com/compatible-mode/v1")
        self.output_dir = Path(os.getenv("DEFAULT_OUTPUT_DIR", "./generated"))
        self.output_dir.mkdir(exist_ok=True)

        # 初始化 LLM 客户端（新增超时配置）
        self.client = OpenAI(
            api_key=self.api_key,
            base_url=self.base_url if self.base_url else None,
            timeout=httpx.Timeout(
                300.0,      # 总体超时：5 分钟
                read=240.0, # 读取超时：4 分钟（模型思考 + 输出）
                write=10.0, # 写入超时：10 秒（一般请求体不大）
                connect=10.0, # 连接超时：10 秒
            )
        )

    def _get_core_metadata(self, capunit_data: dict) -> dict:
        """提取CapUnit核心元数据，减少提示词冗余"""
        # 严格遵循Python PEP8规范：模块名小写，类名大驼峰
        class_name = capunit_data["name"]
        module_name = class_name.lower()  # 如 FileProcessor → fileprocessor
        # 主文件名 = 模块名 + .py（小写）
        main_file_name = f"{module_name}.py"
        # 测试文件名 = test_ + 模块名 + .py（小写）
        test_file_name = f"test_{module_name}.py"
        # 文档文件名 = 模块名 + .md（小写，可选）
        doc_file_name = f"{module_name}.md"
        
        return {
            "class_name": class_name,       # 类名（大驼峰）FileProcessor
            "module_name": module_name,     # 模块名（小写）fileprocessor
            "main_file_name": main_file_name, # 主文件名 fileprocessor.py
            "test_file_name": test_file_name, # 测试文件名 test_fileprocessor.py
            "doc_file_name": doc_file_name,   # 文档文件名 fileprocessor.md
            "interface": capunit_data["interface"],
            "status": capunit_data["status"],
            "code_standards": capunit_data["code_standards"],
            "python_version": capunit_data["python_version"]
        }

    def _build_main_prompt(self, capunit_data: dict) -> str:
        """构建主文件生成专属提示词（修复文件名/模块名规则）"""
        core_metadata = self._get_core_metadata(capunit_data)
        base_prompt = f"""
你是一个专业的 Python 工程师，需要根据 CapUnit 规范生成工业级 Python 主文件代码。
请严格按照以下要求生成代码：

### 核心规则
1. 代码必须符合 PEP 8 规范，包含完整的类型注解（PEP 484）
2. 类/方法必须包含详细的文档字符串（PEP 257），支持 Markdown
3. 严格按照 CapUnit 中定义的 `interface` 生成类、方法、参数、返回值
4. 异常处理级别: {core_metadata['code_standards']['error_handling']}
5. 必须添加标准 logging 日志（如果 code_standards.logging 为 true）
6. 支持的 Python 版本: {core_metadata['python_version']}
7. 核心类名必须为 {core_metadata['class_name']}（大驼峰），保存在 {core_metadata['main_file_name']} 文件中
8. 模块名（导入时使用）就是文件名（不含.py）：{core_metadata['module_name']}（小写）

### CapUnit 核心元数据
{json.dumps(core_metadata, ensure_ascii=False, indent=2)}

### 输出格式要求
1. 仅输出主文件代码，使用 ```python 包裹
2. 不要添加额外解释，只输出代码内容
"""

        status = core_metadata["status"]
        status_prompt = ""
        if status == "planning":
            status_prompt = "\n### 状态特殊规则（planning）\n仅生成类/方法骨架，所有方法体抛出 NotImplementedError 并添加 # TODO 注释"
        elif status == "developing":
            status_prompt = "\n### 状态特殊规则（developing）\n生成核心逻辑，未完成部分标注 # TODO，包含基础异常捕获"
        elif status == "testing":
            status_prompt = "\n### 状态特殊规则（testing）\n生成完整逻辑，添加 # 待测试 注释"
        elif status == "completed":
            status_prompt = "\n### 状态特殊规则（completed）\n生成优化后的完整代码（含参数校验、日志）"
        elif status == "deprecated":
            status_prompt = "\n### 状态特殊规则（deprecated）\n生成代码 + warnings.warn 弃用警告，并标注替代方案"

        return base_prompt + status_prompt

    def _build_test_prompt(self, capunit_data: dict) -> str:
        """构建测试文件生成专属提示词（修复导入规则）"""
        core_metadata = self._get_core_metadata(capunit_data)
        base_prompt = f"""
你是一个专业的 Python 测试工程师，需要根据 CapUnit 规范生成 pytest 测试文件。
请严格按照以下要求生成测试代码：

### 核心规则
1. 测试代码必须符合 PEP 8 规范，包含完整的类型注解
2. 测试方法必须包含详细的文档字符串，说明测试场景
3. 严格覆盖 CapUnit 中定义的所有接口方法
4. 支持的 Python 版本: {core_metadata['python_version']}
5. 测试文件命名：{core_metadata['test_file_name']}（小写）
6. 必须从 {core_metadata['module_name']} 模块导入 {core_metadata['class_name']} 类（即 from {core_metadata['module_name']} import {core_metadata['class_name']}）
7. 核心测试方法必须命名为 test_{core_metadata['class_name']}，且包含对 {core_metadata['class_name']} 类所有方法的测试
8. 所有测试方法必须以 test_ 开头，符合 pytest 命名规范

### CapUnit 核心元数据
{json.dumps(core_metadata, ensure_ascii=False, indent=2)}

### 输出格式要求
1. 仅输出测试文件代码，使用 ```python 包裹
2. 不要添加额外解释，只输出代码内容
"""

        status = core_metadata["status"]
        status_prompt = ""
        if status == "planning":
            status_prompt = "\n### 状态特殊规则（planning）\n仅生成测试类/方法骨架，所有测试方法体抛出 NotImplementedError 并添加 # TODO 注释"
        elif status == "developing":
            status_prompt = "\n### 状态特殊规则（developing）\n生成核心逻辑的测试用例，未完成部分标注 # TODO"
        elif status == "testing":
            status_prompt = "\n### 状态特殊规则（testing）\n生成完整的 pytest 测试用例，覆盖正常/异常场景，添加 # 待测试 注释"
        elif status == "completed":
            status_prompt = "\n### 状态特殊规则（completed）\n生成 100% 覆盖的 pytest 测试用例，包含参数化、边界值测试"
        elif status == "deprecated":
            status_prompt = "\n### 状态特殊规则（deprecated）\n生成弃用接口的测试用例，并标注该接口已弃用"

        return base_prompt + status_prompt

    def _build_doc_prompt(self, capunit_data: dict) -> str:
        """构建文档文件生成专属提示词"""
        core_metadata = self._get_core_metadata(capunit_data)
        base_prompt = f"""
你是一个专业的技术文档工程师，需要根据 CapUnit 规范生成 Markdown 格式的技术文档。
请严格按照以下要求生成文档：

### 核心规则
1. 文档结构清晰，包含：接口说明、使用示例、参数说明、返回值说明、异常说明
2. 严格按照 CapUnit 中定义的 `interface` 生成文档内容
3. 文档语言为中文，通俗易懂，符合技术文档规范
4. 文档中必须正确引用：
   - 类名：{core_metadata['class_name']}（大驼峰）
   - 模块名：{core_metadata['module_name']}（小写）
   - 主文件：{core_metadata['main_file_name']}
   - 测试文件：{core_metadata['test_file_name']}

### CapUnit 核心元数据
{json.dumps(core_metadata, ensure_ascii=False, indent=2)}

### 输出格式要求
1. 仅输出 Markdown 文档内容，使用 ```markdown 包裹
2. 不要添加额外解释，只输出文档内容
"""

        status = core_metadata["status"]
        status_prompt = ""
        if status == "planning":
            status_prompt = "\n### 状态特殊规则（planning）\n仅生成文档骨架，未完成部分标注 # TODO 注释"
        elif status == "developing":
            status_prompt = "\n### 状态特殊规则（developing）\n生成核心功能文档，未完成部分标注 # TODO"
        elif status == "testing":
            status_prompt = "\n### 状态特殊规则（testing）\n生成完整文档，添加测试注意事项"
        elif status == "completed":
            status_prompt = "\n### 状态特殊规则（completed）\n生成完整、优化的技术文档，包含最佳实践"
        elif status == "deprecated":
            status_prompt = "\n### 状态特殊规则（deprecated）\n标注接口已弃用，说明替代方案"

        return base_prompt + status_prompt

    def _get_dynamic_max_tokens(self, capunit_data: dict, file_type: str) -> int:
        """根据CapUnit状态和文件类型动态调整max_tokens"""
        core_metadata = self._get_core_metadata(capunit_data)
        status = core_metadata["status"]
        # 基础token配置
        token_map = {
            "planning": {"main": 2000, "test": 1500, "doc": 1000},
            "developing": {"main": 4000, "test": 2000, "doc": 1500},
            "testing": {"main": 5000, "test": 3000, "doc": 2000},
            "completed": {"main": 8000, "test": 4000, "doc": 2500},
            "deprecated": {"main": 3000, "test": 1500, "doc": 1500}
        }
        return token_map.get(status, token_map["developing"]).get(file_type, 4000)

    def _call_llm(self, prompt: str, capunit_data: dict, file_type: str) -> str:
        """通用LLM调用方法，包含重试机制和动态max_tokens"""
        max_retries = 3
        retry_count = 0
        max_tokens = self._get_dynamic_max_tokens(capunit_data, file_type)
        
        while retry_count < max_retries:
            try:
                response = self.client.chat.completions.create(
                    model=self.model,
                    messages=[{"role": "user", "content": prompt}],
                    temperature=0.2,
                    max_tokens=max_tokens
                )
                content = response.choices[0].message.content
                print(Fore.CYAN + f"✅ {file_type}文件 LLM 调用成功，输出预览:\n" + content[:300] + "...")
                return content
            except APITimeoutError:
                retry_count += 1
                wait_time = 2 ** retry_count  # 指数退避
                print(Fore.YELLOW + f"⚠️ {file_type}文件 LLM 调用超时，正在重试（{retry_count}/{max_retries}），等待{wait_time}秒...")
                time.sleep(wait_time)
            except (APIError, APIConnectionError, RateLimitError) as e:
                retry_count += 1
                wait_time = 2 ** retry_count
                print(Fore.YELLOW + f"⚠️ {file_type}文件 LLM 调用失败: {e}，正在重试（{retry_count}/{max_retries}），等待{wait_time}秒...")
                time.sleep(wait_time)
            except Exception as e:
                raise RuntimeError(f"{file_type}文件 LLM 调用非重试类错误: {e}")
        
        raise RuntimeError(f"{file_type}文件 LLM 调用超时，重试 {max_retries} 次后仍失败")

    def extract_code_block(self, content: str, lang: str) -> str:
        """从 LLM 响应中提取指定语言的代码块"""
        start_marker = f"```{lang}"
        end_marker = "```"
        
        start_idx = content.find(start_marker)
        if start_idx == -1:
            raise ValueError(f"未找到 {lang} 代码块")
        
        start_idx += len(start_marker)
        end_idx = content.find(end_marker, start_idx)
        if end_idx == -1:
            raise ValueError(f"未找到 {lang} 代码块结束标记")
        
        return content[start_idx:end_idx].strip()

    def validate_python_syntax(self, code: str, file_type: str) -> bool:
        """校验Python代码语法合法性"""
        try:
            ast.parse(code)
            return True
        except SyntaxError as e:
            print(Fore.RED + f"❌ {file_type}文件 Python 语法错误: {e}")
            return False

    def validate_main_code_semantics(self, code: str, capunit_data: dict) -> bool:
        """校验主文件代码语义完整性"""
        core_metadata = self._get_core_metadata(capunit_data)
        status = core_metadata["status"]
        class_name = core_metadata["class_name"]
        
        # 基础校验：包含类定义（deprecated状态除外）
        if status != "deprecated" and f"class {class_name}" not in code:
            print(Fore.RED + f"❌ 主文件未找到核心类 {class_name}")
            return False
        
        # 状态规则校验
        if status == "planning":
            if "NotImplementedError" not in code or "# TODO" not in code:
                print(Fore.RED + "❌ planning状态主文件未抛出NotImplementedError或缺少TODO注释")
                return False
        elif status == "deprecated":
            if "warnings.warn" not in code:
                print(Fore.RED + "❌ deprecated状态主文件未添加弃用警告")
                return False
        
        # 日志配置校验（如果开启）
        if core_metadata["code_standards"]["logging"] and "logging" not in code:
            print(Fore.RED + "❌ 开启日志配置但代码中未包含logging模块")
            return False
        
        return True

    def validate_test_code_semantics(self, code: str, capunit_data: dict) -> bool:
        """优化测试文件语义校验逻辑（确保导入和方法名正确）"""
        core_metadata = self._get_core_metadata(capunit_data)
        class_name = core_metadata["class_name"]
        module_name = core_metadata["module_name"]
        test_method_base = f"test_{class_name}"
        
        # 1. 校验pytest导入（planning状态除外）
        if core_metadata["status"] != "planning" and "import pytest" not in code:
            print(Fore.RED + "❌ 测试文件未导入pytest模块")
            return False
        
        # 2. 校验类导入语句（确保模块名和类名正确）
        import_statement = f"from {module_name} import {class_name}"
        # 兼容多种导入写法（如带空格、换行、别名）
        valid_imports = [
            import_statement in code,
            f"import {module_name}" in code and f"{module_name}.{class_name}" in code,
            f"from {module_name} import *" in code
        ]
        if not any(valid_imports) and core_metadata["status"] != "planning":
            print(Fore.RED + f"❌ 测试文件未正确导入 {class_name} 类（应使用：{import_statement}）")
            return False
        
        # 3. 校验核心测试方法（兼容扩展命名）
        test_method_found = any([
            line.strip().startswith(test_method_base) 
            for line in code.split("\n") 
            if line.strip().startswith("def ")
        ])
        if not test_method_found and core_metadata["status"] != "planning":
            # 宽松匹配：只要有test_开头且包含类名的方法
            loose_match = class_name.lower() in code.lower() and any(
                line.strip().startswith("def test_") 
                for line in code.split("\n")
            )
            if not loose_match:
                print(Fore.RED + f"❌ 测试文件未找到核心测试方法（应包含 {test_method_base} 或其扩展，如 {test_method_base}_read_file）")
                return False
        
        return True

    def generate_main_file(self, capunit_data: dict) -> str:
        """生成并校验主文件代码"""
        prompt = self._build_main_prompt(capunit_data)
        llm_content = self._call_llm(prompt, capunit_data, "主")
        main_code = self.extract_code_block(llm_content, "python")
        
        # 语法+语义校验
        if not self.validate_python_syntax(main_code, "主"):
            raise ValueError("主文件代码语法校验失败")
        if not self.validate_main_code_semantics(main_code, capunit_data):
            raise ValueError("主文件代码语义校验失败")
        
        return main_code

    def generate_test_file(self, capunit_data: dict) -> str:
        """生成并校验测试文件代码"""
        prompt = self._build_test_prompt(capunit_data)
        llm_content = self._call_llm(prompt, capunit_data, "测试")
        test_code = self.extract_code_block(llm_content, "python")
        
        # 语法+语义校验
        if not self.validate_python_syntax(test_code, "测试"):
            raise ValueError("测试文件代码语法校验失败")
        if not self.validate_test_code_semantics(test_code, capunit_data):
            raise ValueError("测试文件代码语义校验失败")
        
        return test_code

    def generate_doc_file(self, capunit_data: dict) -> str:
        """生成并校验文档文件内容"""
        prompt = self._build_doc_prompt(capunit_data)
        llm_content = self._call_llm(prompt, capunit_data, "文档")
        doc_content = self.extract_code_block(llm_content, "markdown")
        
        # 文档基础校验
        core_metadata = self._get_core_metadata(capunit_data)
        if core_metadata["class_name"] not in doc_content:
            print(Fore.RED + f"❌ 文档文件未包含核心类名 {core_metadata['class_name']}")
            raise ValueError("文档文件语义校验失败")
        
        return doc_content

    def generate(self, capunit_data: dict) -> None:
        """主生成方法：分三次调用LLM生成所有文件（修复文件名）"""
        core_metadata = self._get_core_metadata(capunit_data)
        class_name = core_metadata["class_name"]
        print(Fore.BLUE + f"\n🚀 开始生成 {class_name} 相关文件...")

        try:
            # 1. 生成主文件（小写文件名）
            print(Fore.BLUE + "\n📄 生成主文件...")
            main_code = self.generate_main_file(capunit_data)
            main_file = self.output_dir / core_metadata["main_file_name"]  # fileprocessor.py
            with open(main_file, "w", encoding="utf-8") as f:
                f.write(main_code)
            print(Fore.GREEN + f"✅ 主文件生成完成: {main_file}")

            # 2. 生成测试文件（小写文件名）
            print(Fore.BLUE + "\n🧪 生成测试文件...")
            test_code = self.generate_test_file(capunit_data)
            test_file = self.output_dir / core_metadata["test_file_name"]  # test_fileprocessor.py
            with open(test_file, "w", encoding="utf-8") as f:
                f.write(test_code)
            print(Fore.GREEN + f"✅ 测试文件生成完成: {test_file}")

            # 3. 生成文档文件（小写文件名）
            print(Fore.BLUE + "\n📖 生成文档文件...")
            doc_content = self.generate_doc_file(capunit_data)
            doc_file = self.output_dir / core_metadata["doc_file_name"]  # fileprocessor.md
            with open(doc_file, "w", encoding="utf-8") as f:
                f.write(doc_content)
            print(Fore.GREEN + f"✅ 文档文件生成完成: {doc_file}")

            print(Fore.GREEN + f"\n🎉 {class_name} 所有文件生成完成！")
            print(Fore.CYAN + f"📁 生成文件列表：")
            print(Fore.CYAN + f"   - 主文件：{main_file}")
            print(Fore.CYAN + f"   - 测试文件：{test_file}")
            print(Fore.CYAN + f"   - 文档文件：{doc_file}")

        except Exception as e:
            raise RuntimeError(f"文件生成失败: {e}")

# 测试示例（可选）
if __name__ == "__main__":
    # 示例CapUnit数据
    sample_capunit = {
        "name": "FileProcessor",
        "interface": {
            "methods": [
                {
                    "name": "read_file",
                    "params": [{"name": "file_path", "type": "str"}],
                    "return_type": "str"
                },
                {
                    "name": "write_file",
                    "params": [{"name": "file_path", "type": "str"}, {"name": "content", "type": "str"}],
                    "return_type": "bool"
                }
            ]
        },
        "status": "completed",
        "code_standards": {
            "error_handling": "strict",
            "logging": True
        },
        "python_version": "3.10"
    }
    
    generator = CapUnitGenerator()
    try:
        generator.generate(sample_capunit)
    except Exception as e:
        print(Fore.RED + f"生成失败: {e}")