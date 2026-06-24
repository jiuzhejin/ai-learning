# Day3 穿插: HTTP Keep-Alive（持久连接）
#
# 前置知识回顾：
# - 周1 Day2: HTTP chunked transfer（SSE 的底层传输）
# - 周2 Day1: WebSocket（全双工，需要长连接）
# - 周2 Day3: SSE 服务端实现（基于 HTTP 长连接）
# - 周3 Day2: HTTP/2 多路复用（在一条连接上并行多个请求）
#
# 今天的问题：这些技术都依赖"连接不断开"——但 HTTP 不是"请求-响应-断开"吗？
# Keep-Alive 就是解决这个问题的。

import http.client
import socket
import time
import json
import ssl

# ========================================================================
# Part 1: HTTP/1.0 vs HTTP/1.1 — 连接复用的演进
# ========================================================================
#
# HTTP/1.0（1996）: 每个请求一个 TCP 连接
#   请求1: TCP握手 → 发请求 → 收响应 → 断开
#   请求2: TCP握手 → 发请求 → 收响应 → 断开
#   请求3: TCP握手 → 发请求 → 收响应 → 断开
#   问题：每次握手 1.5 RTT，HTTPS 还要加 TLS 握手（再多 1-2 RTT）
#
# HTTP/1.1（1997）: 默认 Keep-Alive
#   TCP握手 → 请求1→响应1 → 请求2→响应2 → 请求3→响应3 → 空闲超时后断开
#   一条连接复用多次请求，省掉了重复握手的开销
#
# 关键：HTTP/1.1 的 Keep-Alive 是默认开启的（Connection: keep-alive）
#       要关闭才需要显式声明 Connection: close

def experiment_1_connection_header():
    """观察 HTTP/1.1 的 Connection header"""
    print("=" * 60)
    print("Part 1: HTTP/1.1 Connection Header 观察")
    print("=" * 60)

    # 用底层 http.client 观察连接行为
    # httpx/requests 会自动管理连接池，底层看不到

    conn = http.client.HTTPSConnection("httpbin.org", timeout=10)

    # 请求1
    print("\n--- 请求 1 ---")
    conn.request("GET", "/headers")
    resp1 = conn.getresponse()
    data1 = json.loads(resp1.read())
    print(f"  状态: {resp1.status}")
    print(f"  Connection header: {resp1.getheader('Connection', '未设置')}")
    print(f"  Keep-Alive header: {resp1.getheader('Keep-Alive', '未设置')}")

    # 请求2 — 复用同一个 conn 对象（同一条 TCP 连接）
    print("\n--- 请求 2（复用连接）---")
    conn.request("GET", "/ip")
    resp2 = conn.getresponse()
    data2 = json.loads(resp2.read())
    print(f"  状态: {resp2.status}")
    print(f"  IP: {data2.get('origin', 'unknown')}")
    print(f"  Connection header: {resp2.getheader('Connection', '未设置')}")

    # 请求3 — 还是同一条连接
    print("\n--- 请求 3（继续复用）---")
    conn.request("GET", "/user-agent")
    resp3 = conn.getresponse()
    data3 = json.loads(resp3.read())
    print(f"  状态: {resp3.status}")
    print(f"  User-Agent: {data3.get('user-agent', 'unknown')}")

    conn.close()
    print("\n  手动关闭连接")

    print("\n结论:")
    print("  3 个请求只建了 1 条 TCP 连接（1 次握手 + 1 次 TLS 握手）")
    print("  HTTP/1.1 默认 keep-alive，不需要额外配置")


# ========================================================================
# Part 2: Keep-Alive 的参数 — timeout 和 max
# ========================================================================

def experiment_2_keepalive_params():
    """观察 Keep-Alive 参数"""
    print("\n" + "=" * 60)
    print("Part 2: Keep-Alive 参数")
    print("=" * 60)

    # 不同服务器对 Keep-Alive 的配置不同
    targets = [
        ("httpbin.org", "/headers"),
        ("api.github.com", "/"),
        ("www.baidu.com", "/"),
    ]

    for host, path in targets:
        print(f"\n--- {host} ---")
        try:
            conn = http.client.HTTPSConnection(host, timeout=5)
            conn.request("GET", path, headers={"Connection": "keep-alive"})
            resp = conn.getresponse()
            resp.read()  # 必须读完 body

            connection = resp.getheader("Connection", "未设置")
            keepalive = resp.getheader("Keep-Alive", "未设置")
            print(f"  Connection: {connection}")
            print(f"  Keep-Alive: {keepalive}")

            # Keep-Alive header 格式: timeout=5, max=100
            # timeout: 空闲多久后断开（秒）
            # max: 这条连接最多处理多少个请求
            if keepalive != "未设置":
                print(f"  ↑ 解读: ", end="")
                parts = [p.strip() for p in keepalive.split(",")]
                for part in parts:
                    if part.startswith("timeout="):
                        print(f"空闲 {part.split('=')[1]}s 后断开 ", end="")
                    elif part.startswith("max="):
                        print(f"最多 {part.split('=')[1]} 个请求", end="")
                print()

            conn.close()
        except Exception as e:
            print(f"  错误: {e}")

    print("\n结论:")
    print("  Keep-Alive 参数由服务端决定，客户端只能建议")
    print("  timeout: 连接空闲超时（常见 5-120s）")
    print("  max: 单连接最大请求数（常见 100-1000）")
    print("  很多服务器不返回 Keep-Alive header，但连接仍然保持")


# ========================================================================
# Part 3: Keep-Alive 的性能收益 — 实测对比
# ========================================================================

def experiment_3_performance():
    """对比 keep-alive 复用 vs 每次新建连接的耗时"""
    print("\n" + "=" * 60)
    print("Part 3: Keep-Alive 性能收益实测")
    print("=" * 60)

    N = 5
    host = "httpbin.org"
    path = "/status/200"

    # 方案 A: 每次新建连接（模拟 HTTP/1.0）
    print(f"\n方案 A: 每次新建连接（{N} 次请求）")
    start = time.time()
    for i in range(N):
        conn = http.client.HTTPSConnection(host, timeout=10)
        conn.request("GET", path)
        resp = conn.getresponse()
        resp.read()
        conn.close()  # 每次关闭
    time_no_keepalive = time.time() - start
    print(f"  总耗时: {time_no_keepalive:.2f}s")
    print(f"  平均每请求: {time_no_keepalive/N:.3f}s")

    # 方案 B: 复用连接（HTTP/1.1 keep-alive）
    print(f"\n方案 B: 复用连接 Keep-Alive（{N} 次请求）")
    start = time.time()
    conn = http.client.HTTPSConnection(host, timeout=10)
    for i in range(N):
        conn.request("GET", path)
        resp = conn.getresponse()
        resp.read()
    conn.close()  # 最后才关
    time_keepalive = time.time() - start
    print(f"  总耗时: {time_keepalive:.2f}s")
    print(f"  平均每请求: {time_keepalive/N:.3f}s")

    if time_no_keepalive > 0:
        speedup = time_no_keepalive / time_keepalive
        saved = time_no_keepalive - time_keepalive
        print(f"\n对比:")
        print(f"  加速比: {speedup:.1f}x")
        print(f"  节省: {saved:.2f}s")
        print(f"  省掉了: {N-1} 次 TCP+TLS 握手")


# ========================================================================
# Part 4: Keep-Alive 和 LLM API 的关系
# ========================================================================

def experiment_4_llm_relevance():
    """Keep-Alive 在 LLM API 调用场景的意义"""
    print("\n" + "=" * 60)
    print("Part 4: Keep-Alive 和 LLM API 的关系")
    print("=" * 60)

    print("""
LLM API 调用场景分析：

┌──────────────────────────────────────────────────────────┐
│ 场景1: 单次问答                                          │
│   用户问一个问题 → 调一次 API → 返回结果                  │
│   Keep-Alive 价值: 低（只有一次请求）                     │
│                                                          │
│ 场景2: Agentic Loop（你在 Day1-2 写的）                  │
│   用户问题 → 调API → tool_use → 调API → tool_use → ...  │
│   Keep-Alive 价值: 高！每轮复用连接省 TCP+TLS 握手       │
│   典型 3-5 轮，省 2-4 次握手 ≈ 200-800ms                 │
│                                                          │
│ 场景3: 多轮对话                                          │
│   用户消息1 → API → 用户消息2 → API → ...                │
│   Keep-Alive 价值: 取决于间隔                             │
│   · 用户打字快（<30s）→ 连接还在，有收益                  │
│   · 用户慢慢想（>60s）→ 连接已超时断开，无收益            │
│                                                          │
│ 场景4: 批量处理（跑 eval、批量分析）                      │
│   循环调 100 次 API                                       │
│   Keep-Alive 价值: 极高！省 99 次握手                     │
└──────────────────────────────────────────────────────────┘

SDK 帮你做了什么？
  anthropic.Anthropic() 内部用 httpx.Client (HTTP/1.1)
  httpx.Client 自带连接池，自动 keep-alive 复用
  你不需要手动管理——但理解原理能帮你排查性能问题

  # 如果你这样写——每次创建新 client——连接不会复用！
  for query in queries:
      client = anthropic.Anthropic(...)  # ❌ 每次新建
      client.messages.create(...)

  # 应该这样——复用 client——连接自动复用
  client = anthropic.Anthropic(...)      # ✅ 创建一次
  for query in queries:
      client.messages.create(...)         # 底层复用 TCP 连接
""")


# ========================================================================
# Part 5: 连接层次总复习——串联所有穿插内容
# ========================================================================

def experiment_5_connection_stack():
    """从 TCP 到 Application 的连接层次"""
    print("\n" + "=" * 60)
    print("Part 5: 连接层次总复习")
    print("=" * 60)

    print("""
周1-3 穿插学习的网络知识，按层次串联：

Layer 4: TCP
  ├── 三次握手建连接（1.5 RTT）
  ├── 四次挥手断连接
  └── 字节流传输（无消息边界）
        │
Layer 4.5: TLS
  ├── 握手协商加密（1-2 RTT）
  └── 加密所有上层数据
        │
Layer 7: HTTP
  ├── HTTP/1.0: 每请求一连接（已淘汰）
  ├── HTTP/1.1: Keep-Alive 复用连接 ← 今天
  │     ├── Chunked Transfer    ← 周1 Day2
  │     └── 队头阻塞（一个慢请求挡住后面所有）
  ├── HTTP/2: 多路复用          ← 周3 Day2
  │     ├── 一条连接并行多个 stream
  │     ├── Server Push（已死）
  │     └── 仍有 TCP 层队头阻塞
  └── HTTP/3: QUIC（UDP based） ← 周3 Day2 提到
        └── 彻底解决队头阻塞
        │
Layer 7+: Application Protocol
  ├── SSE（Server-Sent Events） ← 周1 Day3, 周2 Day3
  │     └── 基于 HTTP 长连接的单向推送
  │     └── LLM streaming 的标准选择
  ├── WebSocket                 ← 周2 Day1
  │     └── HTTP 升级后的全双工
  │     └── 适合双向实时通信
  └── REST API
        └── 请求-响应模型
        └── LLM 非 streaming 调用

Keep-Alive 是哪一层？
  HTTP 层。它让一条 TCP+TLS 连接被多个 HTTP 请求复用。
  没有 Keep-Alive，SSE/Streaming 都无法工作——
  因为 SSE 本质是一个长时间不结束的 HTTP 响应。

关键认知：
  SSE streaming 之所以能持续推送 token，
  是因为底层 HTTP 连接被 Keep-Alive 保持着。
  Keep-Alive 是 SSE 和 HTTP/2 多路复用的前提条件。
""")


# ========================================================================
# 主入口
# ========================================================================
if __name__ == "__main__":
    import sys

    parts = {
        "1": ("Connection Header 观察", experiment_1_connection_header),
        "2": ("Keep-Alive 参数", experiment_2_keepalive_params),
        "3": ("性能收益实测", experiment_3_performance),
        "4": ("LLM API 的关系", experiment_4_llm_relevance),
        "5": ("连接层次总复习", experiment_5_connection_stack),
    }

    if len(sys.argv) > 1:
        key = sys.argv[1]
        if key in parts:
            name, func = parts[key]
            func()
        elif key == "all":
            for k, (name, func) in parts.items():
                func()
        else:
            print(f"未知: {key}. 可选: {', '.join(parts.keys())}, all")
    else:
        print("用法: python day3_keepalive.py <part>")
        print("可选: 1, 2, 3, 4, 5, all")
        print()
        for k, (name, _) in parts.items():
            print(f"  {k}: {name}")
