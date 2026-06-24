# Week3 Day3: Server-side Tools + Keep-Alive

## 主线：Server-side Tools

### Client Tool vs Server-side Tool

| | Client Tool | Server-side Tool |
|---|---|---|
| 谁执行 | 你（本地） | Anthropic（服务端） |
| block type | `tool_use` | `server_tool_use` |
| ID 前缀 | `toolu_` | `srvtoolu_` |
| stop_reason | `tool_use`（等你执行） | `end_turn`（已完成） |
| 结果位置 | 你发 tool_result 回去 | 同一响应的下一个 block |
| API 轮次 | 至少 2 轮 | 1 轮 |
| 能看到原文 | 能 | 不能（encrypted_content） |
| 能过滤结果 | 能 | 不能 |

### 目前的 Server-side Tools

- **web_search**: 模型自主搜索互联网，$10/1000次
- **code_execution**: 模型写 Python 代码在沙箱执行（5GB RAM, 无网络, Python 3.11）
- 还有 web_fetch、text_editor 等

### 混合场景的 Agentic Loop 改动

和 Day1-2 的 loop 相比只加两点：
1. 处理 `tool_use` 时跳过 `server_tool_use`（按 block.type 区分）
2. 新增 `pause_turn` 分支：server-side 执行太久中途暂停，把响应原样放回 messages 继续请求

一次响应中可能同时包含 server-side 结果 + client tool 请求。stop_reason 是 `tool_use` 说明还有 client tool 等你执行，server-side 部分已经在响应中完成了。

### 选型决策

- 通用能力（搜网页、跑代码）→ Server-side（零实现成本）
- 特有能力（读本地文件、调内部 API）→ Client Tool（完全控制）
- 需要安全审计 → Client Tool（server-side 的 encrypted_content 不可审计）
- 混合使用完全可以，loop 改动很小

### code_execution vs client run_command

- server: 沙箱隔离、只有 Python、无网络、Anthropic 承担安全
- client: 跑在你机器上、什么都能跑、能访问本地资源、安全风险是你的
- code_execution 的杀手场景：精确计算、数据分析、验证推理（周2 Day4 的"模型心算会错"）

### 限制

- OFOX 代理不支持 server-side tools（静默忽略，不报错）
- 国内代理 APIYI、ClaudeAPI 声称支持，或用 Anthropic 官方直连

## 今日认知变化

1. **Server-side tool 本质是 Anthropic 替你执行**——和 client tool 用同一个 tools 数组声明，但格式不同（有 type 字段，没有 input_schema）
2. **代价是控制权**——encrypted_content 意味着你看不到模型读了什么，无法审计、无法过滤
3. **agentic loop 改动极小**——只需按 block.type 区分，server-side 部分不需要你做任何事
4. **pause_turn 是新的 stop_reason**——server-side 执行太久会中途暂停，你只需把响应原样发回继续
5. **验证 server-side 是否真的执行了：看 usage.server_tool_use + 问实时问题验证回答质量**
6. **代理兼容性是现实问题**——不是所有代理都透传 server-side tools，OFOX 会静默吞掉

## 穿插：HTTP Keep-Alive

### 核心概念

- HTTP/1.0: 每个请求一个 TCP 连接（已淘汰）
- HTTP/1.1: 默认 Keep-Alive，一条连接串行复用多个请求
- HTTP/2: 一条连接并行复用多个请求（多路复用）
- 共同点都是省 TCP+TLS 握手，区别在串行 vs 并行

### 实测数据

- 5 次请求，keep-alive 比每次新建连接快 2x，省 4 秒
- 每次 TCP+TLS 握手约 1 秒（到 httpbin.org）

### 和 LLM 的关系

- agentic loop 3-5 轮 tool 调用，keep-alive 省 2-4 次握手
- SDK（anthropic.Anthropic()）内部用 httpx.Client 自带连接池，自动 keep-alive
- 关键：client 对象要创建一次复用，不要每次请求都新建
- SSE streaming 能持续推送 token，前提就是 Keep-Alive 保持连接

### 连接层次串联（周1-3 穿插总览）

```
TCP → TLS → HTTP(Keep-Alive/Chunked/HTTP2多路复用) → SSE/WebSocket/REST
```

Keep-Alive 是 HTTP 层，让一条 TCP+TLS 连接被多个请求复用，是 SSE 和 HTTP/2 的前提条件。

## 产出文件

- day3_server_tools.py — server-side tools 响应结构分析（模拟）
- day3_keepalive.py — HTTP keep-alive 实验
- day3_notes.md — 本文件
