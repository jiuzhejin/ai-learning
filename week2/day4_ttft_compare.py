# Day4 补充: TTFT 对比 — 开 thinking vs 不开 thinking
# 同一个问题跑两次，比较第一个 text 字符到达的时间

import anthropic
import time

OFOX_API_KEY = "sk-of-hkMVQyFAnhLReadYGfHPuBnIaJwYNFUitdOkUdSUiAYTdiXtXWmjRfBjGiQldvwY"
client = anthropic.Anthropic(api_key=OFOX_API_KEY, base_url="https://api.ofox.io/anthropic")
MODEL = "claude-sonnet-4-6-20250627"

PROBLEM = """分析以下代码的 bug 并修复：

```python
def merge_sorted(a, b):
    result = []
    i = j = 0
    while i < len(a) and j < len(b):
        if a[i] <= b[j]:
            result.append(a[i])
            i += 1
        else:
            result.append(b[j])
            j += 1
    return result
```"""

CONFIGS = [
    {"name": "A: 不开 thinking", "thinking": None, "max_tokens": 4096},
    {"name": "B: enabled + budget 4096", "thinking": {"type": "enabled", "budget_tokens": 4096}, "max_tokens": 16000},
]

for config in CONFIGS:
    print(f"\n{'='*50}")
    print(f"{config['name']}")
    print(f"{'='*50}")

    kwargs = {
        "model": MODEL,
        "max_tokens": config["max_tokens"],
        "messages": [{"role": "user", "content": PROBLEM}],
        "stream": True,
    }
    if config["thinking"]:
        kwargs["thinking"] = config["thinking"]

    start = time.time()
    first_thinking_time = None
    first_text_time = None

    # 用 stream 参数但不 break，避免未关闭 stream 导致崩溃
    stream = client.messages.create(**kwargs)
    for event in stream:
        if event.type == "content_block_delta":
            elapsed = time.time() - start
            if hasattr(event.delta, "thinking") and first_thinking_time is None:
                first_thinking_time = elapsed
                print(f"  💭 首个 thinking delta: {elapsed:.2f}s")
            elif hasattr(event.delta, "text") and first_text_time is None:
                first_text_time = elapsed
                print(f"  📝 首个 text delta (TTFT): {elapsed:.2f}s")
                # 不 break，让 stream 正常消费完毕

    if first_thinking_time and first_text_time:
        print(f"  ⏳ thinking 导致的 TTFT 延迟: {first_text_time - first_thinking_time:.2f}s")
    elif first_text_time:
        print(f"  ⏳ 无 thinking，TTFT: {first_text_time:.2f}s")

# ========== 你要观察的 ==========
# 1. 不开 thinking 时 TTFT 是多少？
# 2. 开了 thinking 后 TTFT 增加了多少？
# 3. thinking 阶段本身耗时多少？（首个text时间 - 首个thinking时间）
