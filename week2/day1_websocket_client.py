# Day1 穿插: WebSocket 基础实验 - 客户端
# 运行: ../week1/.venv/bin/python day1_websocket_client.py
# 前提: 先启动 server

import asyncio
import websockets

async def main():
    uri = "ws://localhost:8765"
    print(f"连接到 {uri}...")

    async with websockets.connect(uri) as ws:
        print("已连接!\n")

        # --- 实验1: 基本收发 ---
        print("=" * 50)
        print("实验1: 基本 Echo")
        print("=" * 50)
        await ws.send("Hello WebSocket!")
        resp = await ws.recv()
        print(f"  发送: Hello WebSocket!")
        print(f"  收到: {resp}\n")

        # --- 实验2: 特殊命令 ---
        print("=" * 50)
        print("实验2: 特殊命令")
        print("=" * 50)
        for cmd in ["ping", "time", "broadcast:大家好!"]:
            await ws.send(cmd)
            resp = await ws.recv()
            print(f"  发送: {cmd}")
            print(f"  收到: {resp}\n")

        # --- 实验3: 双向快速交互(模拟聊天) ---
        print("=" * 50)
        print("实验3: 快速连续发送(观察双向能力)")
        print("=" * 50)
        messages = ["第1条", "第2条", "第3条", "第4条", "第5条"]
        for msg in messages:
            await ws.send(msg)

        # 收所有回复
        for _ in messages:
            resp = await ws.recv()
            print(f"  收到: {resp}")

        print()

        # --- 实验4: 观察关闭握手 ---
        print("=" * 50)
        print("实验4: 关闭连接")
        print("=" * 50)
        print("  发送 Close 帧...")
        await ws.close(code=1000, reason="实验结束")
        print(f"  连接已关闭 (code=1000)")
        print("  (去看 server 终端的日志)\n")

if __name__ == "__main__":
    asyncio.run(main())
