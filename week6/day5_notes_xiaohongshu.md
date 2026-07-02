# 让 AI 标注引用来源？Prompt 引导 55% 是幻觉

RAG 想让答案可追溯——"这句话从哪儿来的？" 试了两种方案，结果差很多。

## 方案 A：Prompt 引导

system prompt 里写："每个结论后面标 [Excerpt N] 和引用原文"。

跑 5 个问题：
- 总引用 12 条，准确率 45%（子串匹配验证）
- 55% 是幻觉——要么编号错，要么把原文"复述"了
- output token 涨了 81%，一半 output 都在写 Sources

关键问题：**引用文本算 output token，最贵的 token**。花钱买了一堆错的东西。

## 方案 B：Anthropic Citations API

document block + `citations: {enabled: true}`，API 层解析验证。

- **位置 100% 准确**（cited_text 是原文精确子串，硬保证）
- **cited_text 不算 output token**（白送引用）
- Thomson Reuters 实测：引用幻觉从 10% → 0%

但要注意：位置准确 ≠ 语义准确。可能引用了"话题相关但不支持论点"的段落——和 Embedding 的问题一样，找到 ≠ 能回答。

## 一个反复出现的教训

同一个 prompt 让模型输出 `Sources:`，它有时加 `**` 有时不加。我的正则只匹配无星号版本，第一次跑漏了一半引用。

**Prompt 是建议，API 是约束。** 依赖 prompt 控制输出格式，永远要写容错解析。要么用 Structured Outputs，要么解析逻辑写宽松点。

## 顺手试了 Prompt Caching

RAG 场景加 cache_control，理论算了下：1500 token 的 system prompt 跑 10 次，成本 $0.054 → $0.019，省 65%。

但真正的机会不在 system prompt——system prompt 通常太短（<1024 token），够不着 Sonnet 的缓存门槛。

**真正能省的场景是追问**：同一批文档连续多轮提问，前缀（system + 历史 + chunks）越攒越长，才是缓存的甜点区。

为了缓存去加长 prompt 是本末倒置。内容有用才加，能缓存是 bonus。
