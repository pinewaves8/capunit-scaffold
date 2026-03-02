import os
import json
from pathlib import Path
from dotenv import load_dotenv
from openai import OpenAI
from colorama import Fore, Style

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

        # 核心配置校验（提前拦截无效配置）
        if not self.api_key:
            raise RuntimeError(
                "❌ 未配置 OPENAI_API_KEY！\n"
                "请在 .env 文件中填写阿里云 DashScope API Key（不是 AccessKey）"
            )

        # 初始化 LLM 客户端（添加阿里云兼容请求头）
        self.client = OpenAI(
            api_key=self.api_key,
            base_url=self.base_url,
            default_headers={
                "User-Agent": "CapUnitGenerator/1.0",
                "Content-Type": "application/json"
            }
        )

    def _build_prompt(self, capunit_data: dict) -> str:
        """构建 LLM 生成提示词（严格遵循 CapUnit 规范）"""
        base_prompt = f"""
你是一个专业的 Python 工程师，需要根据 CapUnit 规范生成工业级 Python 代码。
请严格按照以下要求生成代码：

### 核心规则
1. 代码必须符合 PEP 8 规范，包含完整的类型注解（PEP 484）
2. 类/方法必须包含详细的文档字符串（PEP 257），支持 Markdown
3. 严格按照 CapUnit 中定义的 `interface` 生成类、方法、参数、返回值
4. 异常处理级别: {capunit_data['code_standards']['error_handling']}
5. 必须添加标准 logging 日志（如果 code_standards.logging 为 true）
6. 支持的 Python 版本: {capunit_data['python_version']}
7. 生成的文件包括：
   - 主文件: {capunit_data['name']}.py
   - 测试文件: test_{capunit_data['name']}.py
   - 文档文件: {capunit_data['name']}.md

### CapUnit 元数据
{json.dumps(capunit_data, ensure_ascii=False, indent=2)}

### 输出格式要求（必须严格遵守）
1. 主文件代码：用 ```python 包裹，仅包含主文件内容
2. 测试文件代码：紧跟主文件，用 ```python 包裹，仅包含测试文件内容
3. 文档文件内容：紧跟测试文件，用 ```markdown 包裹，仅包含文档内容
4. 不要添加任何额外解释、标题、备注，只输出代码/文档内容
"""

        # 根据 status 调整生成规则
        status = capunit_data["status"]
        status_prompt = ""
        if status == "planning":
            status_prompt = "\n### 状态特殊规则（planning）\n仅生成类/方法骨架，所有方法体抛出 NotImplementedError 并添加 # TODO 注释"
        elif status == "developing":
            status_prompt = "\n### 状态特殊规则（developing）\n生成核心逻辑，未完成部分标注 # TODO，包含基础异常捕获"
        elif status == "testing":
            status_prompt = "\n### 状态特殊规则（testing）\n生成完整逻辑 + pytest 测试用例，添加 # 待测试 注释"
        elif status == "completed":
            status_prompt = "\n### 状态特殊规则（completed）\n生成优化后的完整代码（含参数校验、日志）+ 100% 覆盖的 pytest 测试用例"
        elif status == "deprecated":
            status_prompt = "\n### 状态特殊规则（deprecated）\n生成代码 + warnings.warn 弃用警告，并标注替代方案"

        return base_prompt + status_prompt

    def extract_code_block(self, content: str, lang: str) -> str:
        """从 LLM 响应中提取指定语言的代码块（鲁棒版）"""
        start_marker = f"```{lang}"
        end_marker = "```"
        
        # 查找起始标记
        start_idx = content.find(start_marker)
        if start_idx == -1:
            raise ValueError(f"❌ 未找到 {lang} 代码块（内容片段：{content[:200]}...）")
        
        # 查找结束标记（从起始标记后开始）
        start_idx += len(start_marker)
        end_idx = content.find(end_marker, start_idx)
        if end_idx == -1:
            raise ValueError(f"❌ 未找到 {lang} 代码块结束标记（内容片段：{content[start_idx:start_idx+200]}...）")
        
        # 去除首尾空白（保留代码内部格式）
        return content[start_idx:end_idx].strip()

    def extract_nth_code_block(self, content: str, lang: str, n: int) -> str:
        """提取第 n 个指定语言的代码块（解决多代码块提取问题）"""
        start_marker = f"```{lang}"
        # 分割所有代码块
        blocks = content.split(start_marker)
        # 第 0 个是标记前的内容，第 1 个是第一个代码块，第 n 个是目标
        if len(blocks) < n + 1:
            raise ValueError(
                f"❌ 仅找到 {len(blocks)-1} 个 {lang} 代码块，无法提取第 {n} 个\n"
                f"响应内容片段：{content[:500]}..."
            )
        # 提取第 n 个代码块（并截断结束标记）
        block_content = blocks[n].split("```")[0].strip()
        if not block_content:
            raise ValueError(f"❌ 第 {n} 个 {lang} 代码块为空")
        return block_content

    def generate(self, capunit_data: dict) -> None:
        """生成代码并保存到文件（修复版）"""
        capunit_name = capunit_data["name"]
        print(Fore.BLUE + f"\n🚀 开始生成 {capunit_name} 代码...")

        # 构建提示词
        prompt = self._build_prompt(capunit_data)

        # 调用 LLM（添加超时 + 详细异常）
        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[{"role": "user", "content": prompt}],
                temperature=0.2,
                max_tokens=4000,
                timeout=60  # 超时保护
            )
            llm_content = response.choices[0].message.content
            if not llm_content:
                raise ValueError("LLM 返回空内容")
        except Exception as e:
            error_type = type(e).__name__
            error_msg = f"❌ LLM 调用失败: {error_type} - {str(e)}"
            # 针对性提示
            if "authentication" in error_msg.lower() or "401" in error_msg:
                error_msg += "\n💡 可能原因：API Key 无效/过期/无权限，请检查 DashScope 密钥"
            elif "429" in error_msg:
                error_msg += "\n💡 可能原因：API 调用频率超限，请稍后重试或提升配额"
            elif "timeout" in error_msg:
                error_msg += "\n💡 可能原因：网络超时，请检查代理/防火墙配置"
            raise RuntimeError(error_msg)

        # 提取并保存文件（修复测试文件提取逻辑）
        try:
            # 1. 主文件（第 1 个 python 代码块）
            main_code = self.extract_nth_code_block(llm_content, "python", 1)
            main_file = self.output_dir / f"{capunit_name}.py"
            with open(main_file, "w", encoding="utf-8") as f:
                f.write(main_code)
            print(Fore.GREEN + f"✅ 主文件生成完成: {main_file}")

            # 2. 测试文件（第 2 个 python 代码块）
            test_code = self.extract_nth_code_block(llm_content, "python", 2)
            test_file = self.output_dir / f"test_{capunit_name}.py"
            with open(test_file, "w", encoding="utf-8") as f:
                f.write(test_code)
            print(Fore.GREEN + f"✅ 测试文件生成完成: {test_file}")

            # 3. 文档文件（第 1 个 markdown 代码块）
            doc_content = self.extract_nth_code_block(llm_content, "markdown", 1)
            doc_file = self.output_dir / f"{capunit_name}.md"
            with open(doc_file, "w", encoding="utf-8") as f:
                f.write(doc_content)
            print(Fore.GREEN + f"✅ 文档文件生成完成: {doc_file}")

            print(Fore.CYAN + f"\n🎉 {capunit_name} 所有文件生成完成！输出目录：{self.output_dir}")

        except IndexError as e:
            raise RuntimeError(
                f"❌ 代码块索引越界！LLM 返回的代码块数量不足\n"
                f"响应内容：{llm_content[:1000]}..."
            )
        except Exception as e:
            raise RuntimeError(
                f"❌ 代码提取/保存失败: {type(e).__name__} - {str(e)}\n"
                f"LLM 响应片段：{llm_content[:500]}..."
            )

# 测试代码（可选：直接运行该文件验证）
# if __name__ == "__main__":
#     try:
#         generator = CapUnitGenerator()
#         # 测试 CapUnit 数据（示例）
#         test_capunit = {
#             "name": "TestProcessor",
#             "status": "completed",
#             "python_version": "3.9+",
#             "code_standards": {
#                 "error_handling": "full",
#                 "logging": True
#             },
#             "interface": {
#                 "class_name": "TestProcessor",
#                 "methods": [
#                     {
#                         "name": "process",
#                         "params": [{"name": "data", "type": "str"}],
#                         "return_type": "bool"
#                     }
#                 ]
#             }
#         }
#         generator.generate(test_capunit)
#     except Exception as e:
#         print(Fore.RED + f"❌ 测试失败：{e}")
#         raise
    
if __name__ == "__main__":
    try:
        generator = CapUnitGenerator()
        # 硬编码极简版 FileProcessor 配置
        capunit_data = {
            "name": "FileProcessor",
            "version": "1.0.0",
            "python_version": ">=3.8,<3.14",
            "description": "极简文件读写工具",
            "status": "completed",
            "code_standards": {
                "pep8": True,
                "typing": True,
                "logging": True,
                "error_handling": "basic"
            },
            "interface": {
                "class_name": "FileProcessor",
                "doc": "极简文件读写工具，仅支持文本文件的读/写",
                "methods": [
                    {
                        "name": "__init__",
                        "description": "初始化文件路径",
                        "parameters": [
                            {
                                "name": "file_path",
                                "type": "str",
                                "required": True
                            }
                        ],
                        "returns": {"type": "None"}
                    },
                    {
                        "name": "read",
                        "description": "读取文件内容",
                        "parameters": [],
                        "returns": {"type": "str"},
                        "raises": [{"exception": "FileNotFoundError"}]
                    },
                    {
                        "name": "write",
                        "description": "写入文件内容",
                        "parameters": [
                            {
                                "name": "content",
                                "type": "str",
                                "required": True
                            }
                        ],
                        "returns": {"type": "bool"}
                    }
                ]
            }
        }
        generator.generate(capunit_data)
    except Exception as e:
        print(f"生成失败：{e}")