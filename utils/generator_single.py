import os
import json
import time
from pathlib import Path
from dotenv import load_dotenv
from openai import OpenAI, APITimeoutError  # 新增：导入超时异常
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

    def _build_prompt(self, capunit_data: dict) -> str:
        """构建 LLM 生成提示词（逻辑不变）"""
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

### 输出格式要求
1. 先输出主文件代码（```python 包裹）
2. 再输出测试文件代码（```python 包裹）
3. 最后输出文档文件内容（```markdown 包裹）
4. 不要添加额外解释，只输出代码/文档内容
"""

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
        """从 LLM 响应中提取指定语言的代码块（逻辑不变）"""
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

    def generate(self, capunit_data: dict) -> None:
        """生成代码并保存到文件（新增重试机制）"""
        capunit_name = capunit_data["name"]
        print(Fore.BLUE + f"\n🚀 开始生成 {capunit_name} 代码...")

        # 构建提示词
        prompt = self._build_prompt(capunit_data)

        # 调用 LLM（新增重试机制）
        max_retries = 3  # 最多重试3次
        retry_count = 0
        llm_content = None
        while retry_count < max_retries:
            try:
                response = self.client.chat.completions.create(
                    model=self.model,
                    messages=[{"role": "user", "content": prompt}],
                    temperature=0.2,
                    max_tokens=4000
                )
                llm_content = response.choices[0].message.content
                print(Fore.CYAN + "LLM 输出预览:\n" + llm_content[:500] + "...")
                break  # 成功则退出重试
            except APITimeoutError:
                retry_count += 1
                print(Fore.YELLOW + f"⚠️ LLM 调用超时，正在重试（{retry_count}/{max_retries}）...")
                time.sleep(2)  # 重试前等待2秒
            except Exception as e:
                raise RuntimeError(f"LLM 调用失败: {e}")
        
        if llm_content is None:
            raise RuntimeError(f"LLM 调用超时，重试 {max_retries} 次后仍失败")

                # 提取并保存文件（修复版）
        try:
            # 找到所有代码块
            parts = llm_content.split("```")

            python_blocks = []
            markdown_blocks = []

            i = 1
            while i < len(parts):
                block = parts[i]
                if block.startswith("python"):
                    code = block[len("python"):].strip()
                    python_blocks.append(code)
                elif block.startswith("markdown"):
                    code = block[len("markdown"):].strip()
                    markdown_blocks.append(code)
                # 注意：跳过语言标识后的代码内容（下一个 part 是代码，再下一个是结束或新块）
                i += 2  # 每个代码块占两个 split 部分：语言标识 + 内容

            if len(python_blocks) < 2:
                raise ValueError(f"期望至少 2 个 python 代码块（主文件 + 测试文件），实际找到 {len(python_blocks)} 个")
            if len(markdown_blocks) < 1:
                raise ValueError(f"期望至少 1 个 markdown 代码块，实际找到 {len(markdown_blocks)} 个")

            main_code = python_blocks[0]
            test_code = python_blocks[1]
            doc_content = markdown_blocks[0]

            # 保存主文件
            main_file = self.output_dir / f"{capunit_name}.py"
            with open(main_file, "w", encoding="utf-8") as f:
                f.write(main_code)
            print(Fore.GREEN + f"✅ 主文件生成完成: {main_file}")

            # 保存测试文件
            test_file = self.output_dir / f"test_{capunit_name}.py"
            with open(test_file, "w", encoding="utf-8") as f:
                f.write(test_code)
            print(Fore.GREEN + f"✅ 测试文件生成完成: {test_file}")

            # 保存文档
            doc_file = self.output_dir / f"{capunit_name}.md"
            with open(doc_file, "w", encoding="utf-8") as f:
                f.write(doc_content)
            print(Fore.GREEN + f"✅ 文档文件生成完成: {doc_file}")

        except Exception as e:
            raise RuntimeError(f"代码提取/保存失败: {e}")