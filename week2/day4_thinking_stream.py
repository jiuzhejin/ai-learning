# Day4 实验3: Streaming + Extended Thinking
# 观察 thinking 块在流中的事件结构和顺序
# 关键问题: thinking 全结束后才出 text？还是交替出现？

import anthropic
import time

OFOX_API_KEY = "sk-of-hkMVQyFAnhLReadYGfHPuBnIaJwYNFUitdOkUdSUiAYTdiXtXWmjRfBjGiQldvwY"
client = anthropic.Anthropic(api_key=OFOX_API_KEY, base_url="https://api.ofox.io/anthropic")
MODEL = "claude-sonnet-4-6-20250627"

PROBLEM = """请分析这段代码的 bug 并修复：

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

# ========== 第一部分: 打印所有原始事件（发现模式）==========
print("=" * 60)
print("第一部分: 原始事件流（观察事件类型和顺序）")
print("=" * 60)

start = time.time()

stream = client.messages.create(
    model=MODEL,
    max_tokens=16000,
    thinking={"type": "enabled", "budget_tokens": 4096},
    messages=[{"role": "user", "content": PROBLEM}],
    stream=True,
)

event_log = []  # 记录事件类型和时间
for event in stream:
    elapsed = time.time() - start
    event_type = event.type

    # 只在事件类型变化时打印（避免刷屏）
    if not event_log or event_log[-1][0] != event_type:
        print(f"  [{elapsed:6.2f}s] {event_type}")
        event_log.append((event_type, elapsed))
    else:
        event_log.append((event_type, elapsed))

print(f"\n总事件数: {len(event_log)}")
print(f"事件类型分布:")
from collections import Counter
for evt_type, count in Counter(e[0] for e in event_log).items():
    print(f"  {evt_type}: {count}")

# ========== 第二部分: 分离 thinking 和 text 流 ==========
print("\n" + "=" * 60)
print("第二部分: 分离展示（模拟 UI 效果）")
print("=" * 60)

start2 = time.time()

stream2 = client.messages.create(
    model=MODEL,
    max_tokens=16000,
    thinking={"type": "enabled", "budget_tokens": 4096},
    messages=[{"role": "user", "content": PROBLEM}],
    stream=True,
)

current_block = None
for event in stream2:
    if event.type == "content_block_start":
        block_type = event.content_block.type
        if block_type != current_block:
            elapsed = time.time() - start2
            current_block = block_type
            if block_type == "thinking":
                print(f"\n[{elapsed:.2f}s] 💭 开始思考...")
            elif block_type == "text":
                print(f"\n[{elapsed:.2f}s] 📝 开始回答...")

    elif event.type == "content_block_delta":
        if hasattr(event.delta, "thinking"):
            # thinking delta — 生产环境可以灰色展示
            print("·", end="", flush=True)
        elif hasattr(event.delta, "text"):
            # text delta — 正常展示
            print(event.delta.text, end="", flush=True)

print(f"\n\n总耗时: {time.time() - start2:.2f}s")

# ========== 你要观察的 ==========
# 1. 事件顺序: thinking 块是全部结束后才开始 text 块吗？
# 2. content_block_delta 里 thinking 和 text 的字段名分别是什么？
# 3. thinking delta 的频率 vs text delta 的频率？
# 4. 第一个 text delta 的时间（TTFT）比不开 thinking 时慢多少？
# 5. 如果 OFOX 不支持 thinking streaming，会报什么错？
