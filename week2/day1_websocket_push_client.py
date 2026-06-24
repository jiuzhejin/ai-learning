# WebSocket 客户端: 接收服务端主动推送 + 偶尔发消息
# 观察: 服务端推送和客户端发消息是完全独立的，互不阻塞

import asyncio
import websockets

async def receive_loop(websocket):
    """持续接收服务端推送"""
    async for message in websocket:
        print(f"  <- {message}")

async def send_loop(websocket):
    """等3秒后发一条，再等3秒发一条，观察推送不会中断"""
    await asyncio.sleep(3)
    print("\n  -> [客户端发送] 你好，我在第3秒发了这条")
    await websocket.send("你好，我在第3秒发了这条")

    await asyncio.sleep(3)
    print("  -> [客户端发送] 第6秒再发一条\n")
    await websocket.send("第6秒再发一条")

    # 再等2秒后主动断开
    await asyncio.sleep(2)
    print("  -> [客户端] 8秒到，主动关闭连接")
    await websocket.close(code=1000, reason="实验结束")

async def main():
    uri = "ws://localhost:8765"
    print(f"连接 {uri}...")
    print("观察: 服务端每秒推送，客户端第3秒和第6秒各发一条消息\n")

    async with websockets.connect(uri) as ws:
        # 收和发并行运行
        receive_task = asyncio.create_task(receive_loop(ws))
        send_task = asyncio.create_task(send_loop(ws))

        done, pending = await asyncio.wait(
            [receive_task, send_task],
            return_when=asyncio.FIRST_COMPLETED,
        )
        for task in pending:
            task.cancel()

    print("\n连接已关闭。")

if __name__ == "__main__":
    asyncio.run(main())
