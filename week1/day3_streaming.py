"""Day3 实验1：SDK Streaming 基础"""
import anthropic
import time

OFOX_API_KEY = "sk-of-hkMVQyFAnhLReadYGfHPuBnIaJwYNFUitdOkUdSUiAYTdiXtXWmjRfBjGiQldvwY"
MODEL = "claude-sonnet-4-6-20250627"

client = anthropic.Anthropic(
    api_key=OFOX_API_KEY,
    base_url="https://api.ofox.io/anthropic",
)

prompt = "用 Python 写一个快速排序，加上注释"

# --- 方式1：非 streaming（对照组）---
print("=== 非 streaming ===")
t0 = time.time()
response = client.messages.create(
    model=MODEL,
    max_tokens=1024,
    messages=[{"role": "user", "content": prompt}],
)
t1 = time.time()
print(response.content[0].text[:100], "...")
print(f"总耗时: {t1 - t0:.2f}s")
print(f"输出 tokens: {response.usage.output_tokens}")
print()

# --- 方式2：stream=True，手动迭代事件 ---
print("=== stream=True 手动迭代 ===")
t0 = time.time()
first_token_time = None

with client.messages.stream(
    model=MODEL,
    max_tokens=1024,
    messages=[{"role": "user", "content": prompt}],
) as stream:
    for event in stream:
        # 观察所有事件类型
        if event.type == "content_block_delta":
            if first_token_time is None:
                first_token_time = time.time()
            print(event.delta.text, end="", flush=True)

t1 = time.time()
print()
print(f"\n首 token 延迟 (TTFT): {first_token_time - t0:.2f}s")
print(f"总耗时: {t1 - t0:.2f}s")

# stream 结束后可以拿到完整 message
final = stream.get_final_message()
print(f"Input tokens: {final.usage.input_tokens}")
print(f"Output tokens: {final.usage.output_tokens}")
