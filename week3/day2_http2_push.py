# Day2 穿插: HTTP/2 核心概念 + Server Push 的兴与衰
# 目标：理解 HTTP/2 的真正价值（多路复用），以及 Server Push 为什么失败

# ========== 实验1: HTTP/1.1 vs HTTP/2 对比 ==========
# 用 httpx 分别发 HTTP/1.1 和 HTTP/2 请求，观察协议差异

import httpx
import time

def compare_protocols():
    """对比 HTTP/1.1 和 HTTP/2 的请求"""

    url = "https://httpbin.org/get"

    # --- HTTP/1.1 ---
    print("=" * 50)
    print("HTTP/1.1 请求")
    print("=" * 50)
    with httpx.Client(http2=False) as client:
        resp = client.get(url)
        print(f"  协议版本: {resp.http_version}")  # HTTP/1.1
        print(f"  状态码: {resp.status_code}")
        print(f"  响应头 (文本格式):")
        for k, v in list(resp.headers.items())[:5]:
            print(f"    {k}: {v}")

    # --- HTTP/2 ---
    print(f"\n{'=' * 50}")
    print("HTTP/2 请求")
    print("=" * 50)
    with httpx.Client(http2=True) as client:
        resp = client.get(url)
        print(f"  协议版本: {resp.http_version}")  # HTTP/2
        print(f"  状态码: {resp.status_code}")
        print(f"  响应头 (二进制帧 → 解码后):")
        for k, v in list(resp.headers.items())[:5]:
            print(f"    {k}: {v}")  # 注意: header 名全小写（HTTP/2 规范）

    print(f"\n{'=' * 50}")
    print("关键差异:")
    print("  HTTP/1.1: 文本协议，header 名大小写不敏感")
    print("  HTTP/2:   二进制帧协议，header 名强制小写，HPACK 压缩")
    print("=" * 50)


# ========== 实验2: HTTP/2 多路复用 vs HTTP/1.1 串行 ==========
# HTTP/2 最大的价值：一个 TCP 连接上并发多个请求

def compare_multiplexing():
    """HTTP/1.1 串行 vs HTTP/2 多路复用"""

    urls = [f"https://httpbin.org/delay/1" for _ in range(3)]  # 3 个各耗时 1 秒的请求

    # --- HTTP/1.1: 串行（同一连接上一个接一个） ---
    print("=" * 50)
    print(f"HTTP/1.1: 串行发 {len(urls)} 个请求（每个 delay 1s）")
    print("=" * 50)
    start = time.time()
    with httpx.Client(http2=False) as client:
        for i, url in enumerate(urls):
            resp = client.get(url)
            print(f"  请求 {i+1} 完成: {resp.http_version} | {time.time() - start:.1f}s")
    http1_time = time.time() - start
    print(f"  总耗时: {http1_time:.1f}s（预期 ~3s，串行）")

    # --- HTTP/2: 多路复用（同一连接上并发） ---
    print(f"\n{'=' * 50}")
    print(f"HTTP/2: 并发发 {len(urls)} 个请求（每个 delay 1s）")
    print("=" * 50)
    import asyncio

    async def fetch_all():
        async with httpx.AsyncClient(http2=True) as client:
            start = time.time()
            tasks = [client.get(url) for url in urls]
            responses = await asyncio.gather(*tasks)
            for i, resp in enumerate(responses):
                print(f"  请求 {i+1} 完成: {resp.http_version} | {time.time() - start:.1f}s")
            return time.time() - start

    http2_time = asyncio.run(fetch_all())
    print(f"  总耗时: {http2_time:.1f}s（预期 ~1s，并发）")

    print(f"\n{'=' * 50}")
    print(f"加速比: {http1_time / http2_time:.1f}x")
    print("=" * 50)


# ========== 实验3: Server Push 的概念演示（伪代码） ==========
# 注意: 浏览器已于 2022 年移除 Server Push 支持，无法真实演示
# 这里用注释 + 伪代码说明它的设计意图和失败原因

def explain_server_push():
    """Server Push 概念解释"""

    print("""
╔══════════════════════════════════════════════════════════════╗
║            HTTP/2 Server Push: 兴与衰                        ║
╠══════════════════════════════════════════════════════════════╣
║                                                              ║
║  【设计意图】                                                 ║
║                                                              ║
║  传统流程:                                                    ║
║    客户端 → GET /index.html                                  ║
║    服务端 ← 返回 HTML                                        ║
║    客户端解析 HTML，发现需要 style.css 和 app.js              ║
║    客户端 → GET /style.css                                   ║
║    客户端 → GET /app.js                                      ║
║    (多了 1 个 RTT 的延迟)                                     ║
║                                                              ║
║  Server Push 流程:                                           ║
║    客户端 → GET /index.html                                  ║
║    服务端 ← 返回 HTML                                        ║
║    服务端 ← 主动推送 style.css (PUSH_PROMISE)                ║
║    服务端 ← 主动推送 app.js   (PUSH_PROMISE)                ║
║    (省掉 1 个 RTT，客户端还没请求就收到了)                     ║
║                                                              ║
╠══════════════════════════════════════════════════════════════╣
║                                                              ║
║  【为什么失败了？ — 2022 年 Chrome 移除支持】                  ║
║                                                              ║
║  1. 缓存浪费                                                 ║
║     服务端不知道客户端是否已缓存 style.css                    ║
║     → 推了客户端已有的资源 = 浪费带宽                         ║
║     → 没有协商机制（无法问"你要不要？"）                      ║
║                                                              ║
║  2. 优先级冲突                                                ║
║     推送的资源和正常请求共享带宽                               ║
║     → 推了不急的资源，反而拖慢了用户真正需要的资源             ║
║                                                              ║
║  3. 更好的替代方案出现                                        ║
║     103 Early Hints: 服务端提前告诉客户端"你可能需要这些"     ║
║     → 客户端自己决定要不要请求，尊重本地缓存                  ║
║     → 比 Push 更轻量、更灵活、不浪费带宽                     ║
║                                                              ║
║  4. 实际收益太小                                              ║
║     CDN + 缓存已经很快了，Push 省的那个 RTT 感知不明显        ║
║     复杂度 >> 收益                                            ║
║                                                              ║
╠══════════════════════════════════════════════════════════════╣
║                                                              ║
║  【和 LLM 场景的关系】                                        ║
║                                                              ║
║  Server Push 失败的教训:                                      ║
║    "服务端猜测客户端需要什么" 这个思路不靠谱                  ║
║                                                              ║
║  LLM Streaming 用 SSE 而不是 Server Push:                    ║
║    SSE = 客户端主动请求，服务端持续返回 (请求-响应模型)        ║
║    Push = 服务端主动推送，客户端被动接收 (推测模型)            ║
║                                                              ║
║  LLM 场景的特征:                                              ║
║    - 客户端发问 → 服务端流式回答 (天然的请求-响应)            ║
║    - 不需要服务端"猜"客户端要什么                             ║
║    - SSE 完美匹配: 一问一答，答案分块返回                     ║
║                                                              ║
╠══════════════════════════════════════════════════════════════╣
║                                                              ║
║  【协议演进时间线】                                            ║
║                                                              ║
║  HTTP/1.0  无 keep-alive，每请求开 TCP 连接                   ║
║    ↓                                                         ║
║  HTTP/1.1  keep-alive + chunked transfer (Week1 学过)        ║
║    ↓       SSE 基于此 (Week1-2 学过)                         ║
║    ↓       WebSocket 升级自此 (Week2 学过)                    ║
║    ↓                                                         ║
║  HTTP/2    二进制帧 + 多路复用 + Server Push (本节)           ║
║    ↓       Push 失败 → 103 Early Hints 替代                  ║
║    ↓                                                         ║
║  HTTP/3    QUIC (UDP) + 解决队头阻塞                          ║
║                                                              ║
╚══════════════════════════════════════════════════════════════╝
    """)


# ========== 运行 ==========
if __name__ == "__main__":
    # 先跑实验1: 协议对比
    # compare_protocols()

    # 再跑实验2: 多路复用（注意: 每个请求 delay 1s，总共约 4-5s）
    compare_multiplexing()

    # 最后看实验3: Server Push 概念
    # explain_server_push()

# ========== 你要观察的 ==========
# 1. 实验1: HTTP/1.1 和 HTTP/2 的 header 有什么可见差异？
# 2. 实验2: 多路复用的加速比是多少？为什么不是严格的 3x？
# 3. 实验3: Server Push 失败的根本原因是什么？和 LLM 选 SSE 有什么关系？
# 4. 串联思考: 从 HTTP/1.0 到 HTTP/3，每次升级解决了什么核心问题？
