# 单独跑代码执行题，打印完整回答

import anthropic

OFOX_API_KEY = "sk-of-hkMVQyFAnhLReadYGfHPuBnIaJwYNFUitdOkUdSUiAYTdiXtXWmjRfBjGiQldvwY"
client = anthropic.Anthropic(api_key=OFOX_API_KEY, base_url="https://api.ofox.io/anthropic")
MODEL = "claude-sonnet-4-6-20250627"

CODE_EXEC = """请模拟执行以下代码，给出 print 的输出值。不要写代码验证，用人脑模拟。

```python
def f(n, memo={}):
    if n in memo:
        return memo[n]
    if n <= 1:
        return n
    memo[n] = f(n-1, memo) + f(n-2, memo)
    return memo[n] + 1

print(f(5))
```

请逐步写出 f(0) 到 f(5) 的调用过程和返回值，最终给出答案。
格式: 答案: X"""

# A: 关闭 thinking
print("=" * 60)
print("A: 关闭 thinking — 完整回答")
print("=" * 60)
resp_a = client.messages.create(
    model=MODEL, max_tokens=4096,
    messages=[{"role": "user", "content": CODE_EXEC}],
)
for block in resp_a.content:
    if block.type == "text":
        print(block.text)

# D: enabled + budget 8192
print("\n" + "=" * 60)
print("D: enabled + budget 8192 — 完整回答")
print("=" * 60)
resp_d = client.messages.create(
    model=MODEL, max_tokens=16000,
    thinking={"type": "enabled", "budget_tokens": 8192},
    messages=[{"role": "user", "content": CODE_EXEC}],
)
for block in resp_d.content:
    if block.type == "thinking":
        print(f"[思考过程]\n{block.thinking}\n[/思考过程]\n")
    elif block.type == "text":
        print(block.text)
