# WebSocket 服务端主动推送实验
# 服务端同时做两件事:
# 1. 每秒主动推送时间戳(客户端没请求也推)
# 2. 同时还能接收客户端消息并回复

import asyncio
import websockets
import datetime

async def push_time(websocket):
    """主动推送任务: 每秒推一次时间"""
    count = 0
    while True:
        count += 1
        msg = f"[服务器主动推送 #{count}] {datetime.datetime.now().strftime('%H:%M:%S.%f')[:-3]}"
        await websocket.send(msg)
        await asyncio.sleep(1)

async def receive_messages(websocket):
    """接收客户端消息并回复"""
    async for message in websocket:
        print(f"[收到客户端] {message}")
        await websocket.send(f"[回复] 收到你的: {message}")

async def handler(websocket):
    print(f"[连接] 客户端已连接: {websocket.remote_address}")

    # 两个协程并行: 主动推 + 被动收
    push_task = asyncio.create_task(push_time(websocket))
    receive_task = asyncio.create_task(receive_messages(websocket))

    try:
        # 任意一个结束(比如客户端断开)就全部停
        done, pending = await asyncio.wait(
            [push_task, receive_task],
            return_when=asyncio.FIRST_COMPLETED,
        )
        for task in pending:
            task.cancel()
    except Exception:
        push_task.cancel()
        receive_task.cancel()

    print(f"[断开] 客户端已离开")

async def main():
    print("WebSocket 主动推送服务器: ws://localhost:8765")
    print("每秒推送时间戳 + 同时接收客户端消息\n")
    async with websockets.serve(handler, "localhost", 8765):
        await asyncio.Future()

if __name__ == "__main__":
    asyncio.run(main())
