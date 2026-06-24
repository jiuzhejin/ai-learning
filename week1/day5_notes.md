# Day5：模型选择与成本优化 + 周1复习

> AI 基础学习计划 · 阶段一 · 周1 · Day5
> 2026-05-07

## 今天做了什么

两件事：用三个不同复杂度的任务对比 Sonnet/Haiku 的 token 消耗、成本和回答质量，做规模化成本估算；回顾周1 全部内容，串联知识脉络。

## 同一任务，不同模型

### 实测数据

| 任务 | 模型 | input | output | 成本 | 耗时 |
|------|------|-------|--------|------|------|
| 简单分类 | Sonnet | 61 | 6 | $0.000273 | 3.71s |
| 简单分类 | Haiku | 60 | 6 | $0.000072 | 1.62s |
| 中等生成 | Sonnet | 63 | 420 | $0.006489 | 19.60s |
| 中等生成 | Haiku | 62 | 300 | $0.001250 | 3.70s |
| 复杂推理 | Sonnet | 93 | 1024 | $0.015639 | 21.58s |
| 复杂推理 | Haiku | 92 | 1024 | $0.004170 | 7.30s |

### 关键发现

1. **简单分类：Haiku 完全够用。** 两个模型都答对"负面"，Haiku 更快更便宜，用 Sonnet 纯浪费。

2. **中等生成：Haiku 反而更省。** Haiku 回答更简洁（300 vs 420 output tokens），质量也够用，成本只有 Sonnet 的 1/5。

3. **复杂推理：两个都撞 max_tokens 上限。** 都输出了 1024 tokens，质量差异需要仔细对比内容才能判断。

4. **Haiku 速度优势明显。** 中等任务 3.70s vs 19.60s，快 5 倍。用户体验差异很大。

### 模型定价（OFOX，$/MTok）

| | Opus 4.6 | Sonnet 4.6 | Haiku 4.5 |
|---|---|---|---|
| Input | $15 | $3 | $0.80 |
| Output | $75 | $15 | $4 |
| Cache Read | $6.3 | $1.5 | $1.2 |
| Cache Write (5m) | $6.25 | $1.75 | $1.05 |
| Cache Write (1h) | $18.75 | $3.75 | $1.05 |

Opus 是 Haiku 的约 19 倍（input 18.75x, output 18.75x）。

## 规模化成本估算

场景：AI 客服机器人，日均 10,000 对话，每次 5 轮，每轮 500 input + 200 output tokens。

| 模型 | 月成本 | 年成本 | 相对 Haiku |
|------|--------|--------|-----------|
| Opus | $33,750 | $405,000 | 18.8x |
| Sonnet | $6,750 | $81,000 | 3.75x |
| Haiku | $1,800 | $21,600 | 1x |

**全用 Opus 年 40 万美金，全用 Haiku 只要 2 万。** 模型选择是成本优化最大的杠杆。

## 降成本五板斧（周1 汇总）

| 手段 | 来源 | 原理 |
|------|------|------|
| 模型路由 | Day5 | 简单任务→Haiku，复杂→Sonnet，按需分发 |
| 控制 output 长度 | Day2+Day3 | output 单价 5 倍，少生成就少花钱 |
| stop_sequences | Day2 | 只取需要的部分，截停后面不生成 |
| 上下文截断/摘要 | Day4 | 控制多轮对话 input 线性增长 |
| Prompt Caching | 还没学 | system prompt 等重复内容缓存复用 |

## 周1 知识串联

### 一条主线：成本

- Day1：API 无状态 → 每次重发历史 → 成本线性增长的根因
- Day2：stop_sequences → 不生成就不花钱
- Day3：output 单价 5 倍 → 控制输出是第一优先级
- Day4：摘要压缩 → 一次性压缩成本换持续节省
- Day5：模型路由 → 同样质量选最便宜的模型

### 三个核心认知

1. **API 是无状态的** — 没有记忆，"多轮对话"是客户端全量重发制造的幻觉
2. **Token 是唯一的货币** — 所有决策最终都体现在 token 消耗上
3. **Output 比 Input 贵得多** — 控制输出长度、选对模型，比优化输入更有效

### 穿插内容回顾

| 天 | 穿插 | 要点 |
|---|------|------|
| Day1 | SSE 协议原理 | 服务端单向推送，基于 HTTP |
| Day2 | HTTP Chunked Transfer | SSE 的底层传输机制，无 Content-Length |
| Day3 | curl 观察 SSE | 事件生命周期：start → delta×N → stop |
| Day4 | EventSource API | 浏览器原生 SSE 消费，但不适合 LLM（GET only + 自动重连有害） |
| Day5 | 复习整理 | — |

分层关系：TCP 字节流 → Chunked 编码 → SSE 事件 → SDK/fetch 解析为应用对象

### 埋下的伏笔

| 伏笔 | 埋在 | 后续 |
|------|------|------|
| Prompt Caching | Day3 system prompt 每轮重发 | 阶段二 |
| 模型路由 | Day5 Haiku vs Sonnet | 周15 |
| 长上下文 vs RAG | Day4 上下文管理 | 阶段二 |
| Extended Thinking | Day2 effort 参数 | 周2 |

## 产出

- `day5_model_test.py` — 测试 OFOX 可用模型
- `day5_cost_compare.py` — 模型成本对比 + 规模化估算
- `day5_notes.md` — 本文
