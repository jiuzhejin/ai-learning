# Day1: 跑通第一次 LLM API 调用
# 通过 OFOX 代理调用 Anthropic 和 OpenAI

import anthropic
from openai import OpenAI

OFOX_API_KEY = "sk-of-hkMVQyFAnhLReadYGfHPuBnIaJwYNFUitdOkUdSUiAYTdiXtXWmjRfBjGiQldvwY"

# --- Anthropic (via OFOX proxy) ---
anthropic_client = anthropic.Anthropic(
    api_key=OFOX_API_KEY,
    base_url="https://api.ofox.io/anthropic",
)
message = anthropic_client.messages.create(
    model="claude-sonnet-4-6-20250627",
    max_tokens=1024,
    messages=[{"role": "user", "content": "用一句话解释什么是 API"}],
)
print("=== Anthropic ===")
print(message.content[0].text)
print(f"Token usage: input={message.usage.input_tokens}, output={message.usage.output_tokens}")
print()

# --- OpenAI (via OFOX proxy) ---
openai_client = OpenAI(
    api_key=OFOX_API_KEY,
    base_url="https://api.ofox.io/v1",
)
response = openai_client.chat.completions.create(
    model="gpt-4o",
    messages=[{"role": "user", "content": "用一句话解释什么是 API"}],
)
print("=== OpenAI ===")
print(response.choices[0].message.content)
if response.usage:
    print(f"Token usage: input={response.usage.prompt_tokens}, output={response.usage.completion_tokens}")
