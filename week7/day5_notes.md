# 周7 Day5: 收尾周7 — 缓存可观测性穿插 + 阶段二检索端调优汇总

**一句话:** 收尾日。补完欠的工程穿插（缓存可观测性 → LLM 三层缓存），并把阶段二（周5-7）的检索端调优串成一页总结。最大的收获不在新实验，而在一次"凭脑子复述出厂配置"——四个数值错了三个，暴露了**方法论记得牢、具体数值记不牢**的真实状态，正好定位该巩固的点。

---

# Part A — 穿插：缓存可观测性 + 三层缓存设计

> 补原计划 Day1「缓存监控指标」+ Day2「命中率统计」两条欠账。给阶段四周15「可观测性 trace」提前打底。

## A1. 后端缓存的四个监控指标（老本行，快进）

| 指标 | 含义 | 异常信号 |
|------|------|---------|
| 命中率 hit rate | hits / (hits+misses) | 突跌 = key 设计变了 / TTL 太短 / 容量不够 |
| miss 类型 | 冷 miss / 容量 miss / 失效 miss | 容量 miss 高→扩容；失效 miss 高→TTL 太短 |
| 淘汰率 eviction | 单位时间被踢的 key 数 | 高 = 内存不够，热数据被挤走 |
| 延迟 | 命中延迟 vs 回源延迟 | 回源延迟决定 miss 的代价 |

后端这套目的：判断缓存**值不值** = 命中率 × 回源代价。

## A2. 核心映射：LLM 的缓存栈分三层，监控维度各不同

| 层 | key 性质 | 命中率怎么读 | 特殊指标 | 省什么 |
|----|---------|------------|---------|--------|
| ① 语义缓存 | 模糊（向量近邻） | 相似 query 命中率 | **误命中率 false-hit**（后端没有） | **output token（最猛）** |
| ② Prompt Caching | 前缀精确 | usage 里 `cache_read_input_tokens / 总 input` | 前缀稳定性 | input 价格 + TTFT（prefill 计算） |
| ③ 结果缓存 | 精确 hash | 标准命中率 | 无（命中一定对） | 整次重复计算 |

**一句话串起来（接 Day4 多级缓存）:**
> 多级缓存「最便宜层吃最多流量，贵层只处理漏下来的」——可观测性就是看每一层"漏下来比例 = 1 − 命中率"，以及漏下去那一层的代价。后端代价是回源 DB；LLM 代价是 output token（语义缓存）/ prefill（Prompt Caching）。**代价越贵的层，越要盯命中率。**

## A3. 三层缓存怎么设计 + 怎么拼

### ① 语义缓存（自建的模糊缓存）
- 存哪：向量库（小规模 `dict+numpy`，上规模 Redis-Stack / Chroma / Milvus / Qdrant）
- key = query 的 embedding；value = **最终 answer**（命中直接返回）
- 命中逻辑：新 query embed → 查最近邻 → `sim ≥ 阈值` 才命中
- 阈值：靠 eval 压到 ε 约束，不拍通用数
- 位置：**整条 RAG pipeline 最前**，命中跳过 embedding+检索+rerank+生成全部
- 坑：短 query embedding 偏移大（周6D1）；FAQ 预热阈值反而可更松（Day3）

### ② Prompt Caching（provider 替你存 KV Cache）
- 你没存储要管，设计 = **让前缀稳定**：不变的放前面，变的放后面，cache_control 标在不变段末尾
  ```
  [system 角色/指令] [固定知识/长文档] [cache_control] —— [动态 query]
  ```
- TTL：5m（默认便宜）vs 1h（贵，适合稀疏查询）——看查询间隔 vs TTL（周5D2：间隔>TTL 每次倒贴 25%）
- 门槛：Sonnet/Haiku 1024 tok、Opus 2048（周4D5）。短 prompt 别硬凑（周6D5：为缓存加长 prompt 是本末倒置）
- 坑：前缀一个字符变就全 miss；OFOX 不支持（待换 provider）

### ③ 结果缓存（最像后端的精确缓存）
- key = 归一化 query 的 hash，或 `(query, doc_version)` 组合（文档版本变→自动 miss，同周6D2 内容哈希思路）
- value = 精排后 top-k 或完整 answer
- 精确命中 → **命中一定对，但命中率低**

### 拼装顺序（又快又准先拦，模糊省钱后拦，都漏才真算）
```
query
 ├─① 结果缓存（精确 hash）── 命中→返回【最快+一定对，命中率低】
 │        │ miss
 ├─② 语义缓存（相似命中）── 命中→返回【省 output 最猛，但有误命中风险，受 ε 约束】
 │        │ miss
 └─③ 完整 RAG：embedding→检索→rerank→生成
          └ system+长文档前缀挂 Prompt Caching 省 prefill
```
**反直觉收尾：三层不是都要上。** 层数也是成本（Day3/D4）。常见是只上其一：FAQ 类只上语义缓存；长文档 RAG 追问类只上 Prompt Caching；三层全上只有超高 QPS+成本敏感的系统才值。

## A4. 语义缓存的工程现实（本日深挖，超原计划深度）

> 一连串追问把语义缓存从里到外扒透：怎么比 → 存哪 → 怎么过期 → 怎么删 → LRU。结论：**它比普通缓存麻烦得多，麻烦本身是成本。**

### 比较机制：不能用 Redis GET 那套
- 普通缓存 `GET key` = 精确哈希查找 O(1)，差一字符就 miss。
- 语义缓存 key 是向量，两个语义相同的 query embedding **很接近但绝不相等** → 哈希永远 miss。
- 只能做**最近邻搜索**：新向量和所有存过的向量比相似度。

```python
q = embed(new_query)        # 1. 新 query 也要 embed（花一次 embedding，不调 LLM）
sims = M @ q                # 2. 和所有向量算 cosine（一次矩阵乘 = 省 for 循环，数学一样）
i = argmax(sims)            # 3. 挑最像的
if sims[i] >= threshold: return answers[i]   # 够像才命中
```
- 矩阵 M = N 条向量摞成的二维表（N 行 × 1536 列）；答案是另一个一维数组，靠**下标对齐**。
- 代价差异：普通缓存命中 O(1) 哈希；语义缓存 O(N) 全量比较（上规模靠 ANN 索引 HNSW/IVF 降下来）。
- 额外的"税"：每次查询（哪怕 miss）都要先 embed 一次新 query；好在 embedding 相对 LLM 几乎免费。

### 怎么过期 / 删除 / LRU —— 集齐缓存淘汰三个正交维度
纯矩阵删不了也过期不了，因为缺元数据。每条要存三样：`(向量, 答案, 元数据{created_at, last_accessed, hit_count, doc_version})`。

| 淘汰维度 | 解决什么 | 钥匙 |
|---------|---------|------|
| TTL | 数据**陈旧** | created_at（惰性：命中时查；主动：定时 sweep） |
| 版本失效 | 数据**作废**（源变了） | doc_version 对不上就删 |
| 容量淘汰 LRU/LFU | **写不下了** | last_accessed（LRU）/ hit_count（LFU，FAQ 更合适） |

- 删矩阵一行的难点：numpy 是连续内存。两解法——**重建**（`np.delete`，O(N)，适合批量定时）/ **墓碑标记**（布尔 mask，删=O(1) 翻 bit，搜索时把已删行 sim 压 -∞，墓碑攒多了再压缩重建）。墓碑就是数据库 DELETE + vacuum 的玩法。
- 语义缓存特有坑：命中是模糊的，多个相似问法共享一条缓存，LRU"使用"信号聚到代表向量上；淘汰可能淘掉某语义簇唯一代表 → 整类问法集体回退 miss。

### 结论：别手搓
> 语义缓存要 TTL + 版本失效 + LRU/LFU 三轴齐全才完整。它确实麻烦，麻烦本身是成本。真要上：用**向量库**（delete-by-id，墓碑重建藏引擎里）或**专门库（GPTCache，封装好相似匹配+淘汰+TTL）**。手搓 numpy 只适合学习/玩具。这正坐实了 Day4「向量库的价值不是搜得快而是管得住」。

### 顺带打通：语义缓存"值不值"怎么判
- 多了误命中维度后，**命中率不再是判据**（低命中率可能只是相似度阈值设保守的副产品）。
- 真正看**带不对称成本的净收益**：`命中×省的token − 误命中×答错代价`（false-hit≫miss，Day3）。
- "答错代价"没法折成同单位数字 → **把它从成本项挪进约束项**：定一个误命中率预算 ε（同 SLO/error budget 思路，按场景拍、按域不同：FAQ 松、医疗法律金融严），在 `误命中率 ≤ ε` 约束下最大化命中率。量化不了的代价，用可容忍错误率兜。

---

# Part B — 阶段二检索端调优汇总（周5-7 一页总结）

## B1. 出厂配置（背下来这一行）
> **chunk=2000 + merge(min50) + top_k=2 + reranker(wide=10) + embedding=small-1536**
> 成绩：Completeness **0.433 → 0.867**；input 成本约 2×（每题 ~0.4 分钱）

## B2. 五个旋钮逐个结论

| 层 | 旋钮 | 扫了哪些 | 结论 | 出厂值 |
|----|------|---------|------|--------|
| 切分 | chunk_size | 300/500/1000/1500/2000 | 一定范围内越大越好；"越大越好"真相是之前在 **under-chunking**，2000 字符≈512 token=业界标准；真正约束是成本 | **2000** |
| 切分 | merge/min_size | on/off | 机械生效（碎片 36→0）但**没动主指标 Hit**，Day1 假设被证伪；无坏处当卫生措施留着 | **on, min50** |
| Embedding | 模型/维度 | small-1536 / large-3072 / large-1024 | 裸检索时 large-1024 反而最好（小语料 3072 过剩，MRL 降维去噪）；但**reranker 把差距全抹平** → 选最便宜的 small | **small-1536** |
| 检索 | top_k | 1/2/3 | k=2 甜点；multi_hop 是 top_k 金丝雀（k=1 崩，需多块拼接） | **2** |
| Reranker | on/off + wide | off / wide 4/6/10/15 | on 明确值得（Compl 0.667→0.811）；甜点 wide=10（不是脚本判的 15，也不是 4） | **on, wide=10** |

## B3. eval 体系（周7 Day1 建）
- 测试集：**55 题 = 22 factual + 13 multi_hop + 10 reasoning + 10 unanswerable**，每题标准答案 + source_lines
- **三层指标**（别搅在一起）：
  1. **检索层**：P@k、R@k、MRR、Hit Rate（有 source_lines GT，最可信）
  2. **生成层**：Faithfulness 忠实、Relevance 相关、Completeness 完整（judge+答案，次可信）
  3. **端到端**：拒答率、幻觉率（judge 裸判，最不可信——U07 真引文被误判捏造）

## B4. 七条方法论金句（比数值更该记牢）
1. **eval-first**：任何对比实验开跑前先定"用什么指标判好坏"。
2. **"越大越好"要 eval 验**：chunk（under-chunking 假象）和 embedding（large 没赢 small）双双被自己数据打脸。
3. **检索代理（Hit）≠ 答案终点（Completeness），决策看终点**：reranker wide 翻车的根因——Hit 在 wide=8 封顶，Compl 涨到 wide=10。
4. **任何单指标都能被旋钮刷高 → 配反向指标**。
5. **自动 verdict 不可信**：脚本判甜点=15、把涨标成跌，只贴模板不看方向。结论永远人来判。
6. **别信 1 个 flip**：n 小翻 1 题要逐题去看（U07 假阳性挡住了错结论入笔记）。
7. **控制变量有交互别外推**：reranker 是"大平衡器"抹平 embedding 差距——局部效应≠全局，结论后跟"(在 XX 固定前提下)"。
8. （附）**噪音 floor**：生成指标有 judge 噪音，小于噪音的"效应"不可信。

## B5. 阶段二最大瓶颈 & 下一步
- **检索是 RAG 的瓶颈，不是生成**：基线 Hit<50% 但 Faithfulness 96%——生成被检索拖累。出厂配置把 Completeness 从 0.43 拉到 0.87，主要靠 reranker + 合适的 chunk。
- 检索端已闭环。进周8 剩：①组合优化（坐标下降回头复检：单变量最优拼起来是否成立）②**长上下文 vs RAG 正式对决**（阶段二压轴）③Prompt Caching 实测（OFOX 不支持 → 张罗国产兼容 provider Qwen/DeepSeek/Kimi）④汇总报告。

---

## 今日认知变化（元层面）
- **方法论记得牢、具体数值记不牢**是工作之余学习的真实状态——凭脑子复述出厂配置，4 个数值错了 3 个（embedding 理由、top_k=2、wide=10），但 eval-first / 代理≠终点 / 越大越好要验 这些方法论都答对了。说明**理解扎根了，记忆需要笔记兜底**，这正是复盘的价值。
- 语义缓存深挖让"穿插"反客为主：从"监控指标"一路追到"怎么删 numpy 一行"，把向量库存在的理由（管得住）从第一性原理推了出来。
- 缓存的三个淘汰维度（时间 TTL / 正确性版本失效 / 容量 LRU）是正交的，生产缓存三者都要——这个框架可直接迁移到阶段四的可观测性。

## 产出文件
- ~/ai-learning/week7/day5_notes.md（本文）
- ~/ai-learning/week7/day5_notes_xiaohongshu.md
