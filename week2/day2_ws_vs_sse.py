"""
Week2 Day2 穿插: WebSocket vs SSE 对比实验
同一个场景（模拟 LLM 流式输出），两种实现方式并排对比
"""

import asyncio
import time
import json
import threading
from aiohttp import web

# 模拟 LLM 生成的文本，逐 token 发送
TOKENS = ["你好", "，", "我是", "AI", "助手", "。", "今天", "天气", "不错", "！"]


# ========== SSE 实现 ==========

async def sse_handler(request):
    """SSE: 服务端单向推送"""
    response = web.StreamResponse()
    response.headers["Content-Type"] = "text/event-stream"
    response.headers["Cache-Control"] = "no-cache"
    await response.prepare(request)

    for i, token in enumerate(TOKENS):
        # SSE 格式: data: xxx\n\n
        data = json.dumps({"token": token, "index": i}, ensure_ascii=False)
        await response.write(f"data: {data}\n\n".encode())
        await asyncio.sleep(0.3)  # 模拟生成延迟

    # SSE 结束标记
    await response.write(b"data: [DONE]\n\n")
    return response


async def sse_page(request):
    """SSE 客户端页面"""
    return web.Response(content_type="text/html", text="""
<!DOCTYPE html>
<html><body>
<h2>SSE 客户端</h2>
<div id="output" style="font-size:20px; min-height:50px; border:1px solid #ccc; padding:10px;"></div>
<div id="log" style="margin-top:10px; color:gray; font-size:14px;"></div>
<button onclick="startSSE()">开始接收</button>
<button onclick="sendMessage()">尝试发消息给服务器</button>

<script>
let eventSource;

function log(msg) {
    document.getElementById('log').innerHTML += msg + '<br>';
}

function startSSE() {
    document.getElementById('output').innerHTML = '';
    document.getElementById('log').innerHTML = '';
    const startTime = Date.now();

    eventSource = new EventSource('/sse/stream');
    log('[SSE] 连接已建立（单向：服务器→客户端）');

    eventSource.onmessage = function(e) {
        if (e.data === '[DONE]') {
            log('[SSE] 接收完成，耗时: ' + (Date.now() - startTime) + 'ms');
            eventSource.close();
            return;
        }
        const data = JSON.parse(e.data);
        document.getElementById('output').innerHTML += data.token;
        log('[SSE] 收到 token #' + data.index + ': ' + data.token);
    };
}

function sendMessage() {
    // SSE 无法从客户端发消息给服务器！
    log('[SSE] ❌ EventSource 不支持客户端→服务端发消息！');
    log('[SSE] 如需发消息，只能另发 HTTP 请求（如 POST /stop）');
}
</script>
</body></html>
""")


# ========== WebSocket 实现 ==========

async def ws_handler(request):
    """WebSocket: 双向通信"""
    ws = web.WebSocketResponse()
    await ws.prepare(request)

    async def send_tokens():
        """服务端推送 token"""
        for i, token in enumerate(TOKENS):
            if ws.closed:
                break
            data = json.dumps({"token": token, "index": i}, ensure_ascii=False)
            await ws.send_str(data)
            await asyncio.sleep(0.3)
        if not ws.closed:
            await ws.send_str("[DONE]")

    # 启动推送任务
    send_task = asyncio.create_task(send_tokens())

    # 同时监听客户端消息（双向！）
    async for msg in ws:
        if msg.type == web.WSMsgType.TEXT:
            # 收到客户端消息，可以立刻响应
            if msg.data == "STOP":
                send_task.cancel()
                await ws.send_str(json.dumps(
                    {"system": "已停止生成"}, ensure_ascii=False
                ))
            else:
                await ws.send_str(json.dumps(
                    {"system": f"收到你的消息: {msg.data}"}, ensure_ascii=False
                ))

    return ws


async def ws_page(request):
    """WebSocket 客户端页面"""
    return web.Response(content_type="text/html", text="""
<!DOCTYPE html>
<html><body>
<h2>WebSocket 客户端</h2>
<div id="output" style="font-size:20px; min-height:50px; border:1px solid #ccc; padding:10px;"></div>
<div id="log" style="margin-top:10px; color:gray; font-size:14px;"></div>
<button onclick="startWS()">开始接收</button>
<button onclick="sendMessage()">发消息给服务器</button>
<button onclick="sendStop()">中途停止生成</button>

<script>
let socket;

function log(msg) {
    document.getElementById('log').innerHTML += msg + '<br>';
}

function startWS() {
    document.getElementById('output').innerHTML = '';
    document.getElementById('log').innerHTML = '';
    const startTime = Date.now();

    socket = new WebSocket('ws://localhost:8080/ws/stream');

    socket.onopen = function() {
        log('[WS] 连接已建立（双向：客户端 ↔ 服务器）');
    };

    socket.onmessage = function(e) {
        if (e.data === '[DONE]') {
            log('[WS] 接收完成，耗时: ' + (Date.now() - startTime) + 'ms');
            return;
        }
        const data = JSON.parse(e.data);
        if (data.system) {
            log('[WS] 服务器回复: ' + data.system);
        } else {
            document.getElementById('output').innerHTML += data.token;
            log('[WS] 收到 token #' + data.index + ': ' + data.token);
        }
    };
}

function sendMessage() {
    if (socket && socket.readyState === WebSocket.OPEN) {
        socket.send('你好，我是客户端');
        log('[WS] ✅ 已发送消息给服务器（推送不中断）');
    }
}

function sendStop() {
    if (socket && socket.readyState === WebSocket.OPEN) {
        socket.send('STOP');
        log('[WS] ✅ 已发送停止指令');
    }
}
</script>
</body></html>
""")


# ========== 对比页面 ==========

async def index(request):
    return web.Response(content_type="text/html", text="""
<!DOCTYPE html>
<html><body>
<h1>WebSocket vs SSE 对比实验</h1>
<p>在两个 iframe 中并排展示，观察差异：</p>
<div style="display:flex; gap:20px;">
    <iframe src="/sse" style="width:48%; height:500px; border:1px solid #333;"></iframe>
    <iframe src="/ws" style="width:48%; height:500px; border:1px solid #333;"></iframe>
</div>

<h2>对比要点</h2>
<table border="1" cellpadding="8" style="border-collapse:collapse;">
<tr><th></th><th>SSE</th><th>WebSocket</th></tr>
<tr><td>方向</td><td>单向：服务器→客户端</td><td>双向：两边随时发</td></tr>
<tr><td>客户端发消息</td><td>❌ 不支持（需另发 HTTP）</td><td>✅ 同一连接直接发</td></tr>
<tr><td>中途停止生成</td><td>只能关闭连接或 POST /stop</td><td>直接发 STOP 指令</td></tr>
<tr><td>协议</td><td>HTTP 长连接</td><td>独立协议（HTTP Upgrade）</td></tr>
<tr><td>格式</td><td>text/event-stream 纯文本</td><td>二进制帧或文本帧</td></tr>
<tr><td>断线重连</td><td>浏览器自动</td><td>需自己实现</td></tr>
<tr><td>LLM 文本流</td><td>✅ 够用（主流方案）</td><td>杀鸡用牛刀</td></tr>
<tr><td>语音/实时交互</td><td>❌ 单向不够</td><td>✅ 必须用</td></tr>
</table>
</body></html>
""")


# ========== 启动服务器 ==========

app = web.Application()
app.router.add_get("/", index)
app.router.add_get("/sse", sse_page)
app.router.add_get("/sse/stream", sse_handler)
app.router.add_get("/ws", ws_page)
app.router.add_get("/ws/stream", ws_handler)

if __name__ == "__main__":
    print("服务器启动: http://localhost:8080")
    print("打开浏览器访问，左右并排对比 SSE vs WebSocket")
    print("按 Ctrl+C 停止")
    web.run_app(app, host="localhost", port=8080, print=None)
