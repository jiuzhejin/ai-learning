# 周5 Day2: 长上下文 vs RAG 成本对比

## 三种方案

- A. 长上下文：每次全文塞进 context
- B. 长上下文 + Prompt Caching：首次写缓存（贵 25%），后续读缓存（省 90%）
- C. RAG：一次性 embedding，每次只检索 top-k 片段

## 核心数据

### 单次查询成本 (Sonnet)
| 文档大小 | A.长上下文 | C.RAG | A/C 倍数 |
|---------|-----------|-------|---------|
| 10K     | $0.038    | $0.016 | 2x     |
| 100K    | $0.308    | $0.016 | 20x    |
| 1M      | $3.01     | $0.016 | 193x   |

RAG 成本不随文档大小变化（始终只传 2,700 tokens），长上下文线性增长。

### 真实场景：500K 文档，月 2200 次查询 (Sonnet)
- A. 长上下文: $3,318/月
- B. + Caching: $348/月
- C. RAG: $34/月

### 成本拆解 (100K, 10 次查询)
- A: input 占 97.5%，output 占 2.5%
- C: embedding 占 1.3%，LLM 调用占 98.7%

## 今日认知变化

1. **Prompt Caching 不是"加上就行"** — cache_write 比普通 input 贵 25%，查询间隔 > TTL 时每次都多花 25%。只有短时间密集查询（间隔 < TTL）才划算
2. **Prompt Caching 不需要手动管理失效** — 前缀匹配机制，文档变了前缀自动不匹配，下次查询自动 cache_write
3. **RAG 的 embedding 成本可忽略（1.3%），真正成本是 LLM 调用 + 工程成本** — 切分策略、向量数据库维护、检索质量调优、文档更新后重新 embedding
4. **长上下文的隐藏优势是零运维** — 文档更新不需要任何额外操作，RAG 需要重新切分和 embedding，有"陈旧窗口"
5. **RAG 天然支持溯源**（答案来自哪一段），长上下文做不到
6. **混合方案路由**：文档 < 200K 用长上下文，> 200K 用 RAG；全局理解类问题走长上下文，定点查找走 RAG
7. **生产决策很朴素** — 流量大就 caching，不差钱也 caching，又穷又没流量才需要纠结

## 概念学习

- **Embedding**: 把文本变成向量（一组数字），语义相近的文本向量也相近
- **RAG 流程**: 文档切片 → embedding → 存向量数据库 → 查询时 embed 问题 → 相似度匹配 top-k → 只传相关片段给 LLM
- **与周4 ETF Agent 的类比**: ETF Agent 用代码模糊匹配找数据，RAG 用向量相似度找数据，本质都是"先找相关信息再喂给 LLM"

## 穿插：Redis 在 AI/LLM 应用中的用法

### 1. 语义缓存（Semantic Cache）
传统缓存是精确匹配 key，语义缓存是"意思差不多的问题，返回同一个答案"。
- 用 RediSearch 的 VECTOR 索引存 query embedding
- 新 query 先算 embedding → 在 Redis 里找相似向量 → 命中则跳过 LLM 调用
- 省钱原理：相似问题直接返回缓存答案

### 2. Embedding 缓存
- key: `embed:{doc_id}:{chunk_hash}`，value: 序列化的向量
- 文档更新时只重新计算变化的 chunk，未变的命中缓存
- 解决 RAG 文档更新要重新 embedding 的运维痛点

### 3. 对话历史存储
- key: `chat:{session_id}`，类型: List（RPUSH 追加每轮消息），TTL: 24h
- 比数据库轻量，比内存持久，适合中等生命周期的会话

### 4. 模型路由限流
- key: `quota:opus:2026-06-03`，类型: String + INCR
- Opus 日调用 > 阈值 → 降级到 Sonnet，成本兜底
