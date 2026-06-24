# Day1 穿插: WebSocket 基础实验 - 服务端
# 运行: ../week1/.venv/bin/python day1_websocket_server.py
# 然后另开终端跑 client

import asyncio
import websockets
import datetime

async def handler(websocket):
    """处理每个 WebSocket 连接"""
    client_addr = websocket.remote_address
    print(f"[连接] 新客户端: {client_addr}")

    try:
        async for message in websocket:
            print(f"[收到] {client_addr}: {message}")

            # 回复: 模拟不同类型的响应
            if message == "ping":
                await websocket.send("pong")
            elif message == "time":
                await websocket.send(f"服务器时间: {datetime.datetime.now().isoformat()}")
            elif message.startswith("broadcast:"):
                # 模拟广播(实际只回给当前连接，多客户端版本见进阶)
                await websocket.send(f"[广播] {message[10:]}")
            else:
                await websocket.send(f"Echo: {message}")

    except websockets.ConnectionClosed as e:
        print(f"[断开] {client_addr}: code={e.code} reason={e.reason}")

async def main():
    print("WebSocket 服务器启动: ws://localhost:8765")
    print("等待客户端连接...\n")
    async with websockets.serve(handler, "localhost", 8765):
        await asyncio.Future()  # 永远运行

if __name__ == "__main__":
    asyncio.run(main())
