# Day2: stop_sequences 实际意义对比

import anthropic

OFOX_API_KEY = "sk-of-hkMVQyFAnhLReadYGfHPuBnIaJwYNFUitdOkUdSUiAYTdiXtXWmjRfBjGiQldvwY"
client = anthropic.Anthropic(api_key=OFOX_API_KEY, base_url="https://api.ofox.io/anthropic")

PROMPT = "给这段代码写3种不同的单元测试，每个测试用 ###NEXT### 分隔：\n\ndef add(a, b):\n    return a + b"

# 有 stop_sequences：只拿第一个测试
print("=" * 60)
print("有 stop_sequences —— 只取第一个测试")
print("=" * 60)
resp = client.messages.create(
    model="claude-sonnet-4-6-20250627",
    max_tokens=1000,
    stop_sequences=["###NEXT###"],
    messages=[{"role": "user", "content": PROMPT}],
)
print(f"输出:\n{resp.content[0].text}")
print(f"output_tokens: {resp.usage.output_tokens}")
print()

# 无 stop_sequences：全部输出
print("=" * 60)
print("无 stop_sequences —— 输出全部3个测试")
print("=" * 60)
resp2 = client.messages.create(
    model="claude-sonnet-4-6-20250627",
    max_tokens=1000,
    messages=[{"role": "user", "content": PROMPT}],
)
print(f"输出:\n{resp2.content[0].text}")
print(f"output_tokens: {resp2.usage.output_tokens}")
