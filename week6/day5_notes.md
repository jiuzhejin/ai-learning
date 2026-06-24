# 周6 Day5: 来源引用 + Prompt Caching

## 今日实验

### 实验1: 来源引用 — Prompt 引导 vs Anthropic Citations API

两种方案让 RAG 答案可追溯（"这个结论从哪来的"）：
- 方案A：Prompt 引导 — system prompt 要求标注 [Excerpt N] + 引用原文
- 方案B：Anthropic Citations API — document content block + citations: {enabled: true}

5 个问题 × 2 种方案对比，方案A 自动验证引用准确性（子串匹配）。

**方案A 结果：**
- 总引用 12 条，验证准确率 45%（5/11）
- 55% 的引用是"幻觉"——可能是引用编号标错（真实内容在其他 chunk）或引用原文被复述/微调
- 引用让 output 增加 81%（1049 vs 581 tokens），Sources 部分占近一半 output
- Q5（超出范围）正确拒绝，并引用 excerpt 证明不相关——合理的引用行为

**方案B 结果：**
- OFOX 代理不支持 Citations API（静默忽略 document block 和 citations 参数）
- 所有问题：响应 blocks=1, 结构化引用=0，和普通请求无区别
- OFOX 不支持的功能清单：Structured Outputs、server-side tools、Citations API

**解析 bug：**
- 首次运行：Q2/Q3 模型用了 `**Sources:**`（markdown 加粗），regex 只匹配 `Sources:`，导致 0/0 漏判
- 修复后准确检测到幻觉引用
- 认知：prompt 引导的输出格式不可靠——同一 prompt 模型有时加 `**` 有时不加

### Anthropic Citations API 真实表现（文档研究）

由于 OFOX 不支持，通过官方文档研究 API 真实行为：

**引用 100% 位置准确，不会幻觉：**
- API 层解析并验证引用位置，cited_text 是源文档的精确子串（硬保证）
- 机制：模型生成带引用标记 → API 解析验证 → 提取精确字符范围
- Thomson Reuters 实测：引用幻觉从 10% 降到 0%

**但语义准确不保证：**
- 位置准确 ≠ 语义相关——可能引用了"话题相关但不支持论点"的文本
- 和 Embedding 的问题类似：找到 ≠ 能回答

**响应结构：**
- 不是单个 text block，而是多个交替的 text block
- 无引用的文本 → 普通 text block
- 有引用的文本 → text block + citations 数组（含 document_index, start/end char_index, cited_text）

**成本优势：**
- cited_text 不算 output token（白送引用）
- Prompt 引导的引用文本全算 output（最贵的 token）

**限制：**
- 不能和 Structured Outputs 同时用（返回 400 错误）
- Sonnet/Haiku 支持，Haiku 3 不支持
- 同一请求中所有 document 必须统一启用或不启用

### 穿插: Prompt Caching 在 RAG 中的应用

三组实验：短 prompt + cache_control / 长 prompt + cache_control / 长 prompt 无缓存

**结果：**
- OFOX 不支持 Prompt Caching，所有 cache_creation 和 cache_read 都是 0
- 长 prompt（~1500 tokens）input 和耗时明显增加，但无法回答（FAKE_CONTEXT 无相关内容）

**理论成本分析（1500 token system prompt, 10 次查询）：**
- 无缓存：$0.054
- 有缓存：$0.019（节省 65%）
- 关键前提：system prompt 占 input 的 83%，占比越高节省越多

## 今日认知变化

### Prompt 引导引用不可靠——45% 准确率
- 模型会标错 Excerpt 编号（内容真实但归属错误）
- 模型会复述引用原文而非逐字复制（子串匹配失败）
- "Prompt 是建议，API 是约束"在引用场景再次验证

### Citations API 的保证是位置准确，不是语义准确
- 不可能指向不存在的文档位置 → 位置幻觉为零
- 但可能引用"话题相关却不支持论点"的文本 → 语义幻觉仍然存在
- 和 Embedding→Reranker→LLM 的精确度分层一致：每层解决不同维度的问题

### 引用的两种成本模式
- Prompt 引导：引用文本算 output token（最贵），output 膨胀 81%
- Citations API：cited_text 不算 output token，引用白送
- Prompt 引导是最差组合：不准确 + 还要额外付费

### 缓存命中减少延迟的原因是省了计算不是省了传输
- LLM 生成分 prefill（处理 input 构建 KV Cache）和 decode（逐 token 生成）
- Prompt Caching 缓存的是 prefill 阶段的 KV Cache 计算结果
- 缓存命中时 prefill 直接跳过，TTFT 减少

### RAG 场景 Prompt Caching 的真正机会不在 system prompt
- System prompt 通常太短（<1024 tokens），低于 Sonnet 缓存门槛
- 为了缓存而加长 prompt 是本末倒置——内容有用才加，能缓存是 bonus
- 真正的缓存机会在追问场景：同一批文档连续多轮提问，前缀（system + 历史 + chunks）不变且易超 1024

### Prompt 格式不可靠是持续的问题
- 同一 prompt 模型有时加 `**Sources:**` 有时不加——解析代码必须容错
- 这不只是引用的问题，任何依赖 prompt 控制输出格式的场景都有这个风险
- 生产环境要么用 Structured Outputs 约束格式，要么解析逻辑写得足够宽松

## 产出文件
- day5_citations.py — 来源引用对比实验（Prompt 引导 vs Citations API）
- day5_prompt_caching_rag.py — Prompt Caching 在 RAG 场景的应用
- day5_citation_results.json — 引用实验结果
- day5_caching_results.json — 缓存实验结果
