# 周6 Weekend: 完整 RAG Pipeline — Streaming + 错误处理

## 产出

交互式 RAG 问答系统（weekend_rag.py），整合周6全部组件：
- Recursive chunking + Chroma 索引
- Embedding 检索 + 可选 Reranker（/rerank on|off）
- Streaming 生成 + 来源引用（[Excerpt N]）
- 各阶段错误处理与降级
- 交互命令：/rerank, /topk, /cost, /quit

## 错误处理策略

| 阶段 | 失败处理 |
|---|---|
| Embedding API | 重试 1 次，仍失败则退出当次查询 |
| Chroma 检索 | 报错退出当次查询 |
| Reranker | 降级为 Embedding 排序（最重要的降级） |
| LLM streaming | 降级为非 streaming 阻塞调用 |
| 低相似度（<0.35）| 警告但继续生成 |
| Reranker 全低分（≤2）| 警告可能无相关内容 |

## 实测观察

### Reranker on vs off 的 chunks 不同
- on: 先捞 top_k×3=9 个，rerank 后取 top 3（retrieve wide, rerank narrow）
- off: 直接取 embedding top 3
- 结果：reranker 会把 embedding 排不进 top 3 但真正相关的 chunk 提上来

### 简单问题 reranker 锦上添花，动机类问题 reranker 能救命
- Q2（Pierre 辩护 Napoleon）：on/off 答案几乎一样，核心信息都在 top 2 chunks
- Q5（Andrei 为什么想离开妻子）：off 回答不了，on 把 chunk 187（sim=0.436 最低，rerank=9 最高）救回来

### 动机类问题是 Reranker 的杀手场景
- "为什么某人做某事"→ 需要包含该人物直接表达的 chunk
- Embedding 按话题匹配，容易捞到"同话题不同人"的 chunk
- Reranker 能区分主语，判断哪个 chunk 真正回答了 "why"
- 和 Day4 Q8（Prince Andrei 参军动机）是同一个模式

### Reranker 就是一次普通的 LLM 调用
- 把问题 + 候选 chunks 拼成 prompt，让 Haiku 打分，返回 JSON 数组
- 比 Embedding 准的原因：Embedding 分别编码（双塔），Reranker 同时看问题和文档（交叉注意力）
- 代价：每次查询多一次 LLM 调用（慢+贵）
- 生产环境用专用 reranker（Cohere/BGE），更快更便宜，原理相同

## 产出文件
- weekend_rag.py — 交互式 RAG 问答系统
