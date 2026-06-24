# 周6 Day3: 端到端 RAG Pipeline

## 今日实验

### 实验1: 端到端 RAG Pipeline
- 串联所有组件: 文档加载 → Recursive 切分 → Embedding → Chroma 存储 → 检索 → Claude 生成
- War and Peace 50k 切片, 525 chunks, 10 个问题 (简单/中等/难/超出范围)
- 每阶段计时: 加载 1ms, 切分 1ms, 建索引 0.7s, 检索 ~1s/问, 生成 ~4s/问

### 实验2: top_k 对答案质量和成本的影响
- 同样 10 个问题, top_k = 1/3/5/10 四组对比
- input tokens: k=1 均 245 → k=10 均 1363 (5.6x)
- output tokens: 1326 → 1912 (仅 1.44x, 受 prompt 约束有天花板)
- 成本: $0.027 → $0.070 (2.6x)
- 答案可用性: Q7 在 k=3 时从 ✗→✓, Q8 在 k=10 时从 ✗→✓, Q1/Q4/Q9 始终 ✗

### 穿插: Embedding 批量调用优化
- 525 chunks, batch_size = 1/10/50/100/ALL, 每组 3 次取中位数
- batch=1: 738.5s (1 ch/s) → batch=ALL: 49.2s (11 ch/s), 15x 提升
- 甜点区 batch=50~100, 再大边际递减明显

## 今日认知变化

### RAG 的分工: 向量检索粗筛, LLM 精读生成
- 向量只在检索阶段用, 发给 LLM 的是原始文字不是向量
- RAG 本质是帮 LLM 缩小阅读范围——不读 19 万字全文, 只读最相关的 1500 字
- 检索和生成可以用不同供应商 (OpenAI embedding + Claude 生成), 各取所长

### Embedding 是主题探测器, 不是问答匹配器
- 相似度衡量的是 "问题和 chunk 在不在同一个话题圈里", 不是 "chunk 能不能回答问题"
- "Prince Andrei 参军动机" vs "Berg 参军动机" → 话题接近 → sim 高 → 但答不了 (主语不对)
- 低 sim 也能出好答案 (Q5, 0.446), 高 sim 也可能答不了 (Q8, 0.468)
- Embedding 独立编码问题和 chunk, 无法做交叉比对; Reranker 和 LLM 同时看两段文字才能判断

### top_k 的甜点区是 3, 边际收益递减严重
- k=1→3: 成本 +36%, 多救回 1 个问题 (Q7) — 值得
- k=3→10: 成本 +88%, 也只多救回 1 个问题 (Q8), 且靠的是排第 9 的 chunk 碰巧命中 — 不划算
- 始终 ✗ 的问题有三种不同原因: 数据缺失 (Q9 Borodino)、信息间接 (Q1)、信息不足 (Q4)
- top_k 再大也解决不了 "文档里根本没有" 的问题

### LLM 不瞎编是靠 prompt 约束, 不是天然行为
- System prompt 里 "based ONLY on the provided context" + "cannot answer" 规则是关键
- 没有这条约束, LLM 会从训练数据里编答案

### Batch 优化的是网络开销, 不优化计算开销
- batch=1 每请求 ~1400ms, 真正计算可能只有几十 ms, 剩下是网络往返
- batch=1→10 收益最大 (5.8x), 网络往返从 525 次降到 53 次
- batch=50 之后边际递减 — 网络开销已省完, 计算开销是地板
- 生产环境 batch=50~100 就够, 再大增加单次失败的爆炸半径
- batch 越大网络波动影响越大 (ALL 三次 run: 39s/49s/100s), batch=1 反而稳定 (平均化了波动)

## 产出文件
- day3_rag_pipeline.py — 端到端 RAG Pipeline
- day3_topk_compare.py — top_k 对比实验
- day3_batch_embedding.py — batch_size 对吞吐的影响
- day3_pipeline_results.json — 实验1 结果
- day3_topk_results.json — 实验2 结果
