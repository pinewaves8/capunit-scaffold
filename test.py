import os
from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()

# 初始化客户端
client = OpenAI(
    api_key=os.getenv("OPENAI_API_KEY"),
    base_url=os.getenv("OPENAI_API_BASE", "https://dashscope.aliyuncs.com/compatible-mode/v1"),
    default_headers={"User-Agent": "Test/1.0"}
)

# 测试调用
try:
    response = client.chat.completions.create(
        model="qwen-plus",
        messages=[{"role": "user", "content": "你好，请输出 hello world"}],
        timeout=30
    )
    print("✅ LLM 调用成功！响应：", response.choices[0].message.content)
except Exception as e:
    print(f"❌ LLM 调用失败：{e}")