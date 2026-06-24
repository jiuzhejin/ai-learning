# 周6 Day4: Reranker + RAG 评估

## 今日实验

### 实验1: Embedding 排序 vs Reranker 排序
- 用 Haiku 对 Embedding top_k=10 的结果打分（0-10），对比排序变化
- 10 个问题中 9 个的 top-3 chunks 被重排，仅 Q9（Borodino）不变
- Rerank 总成本 $0.014（Haiku 很便宜）

### 实验2: 端到端对比（Embedding-only vs Embedding+Rerank）
- 方案A：Embedding top_k=3 直接生成
- 方案B：Embedding top_k=10 → Haiku rerank → top 3 → Sonnet 生成
- 结果：可回答 6/10 → 7/10（Q8 被救回），无一变差
- 成本：$0.037 → $0.050（+35%）

### 穿插: RAG 评估指标
- Part 1：检索指标（Precision@3, Recall@3, MRR），人工标注 5 个问题的相关 chunks
  - Embedding: P=0.750 R=0.500 MRR=0.750
  - Reranker: P=0.833 R=0.562 MRR=1.000
- Part 2：LLM-as-Judge，用 Haiku 给两组答案打 1-5 分
  - Emb-only 平均 3.9 vs Reranker 平均 4.0，几乎无差异
  - Q8 "cannot answer" 和 "给出正确答案" 都得 4 分——暴露了 LLM-as-Judge 的缺陷

## 今日认知变化

### Reranker 的两种价值：纠正排序 + 识别无关
- 纠正排序（Q8）：Embedding 把 Berg/Boris 参军排前面（话题对但主语错），Reranker 把 Prince Andrei 参军从第 5 提到第 1（score=9 vs score=3）
- 识别无关（Q9）：10 个 chunk 全打 0 分，可以直接跳过 LLM 生成省钱
- 生产环境可加规则：reranker 最高分 < 3 直接返回"无相关信息"，省一次 Sonnet 调用

### LLM-as-Reranker 就是一次普通的 LLM 调用
- 没有特殊 API，就是用 prompt 让 LLM 打分，和问"今天天气"没有技术区别
- 专用 reranker（Cohere Rerank、BGE-reranker、cross-encoder）更快更便宜，但原理相同：同时看问题和文档做交叉比对
- 用 LLM 做 reranker 是大材小用——只需要一个分数，不需要生成能力

### 精确度分层：Embedding < Reranker < LLM 生成
- Embedding（独立编码）：话题级匹配，快但粗
- Reranker（交叉注意力）：相关性判断，能区分主语/实体
- LLM 生成（完整理解）：判断能不能回答，最准但最贵
- 层层过滤，逐步精确——每层比上层更准但更贵更慢

### Reranker 也会误判
- Q1：chunk 129 被打 9 分（满分级），但 LLM 仍然 "cannot answer"
- Reranker 判断的是"看起来相关"，不是"能回答"——比 Embedding 好但仍有局限
- top_k=3 给了容错空间，top_k=1 没有安全网

### LLM-as-Judge 的根本缺陷：裁判也没有标准答案
- Q8 "cannot answer" 和 "给出正确答案" 都得 4 分——裁判没读过原文，判不了对错
- 能判断的：连贯性、自洽性、诚实拒答 → 表面质量
- 判断不了的：内容是否正确 → 需要人工标注或用户反馈
- 10 个题 9 个都是 4 分，区分度极低

### RAG 评估三个指标各有侧重
- Precision@k：少给垃圾（噪音多了干扰 LLM 生成）
- Recall@k：别漏好的（综合性问题需要多角度信息）
- MRR：好的排前面（第一条就命中最好）
- 没有标注就没有指标——评估的成本在标注，不在计算

### 生产级 RAG 的评估是分层 + 闭环
- LLM-as-Judge：快速迭代，发现明显问题（便宜但判不了对错）
- 人工标注：关键验收，判断对错（贵但准）
- 用户反馈：持续监控（真实但滞后）
- 反馈闭环：收集反馈 → 分析失败原因（检索/生成/覆盖）→ 改进系统 → 部署 → 继续收集
- 用户点赞/点踩积累后就是标注数据，变成自动化回归测试集

## 产出文件
- day4_reranker.py — Reranker 实验（排序对比 + 端到端对比）
- day4_eval_metrics.py — 评估指标（检索指标 + LLM-as-Judge）
- day4_reranker_results.json — Reranker 实验结果
