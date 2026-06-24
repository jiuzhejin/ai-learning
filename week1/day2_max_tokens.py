# Day2 实验1: max_tokens 参数效果

import anthropic

OFOX_API_KEY = "sk-of-hkMVQyFAnhLReadYGfHPuBnIaJwYNFUitdOkUdSUiAYTdiXtXWmjRfBjGiQldvwY"
client = anthropic.Anthropic(api_key=OFOX_API_KEY, base_url="https://api.ofox.io/anthropic")

for max_t in [10, 20, 1024]:
    print(f"{'='*60}")
    print(f"max_tokens = {max_t}")
    print(f"{'='*60}")

    resp = client.messages.create(
        model="claude-sonnet-4-6-20250627",
        max_tokens=max_t,
        messages=[{"role": "user", "content": "用一句话解释什么是 API"}],
    )

    print(f"输出: {resp.content[0].text}")
    print(f"stop_reason: {resp.stop_reason}")
    print(f"input_tokens: {resp.usage.input_tokens}")
    print(f"output_tokens: {resp.usage.output_tokens}")
    print()
