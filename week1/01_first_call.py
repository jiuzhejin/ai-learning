"""
Day 1: 第一次调用 Anthropic API
学习目标：理解 API 请求结构 —— model, messages, max_tokens
"""

import os
import anthropic

# 从自定义环境变量读取 key 和 base_url
base_url = os.environ.get("OFOX_ANTHROPIC_BASE_URL", "").rstrip("/")
if base_url.endswith("/v1"):
    base_url = base_url[:-3]

client = anthropic.Anthropic(
    api_key=os.environ.get("OFOX_ANTHROPIC_API_KEY"),
    base_url=base_url,
    timeout=120,
)

# 最基本的 API 调用
message = client.messages.create(
    model="claude-sonnet-4-6-20250514",  # 通过网关调用
    max_tokens=256,                       # 最多返回 256 个 token
    messages=[
        {"role": "user", "content": "用一句话解释什么是 API"}
    ],
)

# 打印完整响应对象，观察结构
print("=== 完整响应 ===")
print(message)
print()

# 提取回答内容
print("=== 回答内容 ===")
print(message.content[0].text)
print()

# 查看 token 用量
print("=== Token 用量 ===")
print(f"输入 token: {message.usage.input_tokens}")
print(f"输出 token: {message.usage.output_tokens}")
print(f"模型: {message.model}")
print(f"停止原因: {message.stop_reason}")
