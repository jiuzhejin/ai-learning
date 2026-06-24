# Day2 实验2: stop_sequences 参数效果

import anthropic

OFOX_API_KEY = "sk-of-hkMVQyFAnhLReadYGfHPuBnIaJwYNFUitdOkUdSUiAYTdiXtXWmjRfBjGiQldvwY"
client = anthropic.Anthropic(api_key=OFOX_API_KEY, base_url="https://api.ofox.io/anthropic")

PROMPT = "从9数到20，每个数字占一行"

# 设了 stop_sequences
print("=" * 60)
print("有 stop_sequences=['1']")
print("=" * 60)
resp = client.messages.create(
    model="claude-sonnet-4-6-20250627",
    max_tokens=200,
    stop_sequences=["1"],
    messages=[{"role": "user", "content": PROMPT}],
)
print(f"输出:\n{resp.content[0].text}")
print(f"stop_reason: {resp.stop_reason}")
print(f"output_tokens: {resp.usage.output_tokens}")
print()

# 对照组：不设 stop_sequences
print("=" * 60)
print("无 stop_sequences（对照组）")
print("=" * 60)
resp2 = client.messages.create(
    model="claude-sonnet-4-6-20250627",
    max_tokens=200,
    messages=[{"role": "user", "content": PROMPT}],
)
print(f"输出:\n{resp2.content[0].text}")
print(f"stop_reason: {resp2.stop_reason}")
print(f"output_tokens: {resp2.usage.output_tokens}")
