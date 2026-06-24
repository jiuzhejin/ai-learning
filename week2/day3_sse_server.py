# Day3 穿插: SSE 服务端实现
# 模拟 LLM 逐 token 推送，浏览器消费显示
# 学习目标: 从生产者视角理解 SSE 协议

import asyncio
import json
import time
from aiohttp import web

# ========== 模拟的 LLM 回答 ==========
RESPONSES = {
    "default": "SSE（Server-Sent Events）是一种基于 HTTP 的单向通信协议，服务器可以主动向客户端推送数据。与 WebSocket 不同，SSE 只支持服务器到客户端的单向推送，但实现更简单，天然兼容 HTTP 基础设施。",
    "code": """def fibonacci(n):
    if n <= 1:
        return n
    a, b = 0, 1
    for _ in range(2, n + 1):
        a, b = b, a + b
    return b

# 示例
for i in range(10):
    print(f"fib({i}) = {fibonacci(i)}")""",
    "short": "你好！我是一个 SSE 流式输出的演示。",
}


async def sse_handler(request: web.Request) -> web.StreamResponse:
    """SSE 核心: 设置 headers → 逐 token 写入 → 结束"""

    prompt = request.query.get("prompt", "default")
    text = RESPONSES.get(prompt, RESPONSES["default"])

    # --- 关键: SSE 的 3 个必要 header ---
    response = web.StreamResponse()
    response.headers["Content-Type"] = "text/event-stream"   # 告诉浏览器这是 SSE
    response.headers["Cache-Control"] = "no-cache"           # 禁止缓存
    response.headers["Connection"] = "keep-alive"            # 保持长连接
    response.headers["Access-Control-Allow-Origin"] = "*"    # 允许跨域（开发用）
    await response.prepare(request)

    # --- 模拟 LLM 的事件生命周期（和 Anthropic API 一致）---

    # 1. message_start 事件
    event_start = {
        "type": "message_start",
        "message": {"id": "msg_demo_001", "model": "sse-demo", "role": "assistant"}
    }
    await response.write(f"event: message_start\ndata: {json.dumps(event_start)}\n\n".encode())
    await asyncio.sleep(0.1)

    # 2. content_block_start
    await response.write(f"event: content_block_start\ndata: {json.dumps({'type': 'content_block_start', 'index': 0})}\n\n".encode())

    # 3. 逐字符推送 content_block_delta（模拟逐 token）
    for i, char in enumerate(text):
        delta = {
            "type": "content_block_delta",
            "index": 0,
            "delta": {"type": "text_delta", "text": char}
        }
        # SSE 格式: event: 事件名\ndata: 数据\n\n
        await response.write(f"event: content_block_delta\ndata: {json.dumps(delta, ensure_ascii=False)}\n\n".encode())
        await asyncio.sleep(0.03)  # 模拟生成延迟，30ms/字符

    # 4. content_block_stop
    await response.write(f"event: content_block_stop\ndata: {json.dumps({'type': 'content_block_stop', 'index': 0})}\n\n".encode())

    # 5. message_delta（带 usage 统计）
    msg_delta = {
        "type": "message_delta",
        "delta": {"stop_reason": "end_turn"},
        "usage": {"output_tokens": len(text)}
    }
    await response.write(f"event: message_delta\ndata: {json.dumps(msg_delta)}\n\n".encode())

    # 6. message_stop
    await response.write(f"event: message_stop\ndata: {json.dumps({'type': 'message_stop'})}\n\n".encode())

    return response


async def index_handler(request: web.Request) -> web.Response:
    """返回前端页面"""
    html = open("week2/day3_sse_client.html").read()
    return web.Response(text=html, content_type="text/html")


app = web.Application()
app.router.add_get("/", index_handler)
app.router.add_get("/sse", sse_handler)

if __name__ == "__main__":
    print("SSE 服务器启动: http://localhost:8080")
    print("打开浏览器访问 http://localhost:8080")
    print("按 Ctrl+C 停止\n")
    web.run_app(app, host="localhost", port=8080)
