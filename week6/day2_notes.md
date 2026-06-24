# 周6 Day2: 文档分块策略 + Chroma 向量数据库 + Embedding 缓存

## 实验1: 三种分块策略对比

### 测试配置

文本: War and Peace 50k 切片 (190K 字符)
三种策略 × 同 10 个问题 × top-3 检索

### 分块结果

| 策略 | chunk 数 | 大小范围 | avg | std | 特点 |
|------|---------|---------|-----|-----|------|
| Fixed (500字符, 100 overlap) | 475 | 400-500 | 500 | 5 | 极度均匀 |
| Paragraph (max=1000, min=100) | 227 | 4-1493 | 827 | 202 | 大小不一 |
| Recursive (max=500) | 525 | 1-500 | 360 | 142 | 大部分 200-500 |

### 边界质量

- **Fixed**: 5 个抽样中 4 个开头或结尾断句，从句子/段落中间硬切
- **Paragraph**: 标记为"断句"的实际是检测逻辑的误报（引号结尾、目录标题、源文件截断），设计上不会从句子中间切断
- **Recursive**: 类似 Paragraph，按语义边界切分，极少真断句。但有极小 chunk（"XI" 2字符）

### 检索对比 (top-1 相似度)

| 问题 | Fixed | Paragraph | Recursive | 最佳 |
|------|-------|-----------|-----------|------|
| Q1 Anna Pavlovna on Napoleon | 0.5954 | 0.5583 | 0.5687 | Fixed |
| Q2 Prince Vasili | 0.5702 | 0.5460 | 0.5827 | Recursive |
| Q3 Pierre at soirée | 0.6171 | 0.6186 | 0.6289 | Recursive |
| Q4 Princess Marya & father | 0.4878 | 0.5326 | 0.5205 | Paragraph |
| Q5 Count Bezukhov dying | 0.6088 | **0.6812** | 0.6301 | Paragraph |
| Q6 High society hypocrisy | 0.4517 | 0.4906 | 0.4481 | Paragraph |
| Q7 Finding meaning in life | 0.3207 | 0.3409 | 0.3898 | Recursive |
| Q8 Prince Andrei motivation | 0.4736 | 0.5084 | 0.4676 | Paragraph |
| Q9 Battle of Borodino | 0.4340 | 0.4025 | 0.4086 | Fixed |
| Q10 Napoleon (单词) | 0.4874 | 0.4679 | 0.5112 | Recursive |

最佳次数: Fixed 2, Paragraph 4, Recursive 4

### 关键认知

1. **Fixed 的问题不是"一定差"，而是不可控** — 切割位置和内容偶然对齐时效果好（Q1），切断关键段落时效果差（Q5）。好坏靠运气。

2. **Paragraph 对"答案集中在一段"的问题优势最大** — Q5 (0.68 vs 0.61) 完整保留了临终场景的段落，拉开 0.07 的差距。

3. **Recursive 对"答案分散"的问题表现稳定** — Q7/Q10 最佳，因为 chunk 较小信号密度高，短 query 命中率更好。

4. **"答案分散在多处"的问题三种策略都不行** — Q6（社会虚伪）三种都低于 0.50，不管怎么切都只能捞到一部分。这类问题需要多 chunk 聚合或长上下文。

5. **分块策略是 RAG 的第一个环节，影响一路传导** — 不同的切法 → 不同的 chunk 内容 → 不同的 embedding → 不同的检索结果 → 不同的 LLM 输入 → 不同的最终答案。

6. **代码的分块策略需要不同的分隔符** — 小说用 CHAPTER/\n\n/句号，代码用 class/def/\n\n/\n。Recursive 的算法不变，换分隔符就能适配不同文档类型。

---

## 实验2: Chroma 向量数据库

### 实验 A: 基础用法

- 写入 475 chunks: 0.281s
- 单次查询: 5.2ms
- 持久化验证: 关闭重开后数据完整，查询结果一致
- Chroma 返回 distance（越小越近），需 `1 - dist` 转 similarity

### 实验 B: 元数据过滤

Query: "Describe the scene where the old Count Bezukhov is dying"

| 过滤条件 | top-1 sim | 说明 |
|----------|-----------|------|
| 无过滤 | 0.6088 (middle) | 全局最佳 |
| position='end' | 0.6030 | 漏掉了全局最佳（在 middle），但 top-3 更聚焦 |
| length >= 400 | 0.6088 | 没影响（Fixed 切分几乎全是 500） |
| end + length>=400 | 0.6030 | 组合过滤 |

**过滤是双刃剑**: 判断对了缩小范围提高精度，判断错了漏掉最佳结果。元数据过滤的真正价值不是提高 top-1 相似度，而是业务逻辑（按时间/来源/权限过滤）。

### 实验 C: 性能对比

| 数据量 | numpy | Chroma | 差距 |
|--------|-------|--------|------|
| 50 | 0.06ms | 1.67ms | 28.2x |
| 100 | 0.08ms | 1.52ms | 19.7x |
| 200 | 0.21ms | 1.49ms | 7.2x |
| 475 | 0.55ms | 1.68ms | 3.1x |

- numpy O(n) 线性增长，Chroma 固定开销 ~1.5ms
- Chroma 的 1.5ms 不是搜索开销，是 Python 封装/SQLite 读取/结果序列化的固定成本
- 外推交叉点在几千个向量左右

### Chroma 为什么返回 distance 不是 similarity

Chroma 支持三种度量（cosine/L2/IP），L2 的范围是 0 到正无穷，没有自然的 similarity 表达。统一返回 distance（越小越近）保证 API 行为一致，接口一致性优先于语义直觉。

### 元数据过滤: pre-filtering vs post-filtering

- **Pre-filtering（先过滤再搜）**: 计算量小，但过滤太狠可能凑不够 top-k
- **Post-filtering（先搜再过滤）**: 全算，慢，同样可能返回不够 k 个
- 结果相同，区别只是性能。Chroma 用 pre-filtering

### numpy vs Chroma 选型

| | numpy | Chroma |
|---|---|---|
| 数据量 | 几千以内 | 万级以上 |
| 持久化 | 自己存文件 | 内置 |
| 元数据过滤 | 自己写 | 内置 |
| 增量更新 | 全量重算 | 单条增删 |
| 典型场景 | 实验/脚本/个人工具 | 多数据源/多用户/长期维护 |

---

## 穿插: Embedding 缓存设计

### 为什么 Embedding 天然适合缓存

Embedding 是确定性函数 — 同一段文本 + 同一个模型 = 同一个向量，没有随机性。不像 LLM 生成每次不同。

### 缓存 Key 设计

```
key = model + content_hash + chunk_count
```

三部分: 模型（换模型结果不同）+ 内容哈希（内容变了自动失效）+ 数量（防碰撞）

对应周5 穿插学的**主动失效策略**: 不设 TTL，内容变了哈希就变，自动 miss。内容没变，向量永远有效。

### 缓存粒度演进

| 阶段 | 粒度 | 优缺点 |
|------|------|--------|
| 实验阶段 | 整批缓存（一个文件存所有向量） | 简单，但改一个 chunk 全部重算 |
| 生产阶段 | 逐条缓存（每个 chunk 单独 key） | 新增文档只算新 chunk |
| 更大规模 | 向量数据库（Chroma 等） | 内置持久化，不用自己管 |

### 和其他缓存对比

| | ETF Agent 行情缓存 | Embedding 缓存 | Chroma 持久化 |
|---|---|---|---|
| 失效策略 | TTL（按日期） | 内容哈希（主动失效） | 不失效（手动删） |
| 存储格式 | JSON | .npy（numpy 二进制） | SQLite + 内部格式 |
| 粒度 | 按 ETF 单文件 | 按整批一个文件 | 按条操作 |

---

## 今日认知总结

1. **分块策略影响整个 RAG pipeline** — 第一个环节的选择一路传导到最终答案，没有端到端 eval 就不能选型
2. **Fixed 不可控，Paragraph/Recursive 更可预测** — Fixed 好坏靠运气，后两者在语义边界切分，结果更稳定
3. **Recursive 的核心是"优先保完整，实在太大才细切"** — 换分隔符就能适配不同文档类型（小说/代码/Markdown）
4. **小数据量 numpy 碾压 Chroma** — 475 个向量 numpy 0.55ms vs Chroma 1.68ms，Chroma 优势在万级以上
5. **向量数据库的价值不是"搜得快"而是"管得住"** — 持久化、元数据过滤、增量更新，numpy 都要自己写
6. **Embedding 天然适合缓存** — 确定性函数 + 内容哈希 = 主动失效，不需要 TTL
7. **评估指标设计不准会误导结论** — 断句检测逻辑太简单，把正常结尾误判为断句，差点得出"Paragraph 也有 30% 断句"的错误结论
