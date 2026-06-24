# 周5 Day1: 1M Context 能力测试

## 实测数据

### Needle in a Haystack (10k, 3 needles × 5 positions)
- 准确率: 15/15 (100%)
- 平均 TTFT: 3.86s
- 平均总耗时: 5.62s
- 总成本: $0.514
- 结论: 10k 对 1M 窗口毫无压力

### Long Context QA (10k, 5 个问题)
- 前两题（内容在前几章）: 正确回答，细节丰富
- 后三题（内容不在 10k 切片内）: **正确拒答**，明确说"提供的文本不包含这些内容"
- 平均 TTFT: 3.02s
- 单次成本: ~$0.035
- 关键发现: 模型没有胡编，prompt 指令 "If the content doesn't cover this, say so" 生效

## 公开基准数据

### 单 needle 检索 (NIAH)
| Context | Claude Opus 4.7 | GPT-5.5 | Gemini 3 |
|---------|----------------|---------|----------|
| 200K    | 99%            | -       | -        |
| 1M      | 89%            | 96%     | 99%      |

### 多 needle 检索 (MRCR, 8-needle)
| Context | Claude Opus 4.6 | Gemini 3 Pro |
|---------|----------------|--------------|
| 128K    | 93%            | 77%          |
| 1M      | 76%            | 26%          |

### 多跳推理 (RULER)
- 32K: ~95% (基线)
- 128K: -15~30%
- 256K: -25~40%
- NIAH 99% 的模型，RULER 同长度可能只有 60%

### 真实代码理解 (LongSWE-Bench)
- 32K: 29% → 256K: 3% (几乎不可用)

### 延迟与成本
| 指标 | 长上下文 (1M) | RAG |
|------|-------------|-----|
| 延迟 | 20-30s | <1s |
| 单次 input 成本 | ~$15 | 50-200x 更便宜 |

## 今日认知变化

1. **Needle in a haystack = 大海捞针**——在干扰文本中找一个已知信息点，业界标准测试
2. **Lost in the Middle 是 U 形曲线**——开头和结尾准确率高，中间最差。原因是 attention 机制对首尾 token 的权重更强
3. **找到 ≠ 理解**——单点检索 89%，多跳推理 ~60%，真实代码理解 3%。任务越复杂，长上下文衰减越快
4. **"有效上下文"只有宣称窗口的 50-65%**——1M 窗口，生产级可靠区间在 200-400K
5. **长上下文最直接的代价是贵**——1M tokens 单次 input ~$15，RAG 便宜 50-200 倍
6. **multi-needle 才是照妖镜**——单 needle 看着还行，8 needles 从 93% 掉到 76% (128K→1M)
7. **长上下文没有消灭 RAG**——不是窗口不够大，而是窗口大了模型用不好

## 穿插：Redis 数据结构复习

### 原生数据类型
| 类型 | 核心场景 |
|------|---------|
| String | 缓存、计数器（INCR） |
| Hash | 对象存储，字段级操作 |
| List | 消息队列（LPUSH/RPOP） |
| Set | 去重，集合运算（交并差） |
| Sorted Set | 排行榜、时间线（按 score 排序） |
| Stream | 消息队列（消费组，比 List 更完善） |
| Bitmap | 签到、布隆过滤器（位操作） |
| HyperLogLog | UV 基数估算（有误差） |

### Redis Stack 模块扩展
原生 Redis 只能按 key 精确查找，不支持按 value 搜索。模块补齐了这个能力：

| 模块 | 功能 | 对标 |
|------|------|------|
| RediSearch | 全文搜索 + 向量搜索，建在 Hash/JSON 上 | 轻量版 ES + 向量数据库 |
| RedisJSON | 原生 JSON 类型，支持 JSONPath 路径操作 | MongoDB 文档操作 |
| RedisTimeSeries | 时序数据 | InfluxDB |
| RedisBloom | 布隆过滤器 | 概率数据结构 |

### RediSearch 关键点
- 本质是给 Hash/JSON 字段建倒排索引，实现按 value 反查 key
- 只支持 Hash 和 JSON 两种类型（有字段结构才能建索引）
- 索引类型：TEXT(全文)、TAG(标签)、NUMERIC(范围)、GEO(地理)、VECTOR(向量)
- VECTOR 不是 Redis 原生类型，是 RediSearch 的索引类型
- 需要额外安装（Redis Stack 或单独加载模块）

### RedisJSON 关键点
- 原生 Redis 存 JSON 只能当字符串，改一个字段要全量读写
- RedisJSON 支持 JSONPath 路径读写（`JSON.GET key $.addr.city`），原地修改
- 减少网络开销（只传需要的字段，不用整个 JSON 来回传）
