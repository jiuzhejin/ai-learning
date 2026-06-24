# 周7 Day1: RAG 评估体系设计 + 测试集构建

## 今天做了什么

### 1. 准备测试材料

- 下载富兰克林自传英文原版（Project Gutenberg，公版书）
- 原始文件 89K tokens，492 段落
- 去掉编者导言（1-98行）和编者年表（6004-6119行），只保留自传正文
- 最终文件: `franklin_auto_body.txt`，5905 行，369KB

为什么去掉编者内容？跑评估时发现 F01（"Franklin 出生在哪？"）检索指标全 0 但答对了——因为编者导言第 26 行也提到了出生地，和正文第 263 行重复。同一信息出现在两处会导致 ground truth 标注不完整，检索指标失真。

### 2. 学习评估指标体系

#### 检索层指标 — 找得对不对

| 指标 | 含义 | 公式 | 侧重 |
|------|------|------|------|
| P@k (Precision) | 返回结果里有多少是对的 | 命中数 / k | 惩罚噪音 |
| R@k (Recall) | 应该找到的找到了多少 | 命中数 / 应找到总数 | 惩罚遗漏 |
| MRR | 第一个正确结果排第几 | 1 / 排名 | 关注排序质量 |
| Hit Rate | 至少命中一个的比例 | 0 或 1 | 底线指标 |

**P@k 和 R@k 的矛盾：** k 调大 → R 升（漏得少）→ P 降（噪音多），反之亦然。这就是 top_k 调参的本质。

**R@k 的局限：** 如果一道题只映射到 1 个 relevant chunk，R@k 退化为 0/1 二值，和 Hit Rate 一样没区分度。R@k 在多 chunk 答案场景才有价值。

**MRR 最实用：** RAG 通常只用 top-1~3 送给 LLM，好结果排第 5 也没用。MRR 直接衡量"好结果是不是排在前面"。

#### 生成层指标 — 答得好不好

| 指标 | 含义 | 打分 |
|------|------|------|
| Faithfulness | 说的都对吗？不编造 | 二值 (0/1) |
| Relevance | 对题了吗？不跑偏 | 二值 (0/1) |
| Completeness | 说全了吗？不遗漏 | 三档 (0/0.5/1) |

三者独立：一个回答可以引用正确（F高）、答对了题（R高），但只说了一半（C低）。

**为什么 Faithfulness 和 Relevance 用二值？** 越简单越不容易扯皮，LLM 裁判也更容易判准。五分制区分度差（周6 验证过：10 题 9 个 4 分）。

**LLM-as-Judge 的改进：** 这次给裁判提供标准答案（reference answer），让它对照着打分，而不是凭空判断。解决了周6 Day4 发现的"裁判没有标准答案"缺陷。

#### 端到端指标

| 指标 | 含义 |
|------|------|
| 正确率 | 回答正确（或部分正确）的比例 |
| 拒答率 | Unanswerable 题正确拒答的比例 |
| 幻觉率 | 编造原文没有的信息的比例 |

#### 错误归因：分层记录

同一道题答错了可能有两种原因：
- 检索失败 → 根本没找到相关 chunk → 生成层再强也没用
- 检索成功但生成失败 → 找到了但 LLM 答歪了

所以评估脚本要分层记录：先看检索命中没有，再看生成质量。调优时才知道该改哪一层。

### 3. 构建测试集

55 道题，4 种类型：

| 类型 | 数量 | 目的 | 例子 |
|------|------|------|------|
| Factual | 22 | 单点事实查找 | "Franklin 的父亲做什么的？" |
| Multi-hop | 13 | 连接两段以上信息 | "素食习惯如何帮助 Franklin 多读书？" |
| Reasoning | 10 | 推断动机/因果 | "为什么拒绝壁炉专利？" |
| Unanswerable | 10 | 文档里没有但容易误答 | "风筝实验发生了什么？" |

每题标注:
```json
{
  "id": "F01",
  "question": "Where was Benjamin Franklin born?",
  "answer": "Boston, New England",
  "source_lines": [165],
  "type": "factual",
  "difficulty": "easy"
}
```

**为什么用 source_lines 而不是 chunk ID？** 因为换 chunk_size 时 chunk ID 会变。用行号标注，切分策略随便换，ground truth 自动重新映射。

**Unanswerable 题的设计思路：** 选的是大众和 Franklin 强关联但不在这本自传里的内容——风筝实验（只提了一句没有细节）、独立宣言（自传写到 1757 年就停了）、双焦眼镜（完全没提）。这些最容易引诱 LLM 从训练数据里编答案。

### 4. 实现评估框架

完整流程:
```
文档 → 切分（记录每个 chunk 对应的行号范围）
          ↓
source_lines → 映射到 chunk ID → 检索 ground truth
          ↓
对每道题: embedding 检索 top_k → 对比 ground truth → 算检索指标
          ↓
把检索到的 chunks 喂给 LLM → 生成答案
          ↓
LLM-as-Judge + 标准答案 → 打分
          ↓
汇总: 检索 + 生成 + 端到端 + 按类型分组
```

关键设计：
- `chunk_with_line_mapping()`: 切分时记录每个 chunk 对应的行号范围
- `build_ground_truth()`: 把 source_lines 映射到 chunk index
- `judge_answerable()` / `judge_unanswerable()`: 两套评分 prompt，有答案的题和不可回答的题分开处理
- 参数可配置: `run_eval(chunk_size=500, top_k=3)`，后续对比实验换参数就行

### 5. 跑出基线

配置: chunk_size=500, top_k=3, embedding=text-embedding-3-small, LLM=claude-sonnet-4-6

#### 整体指标

| 层 | 指标 | 值 | 解读 |
|---|---|---|---|
| 检索 | P@3 | 0.163 | 3 个结果里平均只有 0.5 个有用 |
| 检索 | R@3 | 0.356 | 应找到的只找到了 1/3 |
| 检索 | MRR | 0.344 | 正确结果平均排第 3 位 |
| 检索 | Hit Rate | 0.467 | 超半数题没命中任何相关 chunk |
| 生成 | Faithfulness | 0.956 | 几乎不编造 |
| 生成 | Relevance | 0.756 | 大部分答对了题 |
| 生成 | Completeness | 0.433 | 答案不完整，被检索拖累 |
| 端到端 | 拒答率 | 1.000 | 10 道 unanswerable 全部正确拒答 |
| 端到端 | 幻觉率 | 0.000 | 零幻觉 |

#### 按类型分组

| 类型 | Faithfulness | Relevance | Completeness | Hit Rate | MRR |
|------|-------------|-----------|-------------|----------|-----|
| factual (22) | 0.95 | 0.77 | 0.52 | 0.45 | 0.35 |
| multi_hop (13) | 0.92 | 0.62 | 0.15 | 0.38 | 0.24 |
| reasoning (10) | 1.00 | 0.90 | 0.60 | 0.60 | 0.47 |

#### 核心发现

**1. 检索是瓶颈，不是生成**

Hit Rate 不到 50%，意味着超过一半的题，LLM 根本拿不到正确信息。生成层 Faithfulness 0.956 说明模型很守规矩（给什么答什么，不编造），但巧妇难为无米之炊。

**2. 短 chunk 碎片是"万金油"噪音**

chunk #746 只有 13 字符（`B. Franklin."`），一个签名碎片。但它出现在几乎每次检索结果里——embedding 向量信息量不足，跟包含 "Franklin" 的问题都有一定相似度，占掉 top_k 名额挤走真正有用的 chunk。

原因：递归切分只有 max_size 上限，没有 min_size 下限。切完最后剩下的短碎片会单独成 chunk。需要后处理合并。

**3. Multi-hop 最难（Completeness 0.15）**

Multi-hop 题需要连接多个段落的信息，但 top_3 只返回 3 个 chunk，很难同时覆盖分散在不同位置的多个事实。Hit Rate 只有 0.38（最低），检索层就输了。

**4. Reasoning 表现最好**

原因：推理题的答案通常集中在一个段落里（"为什么做X"的解释紧跟在事件描述后面），检索更容易命中。Hit Rate 0.60 是三种类型最高的。

**5. 拒答能力满分**

System prompt 里 "answer based ONLY on the provided context" 有效。10 道 unanswerable 题（风筝实验、独立宣言、驻法大使等）全部正确拒答，零幻觉。这说明 LLM 能区分"检索到的内容"和"训练数据中的知识"。

**6. Ground truth 标注容易遗漏**

第一次跑（用含编者导言的文件）时，F01 检索指标全 0 但答案满分——模型从编者导言里找到了出生地信息，但我们只标注了正文里的来源。这导致检索指标假阴性。解决方案是去掉编者内容，避免重复信息干扰评估。

### 调优方向（后续几天）

基于基线数据，优先级：

| 优先级 | 方向 | 预期改善 |
|--------|------|---------|
| P0 | 过滤/合并短 chunk（消灭万金油噪音） | Hit Rate ↑ |
| P0 | 调 chunk_size（300/500/1000 对比） | Hit Rate + Completeness ↑ |
| P1 | 调 top_k（1/3/5/10 对比） | R@k ↑ 但 P@k ↓ |
| P1 | 加 reranker | MRR ↑，把噪音排下去 |
| P2 | 换 embedding 模型 | 整体检索质量 ↑ |

## 穿插内容

### 评估结果缓存

评估脚本的 embedding 已有文件缓存（内容哈希做 key）。但 LLM 生成和 Judge 评分没有缓存——每次跑都重新调 API。

后续优化方向：
- 对同一配置（chunk_size + top_k + 同一问题），生成结果可以缓存
- 但模型有随机性，缓存意味着放弃了观察方差的机会
- 折中方案：跑 3 次取平均，缓存后不重跑

这和生产环境的缓存策略一致——确定性结果（embedding）适合缓存，非确定性结果（LLM 生成）要权衡一致性和成本。

## 产出文件

- `~/ai-learning/week7/franklin_autobiography.txt` — 原始下载
- `~/ai-learning/week7/franklin_auto_clean.txt` — 去掉 Gutenberg 头尾
- `~/ai-learning/week7/franklin_auto_body.txt` — 去掉编者内容，只保留自传正文
- `~/ai-learning/week7/test_set.json` — 55 题测试集
- `~/ai-learning/week7/day1_verify_testset.py` — 标注验证脚本
- `~/ai-learning/week7/day1_eval.py` — 评估框架
- `~/ai-learning/week7/day1_eval_results.json` — 基线结果
