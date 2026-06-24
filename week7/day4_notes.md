# 周7 Day4: embedding 模型对比 — 检索端最后一块空白

**一句话:** 把检索端最后没动过的旋钮（embedding 模型）过正式 eval——结论是 small 被坐实为性价比最优。但真正的收获是两个反直觉：**"模型越大/维度越多越好"在自己的数据上双双被打脸**，以及 **reranker 是抹平 embedding 差距的"大平衡器"**。

---

## 背景
检索端四大旋钮 chunk/top_k/reranker/wide 已在 55 题体系打穿，只剩 embedding 模型没过正式 eval（周6 Day1 只用 10 题看了检索一致性，无端到端）。今天补上，闭环阶段二 RAG 调优。

**设计：模型 × 两 regime**
- 模型：small-1536 / large-3072 / large 降维到 1024（MRL）
- Regime A：无 reranker，裸 top_k=2（隔离 embedding 原始质量）
- Regime B：reranker wide=10（最终配置，看 embedding 还有没有用）
- 固定：chunk=2000 + merge(min_size=50) + top_k=2

**复用省钱：** small 两格复用 Day2/Day3；large-3072 跑完后因 OFOX 余额耗尽崩在 large-1024，手动存盘 `day4_large3072_cells.json`，充值后重跑只补 large-1024 两格。

---

## 全矩阵结果

**Regime A：无 reranker（裸检索，确定性指标）**
| model | Hit | MRR | R@2 | Compl | mhCompl |
|---|---|---|---|---|---|
| small-1536 | 0.667 | 0.578 | 0.622 | 0.667 | 0.577 |
| large-3072 | 0.733 | 0.656 | 0.674 | 0.689 | 0.620 |
| **large-1024** | **0.756** | **0.689** | **0.707** | **0.744** | **0.654** |

**Regime B：reranker wide=10（最终配置）**
| model | Hit | MRR | R@2 | Compl | mhCompl |
|---|---|---|---|---|---|
| small-1536 | 0.956 | 0.867 | 0.915 | 0.867 | 0.731 |
| large-3072 | 0.933 | 0.856 | 0.874 | 0.900 | 0.810 |
| large-1024 | 0.911 | 0.856 | 0.870 | 0.889 | 0.808 |

---

## 反直觉①：降维不掉，large-1024 反而**赢**了 large-3072

Regime A 里 large 砍到 1024 维，Hit/MRR/R@2/Compl **五项全比原生 3072 高**。Hit/MRR/R@2 是确定性指标（无 judge 噪音），三项一致更高 → **真的，不是抖动**。

**为什么？** 我们只有 250 个 chunk，3072 维对这么小的库**过剩**，多出的维度更多是噪音、干扰余弦排序。MRL 把重要信息塞前面，截到 1024 = "留信号、丢噪音"。幅度小（Hit +0.023≈1题，Compl +0.055≈2-3题），但方向在 5 个指标全一致，纯巧合概率低。

> **认知①：降维在小语料上不是质量代价，可能是质量增益。"维度越多越好"在自己数据上是反的。**

### 脚本 label bug（又一次"自动判定不可信"）
脚本打印 `ΔCompl=+0.055 掉了`——逻辑只判"超不超噪音floor"、没判方向，把**涨**误标成**掉**。和 Day3 "自动甜点=15" 同性质。已修：分 d>0（降维更好）/ d<0（真掉了）/ 噪音内 三档。

> **认知②：自动 verdict 只会按预设模板贴标签，不会"看懂"数据方向。结论永远人来判。**

---

## 反直觉②：reranker 是"大平衡器"（embedding × reranker 真交互）

对比两 regime 的 embedding 间差距：
- **无 reranker：三者拉得开** —— Compl 0.667 / 0.689 / 0.744，small 明显垫底
- **带 reranker：三者贴平** —— Compl 0.867 / 0.900 / 0.889，最大差 0.033 且 Hit 方向还和 Compl 打架（small Hit 最高 0.956）

**embedding 之间的差距，裸检索时明显，一加 reranker 就被抹平到噪音里。** 这是前几天讨论的 "embedding × reranker 交互" 的实锤——**reranker 替弱 embedding 补了课。**

> **认知③：有强 reranker → 别在 embedding 上花钱；没 reranker → embedding 质量直接决定结果。预算该花在 reranker，不是升级 embedding。**

---

## 预判对账（诚实版，机制猜错一处）
- **Regime A：方向对** —— large 裸检索 Hit 真涨（+0.066），有腾挪空间。但 Compl 只 +0.022（贴噪音floor），检索优势没怎么转化成答案质量。
- **Regime B：机制猜错** —— 我说"small recall@10=0.956 已满格、large 没空间"。实际 **large 的 Hit 反而更低（0.933 < 0.956）**——large 在这语料上检索并不比 small 强。我默认的"large=更强检索"前提本身不成立。large 的 Compl +0.033 但检索同时变差（方向打架）→ 判它是 judge 噪音，非真本事。

---

## Day4 最终结论
1. **出厂配置：留 small-1536 + reranker(wide=10)。** 带 reranker 时三种 embedding 的 Compl 全落噪音带内，large 贵 6.5× API **买不到下游提升**。
2. **选型双重打脸"越大越好"**：模型轴（large 没比 small 强、甚至检索略弱）+ 维度轴（3072 没比 1024 强、甚至略弱）。**招牌 benchmark ≠ 你数据上的表现，必须自己 eval。**（周6"没端到端 eval 就不能选型"再验证）
3. **解了"基线会不会错"的担心**：large 并不更好，**small 不仅没塌，还被证明是性价比最优**。

---

## 控制变量法的边界（这两天串起来的方法论）
- 控制变量给的是**「其它变量摁在当前值」条件下**的效应——真实但**局部**。
- **无交互 → 局部=全局，可迁移；有交互 → 局部≠全局。** "reranker 值不值"绑在 small 底座上，就是 embedding×reranker 交互的体现。
- 错的不是方法，是**过度外推**：每个结论后面都跟一句"(在 XX 固定前提下)"。
- 有交互时三档应对（按成本）：全因子 / 坐标下降+回头复检（周8 Day2 组合优化）/ 专测交互（今天的 regime A vs B）。

---

## 阶段二 RAG 调优闭环（周5-7 汇总）
检索端全部旋钮已在 55 题体系定档：
- **chunk=2000**（≈512 token 业界标准，之前在 under-chunking）
- **merge min_size=50**（碎片清零，但 chunk=2000 时几乎不触发）
- **top_k=2**（multi_hop 要≥2，k=3 引噪音）
- **reranker on, wide=10**（Compl 0.667→0.867，杀手场景 multi_hop）
- **embedding=small-1536**（large 不值，降维证明维度非越多越好）

---

## 穿插（补课）：多级缓存（Multi-Level Cache）

> 周7 Day4 计划穿插本是"多级缓存"，当天被"控制变量法"讨论顶替，事后补上。

- **为什么分层**：单层逼你二选一（快+小+贵 / 慢+大+便宜）；分层不二选一——上层吃最热一小撮，下层兜长尾，每层吸收上层未命中的。经典栈：Caffeine → Redis → DB；浏览器 → CDN → 源站。
- **三决策**：分几层（本地L1+Redis L2 最常见，层越多一致性越难）/ 每层放什么（L1 只放最热小集合）/ 一致性容忍度（L1 短 TTL 容忍几秒不一致，换免跨机器失效）。
- **核心痛点：多级失效**。数据变→所有层都要失效。Redis 中心化好办，**最难是 N 台机器各自的本地 L1**（无中央开关，靠短 TTL 或广播失效）。多级缓存最大工程税。
- **映射 LLM/RAG**：
  - RAG 检索本身就是多级过滤：**embedding 粗筛(便宜·广) → reranker 精排(贵·窄) → LLM 生成(最贵·准)**，每层缩小候选抬高成本。今天 embedding small→large = 选"最便宜层用哪个引擎"；reranker 粗捞→精排 = 两级。
  - LLM 缓存栈分层：L1 精确缓存(hash) → L2 语义缓存(embedding) → L3 Prompt Caching(KV) → miss 全量调用。
  - 模型路由 = 算力多级缓存：Haiku→Sonnet→Opus，便宜算力当上层 cache。
  - 多级失效在 LLM 同构：语义缓存答案过时 = 分布式 L1 失效 → 接昨天"陈旧交给 TTL、别让阈值兼职"。
- **设计哲学**：让最便宜的层吃掉最多流量，贵的层只处理漏下来的。代价永远是层越多、一致性/失效越难。

---

## 今日金句
- **"越大越好"是要被 eval 打脸的直觉**——模型轴、维度轴双双在自己数据上翻车。
- **reranker 是 embedding 的大平衡器**——有它在，embedding 升级的钱白花。
- **自动 verdict 只贴模板不看方向**——降维"涨"被标成"掉"，结论永远人判。
- **控制变量给局部真相，有交互别外推**——结论后面永远跟"(在 XX 固定前提下)"。

## 产出文件
- day4_embedding_eval.py（模型 × regime 矩阵，复用 small/large-3072，含 label bug 修复）
- day1_eval.py（升级：embed_model/embed_dims 旋钮，缓存 key 含维度）
- day4_large3072_cells.json（large-3072 手动存盘，省重算）
- day4_embedding_results.json
- day4_notes.md
