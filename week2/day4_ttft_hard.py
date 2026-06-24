# Day4 补充: 复杂问题下 TTFT 对比
# 用变种约瑟夫环 + 大 budget，看 thinking 对 TTFT 的真实影响

import anthropic
import time

OFOX_API_KEY = "sk-of-hkMVQyFAnhLReadYGfHPuBnIaJwYNFUitdOkUdSUiAYTdiXtXWmjRfBjGiQldvwY"
client = anthropic.Anthropic(api_key=OFOX_API_KEY, base_url="https://api.ofox.io/anthropic")
MODEL = "claude-sonnet-4-6-20250627"

PROBLEM = """17 个人围成一圈，编号 1-17。从 5 号开始报数，报到 3 的人淘汰。
淘汰后从下一个存活的人继续报数。重复直到剩最后一个人。
请写出完整的淘汰顺序和最终存活者编号。"""

CONFIGS = [
    {"name": "A: 不开 thinking", "thinking": None, "max_tokens": 4096},
    {"name": "B: enabled + budget 2048", "thinking": {"type": "enabled", "budget_tokens": 2048}, "max_tokens": 16000},
    {"name": "C: enabled + budget 8192", "thinking": {"type": "enabled", "budget_tokens": 8192}, "max_tokens": 16000},
    {"name": "D: enabled + budget 16384", "thinking": {"type": "enabled", "budget_tokens": 16384}, "max_tokens": 32000},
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
    thinking_chars = 0

    stream = client.messages.create(**kwargs)
    for event in stream:
        if event.type == "content_block_delta":
            elapsed = time.time() - start
            if hasattr(event.delta, "thinking"):
                thinking_chars += len(event.delta.thinking)
                if first_thinking_time is None:
                    first_thinking_time = elapsed
            elif hasattr(event.delta, "text"):
                if first_text_time is None:
                    first_text_time = elapsed

    total = time.time() - start

    print(f"  📝 TTFT (首个text): {first_text_time:.2f}s")
    if first_thinking_time:
        print(f"  💭 thinking 开始: {first_thinking_time:.2f}s")
        print(f"  ⏳ thinking 耗时: {first_text_time - first_thinking_time:.2f}s")
        print(f"  💭 thinking 字符: {thinking_chars}")
    print(f"  ⏱ 总耗时: {total:.2f}s")

# ========== 你要观察的 ==========
# 1. budget 越大，thinking 耗时越长吗？TTFT 延迟多少？
# 2. 不开 thinking 的 TTFT vs 最大 budget 的 TTFT，差几倍？
# 3. 用户干等 TTFT 的时间里，如果有"思考中"动画，体感会不会完全不同？
