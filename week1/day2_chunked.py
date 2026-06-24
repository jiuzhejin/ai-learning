# Day2 穿插: 观察 HTTP Chunked Transfer 原始数据
# 用 httpx 发请求，打印响应头 + 逐 chunk 输出

import httpx

OFOX_API_KEY = "sk-of-hkMVQyFAnhLReadYGfHPuBnIaJwYNFUitdOkUdSUiAYTdiXtXWmjRfBjGiQldvwY"

with httpx.stream(
    "POST",
    "https://api.ofox.io/anthropic/v1/messages",
    headers={
        "x-api-key": OFOX_API_KEY,
        "anthropic-version": "2023-06-01",
        "content-type": "application/json",
    },
    json={
        "model": "claude-sonnet-4-6-20250627",
        "max_tokens": 30,
        "stream": True,
        "messages": [{"role": "user", "content": "Hi"}],
    },
    timeout=30,
) as resp:
    # 1. 看响应头
    print("=" * 60)
    print("响应头")
    print("=" * 60)
    for key in ["content-type", "transfer-encoding", "content-length"]:
        val = resp.headers.get(key, "（没有这个头）")
        print(f"  {key}: {val}")

    print()
    print("=" * 60)
    print("逐 chunk 原始数据")
    print("=" * 60)

    # 2. 逐 chunk 读取
    chunk_index = 0
    for chunk in resp.iter_raw():
        chunk_index += 1
        raw = chunk.decode("utf-8", errors="replace")
        print(f"\n--- chunk #{chunk_index} ({len(chunk)} bytes) ---")
        print(raw[:300])
