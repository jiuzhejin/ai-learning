# 周8 Day5：阶段二汇总报告 — 最佳配置、成本效益、决策框架终稿

**一句话：** 周8不再加新实验，开始收口。把周5-8所有主线结果压成一份能直接拿去用的结论：RAG 检索端默认配置定稿、长上下文 vs RAG 的边界条件定稿、DeepSeek 缓存与 server-side tools 的 provider 约束定稿。阶段二到这里算真正闭环。

---

# Part A — 阶段二最终结论（先背这几行）

## A1. RAG 检索端出厂配置

> **chunk=2000 + merge(min50) + top_k=2 + reranker(wide=10) + embedding=small-1536**

- 基线（周7 Day1）：`chunk=500 + top_k=3`，Completeness **0.433**
- 最终 RAG 出厂配置：Completeness **0.867**
- 结论：阶段二检索端的主要增益来自 **合适的 chunk + reranker**，不是换更大的 embedding，不是盲目加 top_k

## A2. 长上下文 vs RAG 总判决

在 Franklin 90k 语料、同一 judge、同一生成器（`deepseek-chat`）下：

- **质量：长上下文赢**
  - 整体 Completeness：`0.722 -> 0.822`（+0.100）
  - 最大增益在 `multi_hop`：`0.577 -> 0.769`（+0.192）
- **成本：RAG 赢**
  - 用 DeepSeek 真实价格回填后，LC 仍约为 RAG 的 **3.9x**
- **延迟：拆开看**
  - `TTFT`：RAG 更快
  - `端到端`：LC 更快（当前 RAG 因 reranker 多挂一次 LLM 调用）

## A3. DeepSeek provider 结论

- **缓存**：自动前缀缓存、无 TTL 旋钮、零写入溢价
- **server-side tools**：
  - `web_search`：可用
  - `code_execution`：不支持
  - `web_fetch`：不支持

**阶段三/四 provider 策略：**
- `DeepSeek` 主
- `OFOX` 辅
- 需要 server-side `web_search` 时走 DeepSeek
- 需要 `code_execution` / `web_fetch` 时，别指望 Anthropic 兼容链路，改走真 Claude 中转或 client-side 自实现

---

# Part B — RAG 检索端调优终稿

## B1. 五个旋钮的最终判定

| 层 | 旋钮 | 结论 | 最终值 | 为什么 |
|---|---|---|---|---|
| 切分 | `chunk_size` | 不是越小越细越好；之前主要是 under-chunking | **2000** | 2000 字符约等于 512 token，落在常见经验区；再上到 3000 时 aggregate 不涨反跌 |
| 切分 | `merge/min_size` | 是卫生措施，不是主收益来源 | **on, min50** | 碎片 36→0，但主指标基本不动；无坏处，保留 |
| 检索 | `top_k` | 通用场景保守取 2，multi-hop 可升 3 | **2** | `k=3` 的 aggregate 增益没过预注册行动阈值，但 multi_hop 有真收益 |
| 重排 | `reranker` | 明确值得上 | **on, wide=10** | Completeness 0.667→0.811，wide=10 是甜点；15 没带来可执行增益 |
| 向量化 | `embedding` | 带 reranker 时别为 large 花钱 | **small-1536** | reranker 把 embedding 差距基本抹平，small 性价比最高 |

## B2. 周8回头复检，为什么出厂配置没变

周7 的五个旋钮是分时坐标下降定的，周8专门补了“最终条件下复检”，重点看两个可疑点：

1. `top_k=2` 是否只是 pre-reranker 时代的旧结论
2. `chunk=2000` 是否在最终配置下还能站住

结果：

- `top_k=3` 对 `multi_hop` 有真实收益，但 aggregate 增益只有 `+0.022`，没过预注册阈值
- `chunk=3000` 虽然帮了 `multi_hop`，但伤了 factual 检索，aggregate 反而 `-0.011`

所以最终保留：

> **通用默认：`chunk=2000 + merge(min50) + top_k=2 + reranker(wide=10) + embedding=small-1536`**

如果系统已知查询以多跳综合为主，可以单独给这类 query 路由到：

> **`top_k=3` 的 multi-hop 特化路**

## B3. 成本效益怎么理解

### 1. 最大杠杆不是 embedding

带 reranker 时，`small / large / large-1024` 的终点差距都掉进噪音带。large 更贵，但没买到稳定下游收益。  
这类钱不该花。

### 2. 真正值钱的是 reranker

- 它直接把 Completeness 从 `0.667` 拉到 `0.811`
- 并把 `multi_hop` 的漏检问题明显修掉
- 它的代价不是“要不要上”，而是“上到哪一档 wide 值最值”

结论：  
**如果要省钱，先砍 large embedding，不是先砍 reranker。**

### 3. chunk 调大不是免费午餐

`2000 -> 3000` 证明了一件事：  
帮 multi-hop 的方式有两种，但不等价。

- 加 `top_k`：增加上下文，不伤检索精度
- 加 `chunk_size`：让块变粗，可能牺牲点查精度

结论：  
**想帮 multi-hop，优先加 `top_k`，不要先加 `chunk`。**

---

# Part C — 长上下文 vs RAG 决策框架终稿

## C1. 这不是 system 级二选一

周8最值钱的纠偏不是“LC 赢了”或“RAG 赢了”，而是：

> **真实系统里，问题不该表述成“RAG vs LC 二选一”，而该表述成“哪些 query / 哪些文档走哪条路”。**

原因很直接：

- RAG 在 **成本** 上长期占优
- LC 在 **多跳综合质量** 上明显占优
- 延迟还要分 `TTFT` 和 `端到端`

这三个维度不会自然收敛成一个绝对赢家。

## C2. 默认决策

### 默认走 RAG

下面三条任一成立，就该先把 RAG 当默认路：

1. **语料大**
2. **语料会变**
3. **查询量高**

理由：

- 成本随规模放大，LC 即使被缓存救下来，仍比 RAG 贵
- 超过可靠可用窗口后，LC 不再是可持续方案
- 更新频繁时，RAG 的增量处理比整段大前缀更自然

### 主动给 LC

下面四类情况，应该主动考虑 LC：

1. **语料小且舒适塞下**
2. **任务是通读全文、跨段综合、多跳推理**
3. **查询量低，或者文档是一次性材料**
4. **你更在意少工程，不想维护切分、索引、向量库、rerank 链路**

结论不是“LC 更高级”，而是：

> **LC 用更高 token 成本，买更少的工程复杂度和更好的全文综合能力。**

## C3. 周8新增的硬轴

周5 的决策树主要围绕数据量、变化频率、查询量、缓存来判断。  
周8补上了两个更硬的轴：

### 轴 1：查询类型

- **多跳 / 跨段综合 / 全文归纳** → 强烈偏 LC
- **定点事实 / 成本敏感 / 高流量问答** → 强烈偏 RAG

### 轴 2：生成器选型

周8实测里，`Sonnet -> deepseek-chat` 的生成器变化带来的质量波动，**比 LC vs RAG 的架构差异还大**。

所以决策顺序应该是：

1. 先选生成器
2. 再决定是 RAG、LC，还是两条路并存

不是反过来。

## C4. 一个更现实的系统设计

最实用的设计不是“全站 LC”或“全站 RAG”，而是：

> **RAG 作为默认便宜路，LC 作为升级兜底路。**

建议路由信号：

- RAG 检索后，若 **rerank 分数整体偏低**
- 或 top-k 结果明显不稳定
- 或 query 本身是明显的多跳综合问题

则直接升级到 LC。

这条设计的优点是：

- 平时按 RAG 控成本
- 没把握的题再花 LC 的钱兜底
- 不用一开始就把全部流量打到最贵路径

---

# Part D — Prompt Caching 与 provider 约束终稿

## D1. DeepSeek 缓存不是 Anthropic 缓存

原计划里很多关于缓存的心智模型，默认是 Anthropic：

- 显式 `cache_control`
- 5m / 1h TTL
- cache write 有 1.25x 溢价

周8 Day3 实测后，DeepSeek 的结论是另一套：

- **自动触发**
- **无 TTL 旋钮**
- **零写入溢价**
- **单元级从头取整命中**
- **miss 会自动写入缓存**

所以凡是涉及：

- TTL 选择
- 查询间隔是否够本
- cache write 是否值得

这些判断，都必须先问一句：

> **“你现在说的是哪家的缓存？”**

## D2. 为什么说“缓存救 LC，不救 RAG”

不是因为 LC 写得更好，也不是因为 DeepSeek 偏心。

而是因为两者被缓存命中的那一段，结构上就不一样：

- LC：成本大头是稳定的大前缀，天然可缓存
- RAG：价值来源是每题变化的检索块，天然难缓存

所以这不是调参问题，是架构结构决定。

## D3. 周8的成本结论该怎么用

回填 DeepSeek 真实价格后：

- LC 不再像占位测算那样贵 10.4x
- 真实是约 **3.9x**

这代表：

1. LC 被缓存拉回了可讨论区间
2. 但它仍然不是高流量系统的默认廉价方案

结论：

> **缓存能让 LC 上牌桌，不能让它天然替代 RAG。**

---

# Part E — server-side tools 结论终稿

## E1. 兼容 Anthropic 接口，不等于兼容 Anthropic 能力

周8补做的 server-side tools probe，把一个经常被偷换的概念钉死了：

> **接口长得像 Anthropic，不代表 `web_search / code_execution / web_fetch` 真能跑。**

实测结果：

| Provider | web_search | code_execution | web_fetch |
|---|---|---|---|
| DeepSeek `/anthropic` | **可用** | 不支持 | 不支持 |
| OFOX `/anthropic` | 静默忽略 | 静默忽略 | 500 / 异常 |

## E2. 对后面阶段的影响

阶段三、四如果要亲手验证：

- `web_search`：可以走 DeepSeek
- `code_execution` / `web_fetch`：别继续在 OFOX / DeepSeek Anthropic 兼容端点上耗时间

可行路线只剩两条：

1. 找真 Claude 兼容源
2. 按周3那条思路，自己做 client-side 工具链

---

# Part F — 阶段二真正学到的东西

## F1. 比具体数值更值钱的是方法论

阶段二反复重复、而且每次都被数据证明的几条原则：

1. **eval-first**
2. **检索代理 ≠ 答案终点**
3. **越大越好要自己验**
4. **自动 verdict 不可信**
5. **控制变量法有交互时别外推**
6. **“低于行动阈值” ≠ “在噪音里”**
7. **provider 差异是真架构变量，不是接线细节**

## F2. 阶段二的最终产出，不只是一个 RAG demo

真正产出有三层：

### 1. 一套默认配置

> `chunk=2000 + merge(min50) + top_k=2 + reranker(wide=10) + embedding=small-1536`

### 2. 一套决策框架

- 什么场景偏 RAG
- 什么场景偏 LC
- 什么场景两条路并存

### 3. 一套工程判断习惯

- 不拿单指标替代终点指标
- 不把 provider 特性当通用规律
- 不把兼容接口错当能力等价

这三层比任何一个单日实验都更能迁移到后面阶段。

---

# Part G — 阶段二收口后的下一步

阶段二到这里，主线已经收干净。  
接下来不该继续在同一语料上横向扩实验，而该切到阶段三。

建议接法：

1. **先补周8 Weekend**
   - 画 2-3 张图
   - 把周8结论压成博客可复述版本
2. **然后正式进阶段三**
   - 从 Cursor / Claude Code / Copilot 的使用与观察开始
   - 带着周8形成的 provider / tool / caching 心智去看产品架构

一句话：

> 阶段二已经从“我知道 RAG 是什么”走到了“我知道该在什么条件下选它、调它、怀疑它、替换它”。这才是收口点。
