# Day1：跑通第一次 LLM API 调用

> AI 基础学习计划 · 阶段一 · 周1 · Day1
> 2026-04-22

## 今天做了什么

通过 OFOX 代理，分别跑通了 Anthropic（Claude）和 OpenAI（GPT-4o）的 API 调用，并用 curl 实测了 SSE streaming。然后花了大量时间阅读 Anthropic Messages API 的完整文档。

## 两家 API 的核心差异

### 请求结构

| | Anthropic | OpenAI |
|---|---|---|
| 端点 | `/v1/messages` | `/v1/chat/completions` |
| 认证 | `x-api-key` header | `Authorization: Bearer` header |
| system prompt | **独立的 `system` 参数** | 放在 messages 里 `role: "system"` |
| max_tokens | **必填** | 可选 |

Anthropic 把 system prompt 从 messages 里拎出来做顶级参数，语义上更清晰。max_tokens 强制必填则是在逼你主动思考成本。

### 响应结构

```
Anthropic: message.content[0].text
OpenAI:    response.choices[0].message.content
```

同样一句中文 prompt，两家的 token 数不一样（Anthropic 19 vs OpenAI 14），因为 tokenizer 不同。

## messages 里的 role

| role | 谁 | 用途 |
|------|---|------|
| user | 用户 | 你的提问 |
| assistant | 模型 | 模型之前的回复 |
| system | 系统 | 设定行为规则（Anthropic 不用这个 role，用独立参数） |

**关键认知：API 是无状态的。** 模型没有记忆，每次请求都要把完整对话历史塞进 messages 数组。这意味着随着对话变长，input token 会越来越多，成本也越来越高。

## SSE（Server-Sent Events）

SSE 是 LLM streaming 的基础协议。普通请求是等全部生成完一次性返回，streaming 是边生成边推送。

用 curl 实测后看到的数据流结构：
1. `message_start` → 消息 ID、模型名
2. `content_block_delta` → **核心**，每个 delta 带一小段文本，逐步推送
3. `content_block_stop` → 内容结束
4. `message_delta` → stop_reason + 最终 token 用量
5. `message_stop` → 连接关闭

每条消息格式是 `event:` + `data:`，用 `\n\n` 分隔。

## Messages API 文档阅读笔记

### 请求参数分层

**必填：** model、messages、max_tokens

**控制输出质量（新参数体系）：**
- `output_config.effort` — low/medium/high/xhigh/max，控制模型"用力程度"
- `output_config.format` — structured outputs，用 json_schema 强制输出格式
- `thinking` — extended thinking，让模型先深度思考再回答，有 enabled/disabled/adaptive 三种模式

**控制输出行为：**
- `stop_sequences` — 遇到指定文本立刻停止生成
- `stream` — 开启 SSE 流式输出

### temperature 已经 Deprecated

这是今天最大的发现。Anthropic 在 Opus 4.6 之后的模型废弃了 temperature 参数，只接受 1.0（默认值），其他值返回 400。

取代它的是 `output_config.effort`。从"调随机性"变成"调思考力度"，是更高层的抽象。

### 响应里的 stop_reason

6 种值，重点关注：
- `end_turn` — 正常说完
- `max_tokens` — **被截断了**，说明 max_tokens 设小了
- `tool_use` — 模型要调工具（Week 3 再学）
- `pause_turn` — 长任务暂停，可以续传

### max_tokens 和成本

- max_tokens 只控制 output，是上限不是固定消耗
- 模型说完就停，**按实际输出计费**
- output 单价是 input 的 5 倍（Opus: $5 vs $25 / MTok）
- 所以控制输出长度比控制输入更重要

### 两个实用技巧

**1. 用 assistant 前缀约束输出格式：**
```json
[
  {"role": "user", "content": "答案选哪个？(A) Sol (B) Helios (C) Sun"},
  {"role": "assistant", "content": "答案是 ("}
]
```
模型会接着 `(` 往下生成，直接输出 `B)`。

**2. content 可以是数组，支持多模态：**
```json
{"role": "user", "content": [
  {"type": "text", "text": "这张图是什么？"},
  {"type": "image", "source": {"type": "url", "url": "..."}}
]}
```

## 当前模型格局

| 模型 | 定位 | 上下文 | 最大输出 | 价格 (input/output per MTok) |
|------|------|--------|---------|-----|
| Opus 4.7 | 最强，复杂推理+agentic coding | 1M | 128k | $5 / $25 |
| Sonnet 4.6 | 性价比，速度+智能平衡 | 1M | 64k | $3 / $15 |
| Haiku 4.5 | 最快最便宜 | 200k | 64k | $1 / $5 |

Sonnet 4.0 和 Opus 4.0 已 deprecated，2026-06-15 下线。

## 今天的认知变化

1. **API 在快速进化** — temperature 都能 deprecated，学习必须对着最新文档，不能看过时教程
2. **无状态设计的成本代价** — 多轮对话每次都要发完整历史，input token 线性增长
3. **Output 比 Input 贵 5 倍** — 这解释了为什么 max_tokens 是必填参数
4. **1M 上下文窗口** — 这改变了 RAG 的必要性，很多场景直接塞原文就行了

## 产出

- `day1_first_call.py` — Anthropic + OpenAI 双 API 调用
- `day1_sse_test.sh` — curl 观察 SSE streaming 数据流
