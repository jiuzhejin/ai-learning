# 周8 Day1：组合优化 — top_k 坐标下降回头复检

## 今天干了什么
- 周7 五个旋钮是**分时**坐标下降定的，`top_k=2` 是 Day2「reranker 还没接」时选的（旧前提）
- 既然 Day3/Day4 已实锤交互（代理饱和≠终点饱和、reranker 是大平衡器），就在「其它全摁最终值」下**回头验 top_k**
- 固定 chunk=2000 / merge(min50) / reranker(**wide=10 钉死防混淆**) / embed=small，只扫 top_k
- **k=1 免测**：Day2 已知 k=1 craters multi_hop，且 reranker 救不了"只给一块"（multi_hop 结构上要拼多块）—— 用已知知识换钱
- **k=2 读 Day4 缓存不重跑**，只新跑 k=3 / k=4

## eval-first（开跑前钉死）
- 主判据：Completeness（终点）
- 显著线：ΔCompl ≥ 0.03；±0.02 是 judge 噪音带，门内不算
- 金丝雀：mh_Compl（top_k 要拼多块，对 k 最敏感）
- 方向参考：Hit / MRR（确定性、可复现；R@k 的 k 不同不可横比）

## 结果
| top_k | Compl | ΔCompl | mh_Compl | Δmh | Hit | MRR | InTok |
|---|---|---|---|---|---|---|---|
| 2（缓存）| 0.867 | — | 0.731 | — | 0.956 | 0.867 | — |
| **3** | **0.889** | +0.022 | 0.808 | **+0.077** | 0.956 | 0.900 | 70.6k |
| 4 | 0.878 | +0.011 | 0.808 | +0.077 | 0.956 | 0.878 | 93.1k |

## 判定
- **头条保留 k=2**：预注册的 aggregate ΔCompl ≥ 0.03 没过线，守规则=不 p-hacking。坐标下降的 k=2 在**总体指标上是稳定不动点** → 组合优化头条结论成立 ✅
- **但金丝雀抓到一个真实交互**：
  - mh_Compl 从 0.731→0.808（+0.077，远超噪音），且 k=4 复现到**同一个值 0.808** → 复现 = 不是 judge 噪音
  - 算术对账：`0.077 × 13/45 = +0.022` = k=3 的 aggregate ΔCompl，**全部总体增益可 100% 归因到 multi_hop**，被另外 2/3 不吃多块的题（factual/reasoning）稀释到阈值以下
  - 正中开跑假设：reranker × top_k 交互真实，k=2 在 multi_hop 上确实留了分；aggregate 盖住、金丝雀揪出
- **k=4 是过度检索**：mh 已封顶、aggregate 反降、Faithfulness 0.956（factual 0.93→0.91）、input +32% → 要动只动 k=3，绝不到 k=4
- **Halluc=0.100（k=3）判 1-flip judge 噪音**：上下文更多的 k=4 反而 0 次 → 方向反了，不是"k 越大越爱编"的真退化（单调性证伪，不补跑）
- **可执行**：multi_hop 占比高的用途 → k=3 值得（增益全是真 multi_hop，+32% input 可接受）；通用/factual 为主 → k=2

## 续：chunk 复检（组合优化封口）
chunk=2000 也是 Day2 pre-reranker 定的，同 top_k 一档嫌疑人。固定 top_k=2/merge/rerank(wide=10)/embed=small，往上探 chunk=3000（下方<2000 Day2 已知更差，免测）。

| chunk | Compl | ΔCompl | mh_Compl | Δmh | Hit | MRR | InTok |
|---|---|---|---|---|---|---|---|
| 2000（缓存）| 0.867 | — | 0.731 | — | 0.956 | 0.867 | — |
| 3000 | 0.856 | −0.011 | 0.846 | **+0.115** | **0.867** | 0.789 | 74.4k |

**判定：chunk=2000 保留，且果断**——aggregate 略降 + 检索变粗（Hit −0.089，确定性指标真掉）+ 更贵（74.4k），三项全输只有 multi_hop 赢 → 不去 4000。

**两个机制必须分清（aggregate 都"没动"，底下完全不同）：**
- top_k 打平 = multi_hop 单边涨被无关题**稀释**（real gain washed down）
- chunk 打平 = multi_hop 涨（+0.115）**被 factual 跌抵消**（两边对冲）。对账：+0.115×13/45=+0.033 正贡献，aggregate −0.011 → factual 净掉约 0.044
- → 同样"aggregate 没动"，可以是稀释也可以是对冲，只有看 sub-population 才分得清

**跨实验综合（做了 chunk 才看得到）—— 帮 multi_hop 有两个杠杆，但不等价：**
| 杠杆 | multi_hop | 检索 Hit | aggregate | |
|---|---|---|---|---|
| top_k 2→3 | +0.077 | 0.956 不变 ✅ | +0.022 | 加上下文不伤检索 |
| chunk 2000→3000 | +0.115 | 掉到 0.867 ❌ | −0.011 | 牺牲点查精度换共定位 |

→ **要帮 multi_hop，加 top_k，别加 chunk。** top_k 干净加上下文不动检索粒度；chunk 拿 factual 点查精度换 multi_hop 共定位（大块把"两跳"装进同一块）。

**测量陷阱（修正脚本注释）**：改 chunk_size 会让 GT 的 chunk 映射本身漂移，跨 chunk 的检索指标定义变了、不能干净横比。铁证：multi_hop Hit 掉（0.85）但 Compl 涨（0.846）——大块没命中 GT 块也答得出。这里只能信终点 Compl，代理 Hit 被映射漂移污染。比 top_k 更深一层：不是代理指错方向，是改旋钮把代理的定义都改了。

**组合优化封口**：两个 pre-reranker 嫌疑人（top_k、chunk）都在最终配置下复检完毕，出厂配置不变 → 坐标下降在 aggregate 上扛住，头条成立。

## 认知变化
1. **「低于行动阈值」≠「在噪音里」**：0.03 这道线是用来滤 judge 噪音的，但 +0.022 可复现+可归因，是**真效应被稀释**，被自动 verdict 一句"噪音内"当垃圾扔了——这两件事不能混成一句话
2. **预注册阈值防 p-hacking + 预注册金丝雀揭被稀释的结构**，两者都要、缺一不可。只有阈值会漏掉 sub-population 的真效应；只有金丝雀会让你 p-hacking
3. **自动 verdict 第三次翻车**（Day3 自动甜点=15、Day4 label bug、今天"噪音内"）——它永远只看 aggregate / 只贴模板，**决策必须人来**
4. **1-flip 不必每次补跑**：真效应应随旋钮单调，方向反了即噪音（单调性证伪，省一次补跑钱）
5. **"全局最优"取决于按哪个 population 定义**：坐标下降出厂配置在 aggregate 上是局部不动点，但 sub-population 上有被稀释的真交互——组合优化的结论不是非黑即白
6. **"aggregate 没动"有两种底层机制——稀释 vs 对冲**：top_k 是单边增益被稀释，chunk 是 multi_hop 涨被 factual 跌对冲。一个是"有真增益只是小"，一个是"拿一类题换另一类题"，只有拆 sub-population 才分得清
7. **同一目标的多个杠杆不等价**：top_k 和 chunk 都能给 multi_hop 加上下文，但 top_k 不伤检索、chunk 牺牲点查精度——选杠杆要看副作用，不只看主效应
8. **改旋钮可能把代理指标的定义都改了**：跨 chunk_size 时 GT 映射漂移，检索指标不可横比（mh Hit 掉但 Compl 涨为证）。比"代理≠终点"更深——代理在不同条件下根本不是同一把尺

## 工程副线
- 脚本疏漏：`results_path=None` 导致逐题明细没存盘，想查 Halluc 那 1 题得补跑 → 教训：**sweep 模式也该留逐题明细钩子**，否则事后无从下钻
- `rerank_wide` 必须显式钉死（默认 top_k*3）——不钉就等于同时动两个旋钮，结果不可解释。控制变量在代码里要显式

## 一句话
组合优化封口：两个 pre-reranker 嫌疑人（top_k、chunk）在最终配置下复检，出厂配置 aggregate 上扛住、头条成立。但金丝雀两次揪出被 aggregate 盖住的结构——top_k 是稀释、chunk 是对冲；且帮 multi_hop 该加 top_k 不该加 chunk（前者不伤检索）。「低于阈值」≠「是噪音」；「aggregate 没动」可能是稀释也可能是对冲。
