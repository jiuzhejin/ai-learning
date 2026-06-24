# Day5 实验0：测试可用模型
# 先确认 OFOX 代理支持哪些模型

import anthropic

OFOX_API_KEY = "sk-of-hkMVQyFAnhLReadYGfHPuBnIaJwYNFUitdOkUdSUiAYTdiXtXWmjRfBjGiQldvwY"

client = anthropic.Anthropic(
    api_key=OFOX_API_KEY,
    base_url="https://api.ofox.io/anthropic",
)

models = [
    "claude-sonnet-4-6-20250627",
    "claude-haiku-4-5-20251001",
    "claude-opus-4-20250514",
]

for model in models:
    try:
        response = client.messages.create(
            model=model,
            max_tokens=10,
            messages=[{"role": "user", "content": "Hi"}],
        )
        print(f"✅ {model}: {response.usage.input_tokens} in / {response.usage.output_tokens} out")
    except Exception as e:
        print(f"❌ {model}: {e}")
