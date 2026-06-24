# Day1 补充: SSE streaming 原理深入
# 逐事件打印，观察完整生命周期

import anthropic

OFOX_API_KEY = "sk-of-hkMVQyFAnhLReadYGfHPuBnIaJwYNFUitdOkUdSUiAYTdiXtXWmjRfBjGiQldvwY"

client = anthropic.Anthropic(
    api_key=OFOX_API_KEY,
    base_url="https://api.ofox.io/anthropic",
)

# --- 实验1: 观察每个 SSE 事件 ---
print("=" * 60)
print("实验1: 逐事件观察 SSE 生命周期")
print("=" * 60)

with client.messages.stream(
    model="claude-sonnet-4-6-20250627",
    max_tokens=100,
    messages=[{"role": "user", "content": "数到5"}],
) as stream:
    for event in stream:
        # event 是 SDK 解析后的 Python 对象
        print(f"[{event.type}]", end=" ")
        if event.type == "message_start":
            print(f"model={event.message.model}, input_tokens={event.message.usage.input_tokens}")
        elif event.type == "content_block_start":
            print(f"block_type={event.content_block.type}")
        elif event.type == "content_block_delta":
            print(f"text='{event.delta.text}'")
        elif event.type == "message_delta":
            print(f"stop_reason={event.delta.stop_reason}, output_tokens={event.usage.output_tokens}")
        else:
            print()

print()

# --- 实验2: 用 httpx 看原始 SSE 文本 ---
print("=" * 60)
print("实验2: 原始 HTTP 响应（前 2000 字符）")
print("=" * 60)

import httpx

resp = httpx.post(
    "https://api.ofox.io/anthropic/v1/messages",
    headers={
        "x-api-key": OFOX_API_KEY,
        "anthropic-version": "2023-06-01",
        "content-type": "application/json",
    },
    json={
        "model": "claude-sonnet-4-6-20250627",
        "max_tokens": 50,
        "stream": True,
        "messages": [{"role": "user", "content": "Hi"}],
    },
    timeout=30,
)

# 打印原始文本，看 SSE 格式
raw = resp.text[:2000]
print(raw)
print()
print("--- 观察要点 ---")
print("1. 每个 event: 行 + data: 行 + 空行 = 一个 SSE 事件")
print("2. data 行是 JSON，SDK 帮你解析成了 Python 对象")
print("3. Content-Type 是 text/event-stream")
print(f"4. 实际 Content-Type: {resp.headers.get('content-type')}")
print(f"5. Transfer-Encoding: {resp.headers.get('transfer-encoding', 'N/A')}")
