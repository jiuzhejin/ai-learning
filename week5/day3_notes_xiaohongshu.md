# 长上下文 vs RAG，到底谁更快？实测告诉你答案

## 背景
都说 RAG 省钱，但速度呢？用同一个 100k tokens 的文档、同一个问题，实测长上下文和 RAG 的延迟差异。

## 实验设计
- 文档：《战争与和平》100k tokens 切片
- 长上下文：整个文档塞进 context，直接问
- RAG：文档切 212 块 → embedding → 余弦相似度检索 top-5 → 只传 2700 tokens 给 LLM
- 模型：Claude Sonnet 4.6

## 结果

### TTFT 随文档大小怎么变？
```
10k tokens  → TTFT 4.4s
50k tokens  → TTFT 5.8s  (tokens 5x，TTFT 才 1.3x)
100k tokens → TTFT 6.3s  (tokens 10x，TTFT 才 1.4x)
```
亚线性！因为 TTFT = 固定开销 + prefill，固定开销占大头。

### 100k 文档端到端对比
```
           长上下文    RAG
TTFT:      6.3s      2.9s   ← RAG 快 2.1 倍
总耗时:    9.8s      6.7s   ← RAG 快 1.5 倍
成本:      $0.30     $0.01  ← RAG 省 30 倍
```

### RAG 时间花在哪？
```
Query embedding:  1.15s  (17%)  ← 多出来的网络开销
向量检索:         0.003s (≈0%)  ← numpy 暴力搜，可忽略
LLM 生成:         5.58s  (83%) ← 主要时间
```

## 踩坑
网络差的时候 RAG 反而更慢！因为 RAG 多一次 embedding API 调用，网络抖动时这一步会拖后腿。做延迟实验一定要控制网络条件。

## 核心认知

1️⃣ RAG 延迟和成本都赢了，但成本差距(30x)远大于延迟差距(2.1x) — 成本才是 RAG 的核心价值

2️⃣ TTFT 是亚线性的 — tokens 涨 10 倍 TTFT 才涨 1.4 倍，固定开销占大头

3️⃣ 向量检索不是瓶颈 — 3ms，5 行 numpy 代码。瓶颈是 API 网络调用

4️⃣ 文档越大 RAG 优势越大 — 长上下文 prefill 线性增长，RAG input 始终是 top-k chunk

## 缓存失效三件套（穿插）

| 策略 | 一句话 | LLM 场景 |
|------|-------|---------|
| TTL | 到时间就扔 | Prompt Caching 5min/1h |
| LRU | 空间满了扔最旧 | 对话历史截断 |
| 主动失效 | 源头变了就更新 | RAG 文档更新重新 embedding |

生产环境不是选一个，是组合着用。

#AI开发 #RAG #长上下文 #LLM延迟 #向量检索 #缓存策略
