# Day4 穿插: 超时与重试
#
# 前置：周3 Day3 学了 Keep-Alive（连接层），今天学请求层的超时和重试
# 和 LLM 的关系：API 调用可能超时（模型推理慢、网络抖动），需要策略应对

import time
import http.client
import json
import socket

# ========================================================================
# Part 1: 超时的三个层次
# ========================================================================

def experiment_1_timeout_layers():
    """超时不是一个东西，而是三个层次"""
    print("=" * 60)
    print("Part 1: 超时的三个层次")
    print("=" * 60)

    print("""
┌─────────────────────────────────────────────────────────┐
│ 层次1: 连接超时 (connect timeout)                        │
│   TCP 握手超时 — 服务器是否可达                           │
│   典型值: 5-10s                                         │
│   场景: 服务器宕机、网络不通、DNS 解析失败                 │
│                                                         │
│ 层次2: 读超时 (read timeout)                             │
│   连接建好了，但服务器迟迟不返回数据                       │
│   典型值: 30-120s（LLM 场景可能需要更长）                 │
│   场景: 服务器处理慢、模型推理时间长                       │
│                                                         │
│ 层次3: 总超时 (total timeout)                            │
│   从发起请求到收到完整响应的总时间                         │
│   典型值: 60-300s                                       │
│   场景: 连接快但传输慢（大文件）、streaming 长时间推送      │
└─────────────────────────────────────────────────────────┘

LLM API 的特殊性:
  · 非 streaming: read timeout 可能很长（模型推理 10-60s）
  · Streaming: 首 token 后持续收数据，read timeout 不好设
  · Extended Thinking: 推理时间更不可预测（周2 Day4: TTFT 最高 27s）
""")

    # 实测连接超时
    print("--- 实测: 连接超时 ---")
    start = time.time()
    try:
        # 连接一个不存在的 IP，触发连接超时
        conn = http.client.HTTPConnection("192.0.2.1", timeout=3)  # RFC 5737 测试地址
        conn.request("GET", "/")
        conn.getresponse()
    except socket.timeout:
        elapsed = time.time() - start
        print(f"  socket.timeout: {elapsed:.1f}s（设了 3s）")
    except OSError as e:
        elapsed = time.time() - start
        print(f"  OSError: {e} ({elapsed:.1f}s)")
    except Exception as e:
        elapsed = time.time() - start
        print(f"  {type(e).__name__}: {e} ({elapsed:.1f}s)")

    # 实测正常连接 vs 超时
    print("\n--- 实测: 正常请求 ---")
    start = time.time()
    try:
        conn = http.client.HTTPSConnection("httpbin.org", timeout=10)
        conn.request("GET", "/delay/2")  # 服务端延迟 2 秒返回
        resp = conn.getresponse()
        resp.read()
        elapsed = time.time() - start
        print(f"  /delay/2 → {resp.status}, 耗时 {elapsed:.1f}s")
        conn.close()
    except Exception as e:
        elapsed = time.time() - start
        print(f"  错误: {e} ({elapsed:.1f}s)")


# ========================================================================
# Part 2: 重试策略
# ========================================================================

def experiment_2_retry_strategies():
    """三种重试策略对比"""
    print("\n" + "=" * 60)
    print("Part 2: 重试策略")
    print("=" * 60)

    print("""
策略1: 固定间隔重试
  失败 → 等 1s → 重试 → 等 1s → 重试 → ...
  问题: 如果服务器过载，所有客户端同时重试加剧压力（惊群效应）

策略2: 指数退避 (Exponential Backoff)
  失败 → 等 1s → 重试 → 等 2s → 重试 → 等 4s → 重试 → 等 8s → ...
  优点: 压力递减，给服务器恢复时间
  问题: 多个客户端仍然同步退避

策略3: 指数退避 + 抖动 (Jitter)
  失败 → 等 random(0, 1s) → 重试 → 等 random(0, 2s) → 等 random(0, 4s)
  优点: 打散客户端的重试时间，避免同步踩踏
  这是业界标准做法（AWS、Google、Anthropic SDK 都用这个）
""")

    import random

    print("--- 三种策略的等待时间模拟 ---")
    print(f"{'重试次数':>8} | {'固定 1s':>8} | {'指数退避':>8} | {'退避+抖动':>10}")
    print("-" * 50)

    for attempt in range(1, 6):
        fixed = 1.0
        exponential = min(2 ** (attempt - 1), 30)  # cap 30s
        jitter = random.uniform(0, exponential)
        print(f"  第{attempt}次   |  {fixed:>5.1f}s  |  {exponential:>5.1f}s  |  {jitter:>7.2f}s")

    print(f"\n  固定间隔: 5次共等 5.0s（服务器压力不减）")
    total_exp = sum(min(2**(i-1), 30) for i in range(1,6))
    print(f"  指数退避: 5次共等 {total_exp:.0f}s（但所有客户端同步）")
    print(f"  退避+抖动: 随机分散（推荐）")


# ========================================================================
# Part 3: 实现一个带重试的 HTTP 客户端
# ========================================================================

def retry_request(host, path, max_retries=3, base_delay=1.0, timeout=5):
    """指数退避 + 抖动的重试实现"""
    import random

    for attempt in range(max_retries + 1):
        try:
            start = time.time()
            conn = http.client.HTTPSConnection(host, timeout=timeout)
            conn.request("GET", path)
            resp = conn.getresponse()
            body = resp.read()
            elapsed = time.time() - start

            if resp.status >= 500:
                # 5xx 可以重试
                raise Exception(f"HTTP {resp.status}")

            conn.close()
            return {
                "status": resp.status,
                "body_len": len(body),
                "elapsed": elapsed,
                "attempts": attempt + 1,
            }

        except Exception as e:
            if attempt < max_retries:
                delay = min(base_delay * (2 ** attempt), 30)
                jitter = random.uniform(0, delay)
                print(f"  [重试 {attempt+1}/{max_retries}] {e} → 等 {jitter:.2f}s")
                time.sleep(jitter)
            else:
                return {"error": str(e), "attempts": attempt + 1}


def experiment_3_retry_demo():
    """实测重试"""
    print("\n" + "=" * 60)
    print("Part 3: 重试实测")
    print("=" * 60)

    # 成功的请求
    print("\n--- 正常请求（不需要重试）---")
    result = retry_request("httpbin.org", "/status/200")
    print(f"  结果: {result}")

    # 触发 500 错误的请求
    print("\n--- 5xx 错误（触发重试）---")
    result = retry_request("httpbin.org", "/status/500", max_retries=3)
    print(f"  结果: {result}")

    # 超时的请求
    print("\n--- 超时（触发重试）---")
    result = retry_request("httpbin.org", "/delay/10", max_retries=2, timeout=2)
    print(f"  结果: {result}")


# ========================================================================
# Part 4: 什么时候该重试，什么时候不该
# ========================================================================

def experiment_4_when_to_retry():
    """重试的判断标准"""
    print("\n" + "=" * 60)
    print("Part 4: 什么该重试，什么不该")
    print("=" * 60)

    print("""
✅ 应该重试:
  · 5xx 服务端错误（500/502/503）— 服务端临时故障
  · 超时 — 网络抖动或服务端慢
  · 429 Too Many Requests — 限流，退避后重试
  · 连接被重置 — 网络瞬断

❌ 不应该重试:
  · 4xx 客户端错误（400/401/403/404）— 你的请求有问题，重试也一样
  · 参数校验失败 — 改参数再发
  · 认证失败（401/403）— 换 token 不是重试

⚠️ 要小心重试:
  · POST 请求 — 不幂等！重试可能重复创建（LLM API 的 POST 是幂等的吗？）
  · 写操作 — 超时不代表失败，可能服务端已成功但响应丢了

LLM API 的特殊考虑:
  · API 调用是 POST，但是幂等的（相同 input 可以安全重试）
  · 429 很常见 — Anthropic 有 rate limit，SDK 内置了自动重试
  · Streaming 中断 — 不能从断点续传，只能重新请求（整个 output 重新生成）
  · 成本注意 — 每次重试都花钱！重试 3 次 = 花 3 倍（和普通 API 不同）

Anthropic SDK 内置重试:
  client = anthropic.Anthropic(
      max_retries=2,      # 默认 2 次重试
      timeout=600.0,      # 默认 10 分钟总超时
  )
  # SDK 自动处理 429/5xx/连接错误
  # 用指数退避 + 抖动
  # 你通常不需要自己写重试逻辑
""")


# ========================================================================
# Part 5: Go 的超时与重试实践
# ========================================================================

def experiment_5_go_practice():
    """Go 里的超时和重试"""
    print("\n" + "=" * 60)
    print("Part 5: Go 里的超时与重试")
    print("=" * 60)

    print("""
Go 的超时设置（三层）:

  transport := &http.Transport{
      DialContext: (&net.Dialer{
          Timeout:   5 * time.Second,   // 连接超时
      }).DialContext,
      TLSHandshakeTimeout: 5 * time.Second,  // TLS 握手超时
      ResponseHeaderTimeout: 30 * time.Second, // 等响应头超时
  }

  client := &http.Client{
      Transport: transport,
      Timeout:   60 * time.Second,  // 总超时（含读 body）
  }

注意 context 超时:
  // 更推荐用 context 控制超时——可以跨 goroutine 取消
  ctx, cancel := context.WithTimeout(context.Background(), 30*time.Second)
  defer cancel()
  req, _ := http.NewRequestWithContext(ctx, "GET", url, nil)
  resp, err := client.Do(req)

  // context.Timeout vs client.Timeout:
  // context 更灵活——可以按请求设不同超时
  // client.Timeout 是全局的

Go 的重试:
  // 标准库没有内置重试，常用第三方库:
  // - hashicorp/go-retryablehttp
  // - avast/retry-go
  // 或者自己写（很简单）:

  for attempt := 0; attempt < maxRetries; attempt++ {
      resp, err := client.Do(req)
      if err == nil && resp.StatusCode < 500 {
          return resp, nil  // 成功
      }
      delay := time.Duration(1<<attempt) * time.Second  // 指数退避
      jitter := time.Duration(rand.Int63n(int64(delay))) // 抖动
      time.Sleep(jitter)
  }
""")


# ========================================================================
# 主入口
# ========================================================================
if __name__ == "__main__":
    import sys

    parts = {
        "1": ("超时的三个层次", experiment_1_timeout_layers),
        "2": ("重试策略", experiment_2_retry_strategies),
        "3": ("重试实测", experiment_3_retry_demo),
        "4": ("什么该重试什么不该", experiment_4_when_to_retry),
        "5": ("Go 实践", experiment_5_go_practice),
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
        print("用法: python day4_timeout_retry.py <part>")
        print("可选: 1, 2, 3, 4, 5, all")
        print()
        for k, (name, _) in parts.items():
            print(f"  {k}: {name}")
