"""
周6 Day4 穿插: RAG 评估指标

两层评估:
1. 检索层: Precision@k, Recall@k, MRR — 需要标注 "正确 chunk"
2. 生成层: LLM-as-Judge — 用 Haiku 当裁判评分

实验设计:
- 先用合成方式为 5 个问题标注相关 chunk (人工 + LLM 辅助)
- 计算 Embedding-only vs Reranker 的检索指标
- 用 Haiku 对 Day4 实验2 的两组答案打分

预估成本: ~$0.02 (Haiku 评估调用)
"""
import json
import os
import anthropic
import numpy as np

OFOX_API_KEY = os.environ.get("OFOX_API_KEY", "")
claude_client = anthropic.Anthropic(api_key=OFOX_API_KEY, base_url="https://api.ofox.io/anthropic")
JUDGE_MODEL = "claude-haiku-4-5-20251001"

# Day4 实验2 的结果
RESULT_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                           "day4_reranker_results.json")


# ============================================================
# Part 1: 检索指标 (概念 + 计算)
# ============================================================

def explain_retrieval_metrics():
    """用一个简单例子解释三个核心指标"""
    print("=" * 70)
    print("Part 1: 检索指标 — Precision@k, Recall@k, MRR")
    print("=" * 70)

    print("""
假设一个问题有 4 个真正相关的 chunk: {A, B, C, D}
我们的 RAG 检索了 top_k=5, 返回: [X, A, C, Y, B]
                                   ✗  ✓  ✓  ✗  ✓

Precision@k = 检索结果中有多少是对的
  Precision@3 = 2/3 = 0.667  (前3个里2个对的)
  Precision@5 = 3/5 = 0.600  (前5个里3个对的)

Recall@k = 所有正确 chunk 中捞到了多少
  Recall@3 = 2/4 = 0.500  (4个对的里捞到2个)
  Recall@5 = 3/4 = 0.750  (4个对的里捞到3个)

MRR (Mean Reciprocal Rank) = 第一个正确结果排第几
  第一个正确结果 A 在第 2 位 → Reciprocal Rank = 1/2 = 0.5
  多个问题的 MRR = 所有 RR 的平均值
""")

    # 用我们的实际数据演示
    print("-" * 70)
    print("用我们的数据演示 (需要人工标注哪些 chunk 是相关的)")
    print("-" * 70)

    # 人工标注: 基于 Day3/Day4 实验中观察到的结果
    # 这些是根据实验中 LLM 实际引用的 chunk 推断的
    ground_truth = {
        # Q3: Pierre 在沙龙的行为 — 实验中多次引用这些 chunk
        "Q3": {
            "question": "How does Pierre behave at Anna Pavlovna's soirée?",
            "relevant_chunks": {66, 63, 61, 105, 59, 90},  # 包含 Pierre 在沙龙的描写
            "note": "多个 chunk 描写 Pierre 的社交笨拙和言行",
        },
        # Q7: 老伯爵临终 — 几个 chunk 描写临终场景
        "Q7": {
            "question": "Describe the scene where the old Count Bezukhov is dying",
            "relevant_chunks": {487, 488, 250, 391},
            "note": "第六次中风、临终圣事、门外人群",
        },
        # Q8: Prince Andrei 参军动机 — Day3 的经典案例
        "Q8": {
            "question": "What motivates Prince Andrei to join the army?",
            "relevant_chunks": {166, 164, 165, 190},  # Andrei 自己讨论参军
            "note": "chunk 166 是关键: 'why are you going to the war'",
        },
        # Q9: Borodino 战役 — 50k 切片中不存在
        "Q9": {
            "question": "What happens at the Battle of Borodino?",
            "relevant_chunks": set(),  # 空集 — 没有相关 chunk
            "note": "50k 切片不包含 Borodino 战役内容",
        },
        # Q2: Prince Vasili 是谁 — 多个 chunk 有描写
        "Q2": {
            "question": "Who is Prince Vasili and what does he want?",
            "relevant_chunks": {258, 514, 507, 260},
            "note": "继承人身份、探望伯爵、施压遗嘱",
        },
    }

    # 加载 Day4 实验2 的结果
    with open(RESULT_PATH) as f:
        day4_results = json.load(f)

    emb_results = day4_results["embedding_only"]
    rer_results = day4_results["embedding_rerank"]

    # 计算指标
    print(f"\n  {'问题':>4} {'':>5} {'P@3':>6} {'R@3':>6} {'MRR':>6}")
    print(f"  {'─' * 30}")

    metrics_emb = {"p": [], "r": [], "rr": []}
    metrics_rer = {"p": [], "r": [], "rr": []}

    question_indices = {"Q2": 1, "Q3": 2, "Q7": 6, "Q8": 7, "Q9": 8}

    for q_label, q_idx in question_indices.items():
        gt = ground_truth[q_label]["relevant_chunks"]
        if not gt:
            # Q9: 没有相关 chunk, 特殊处理
            # 如果检索结果里没有相关的 = 正确行为
            emb_chunks = set(emb_results[q_idx]["chunks"])
            rer_chunks = set(rer_results[q_idx]["chunks"])
            # P@3 = 不适用 (没有正确答案), R@3 = 不适用
            print(f"  {q_label:>4} {'Emb':>5}  {'N/A':>5} {'N/A':>5} {'N/A':>5}  (无相关 chunk)")
            print(f"  {'':>4} {'Rer':>5}  {'N/A':>5} {'N/A':>5} {'N/A':>5}")
            continue

        for label, results, metrics in [
            ("Emb", emb_results, metrics_emb),
            ("Rer", rer_results, metrics_rer),
        ]:
            retrieved = results[q_idx]["chunks"]
            retrieved_set = set(retrieved)

            # Precision@3
            hits = len(retrieved_set & gt)
            p3 = hits / len(retrieved)

            # Recall@3
            r3 = hits / len(gt)

            # MRR: 第一个正确结果的位置
            rr = 0
            for rank, chunk_idx in enumerate(retrieved):
                if chunk_idx in gt:
                    rr = 1 / (rank + 1)
                    break

            metrics["p"].append(p3)
            metrics["r"].append(r3)
            metrics["rr"].append(rr)

            prefix = q_label if label == "Emb" else ""
            print(f"  {prefix:>4} {label:>5}  {p3:>5.3f} {r3:>5.3f} {rr:>5.3f}  "
                  f"chunks={retrieved}  hits={retrieved_set & gt}")

    # 平均值
    print(f"\n  {'平均':>4} {'Emb':>5}  {np.mean(metrics_emb['p']):>5.3f} "
          f"{np.mean(metrics_emb['r']):>5.3f} {np.mean(metrics_emb['rr']):>5.3f}")
    print(f"  {'':>4} {'Rer':>5}  {np.mean(metrics_rer['p']):>5.3f} "
          f"{np.mean(metrics_rer['r']):>5.3f} {np.mean(metrics_rer['rr']):>5.3f}")


# ============================================================
# Part 2: LLM-as-Judge
# ============================================================

JUDGE_PROMPT = """You are evaluating a RAG system's answer quality. Rate the answer on a scale of 1-5.

Scoring rubric:
1 = Completely wrong or irrelevant answer
2 = Mentions the topic but answer is mostly incorrect or very incomplete
3 = Partially correct, captures some key points but misses important ones
4 = Mostly correct, covers main points with minor omissions
5 = Excellent, comprehensive and accurate answer

Special case: If the answer correctly states it cannot answer due to insufficient context, and the context truly doesn't contain the answer, give it a 4 (honest refusal is better than hallucination).

Question: {question}

Context chunks provided to the RAG system:
{context}

RAG system's answer:
{answer}

Return ONLY a JSON object: {{"score": <1-5>, "reason": "<one sentence explanation>"}}"""


def llm_judge(question, answer, chunks_text):
    """用 Haiku 给答案打分"""
    prompt = JUDGE_PROMPT.format(
        question=question, context=chunks_text, answer=answer,
    )
    response = claude_client.messages.create(
        model=JUDGE_MODEL, max_tokens=200,
        messages=[{"role": "user", "content": prompt}],
    )
    raw = response.content[0].text.strip()
    start = raw.find("{")
    end = raw.rfind("}") + 1
    result = json.loads(raw[start:end])
    return result


def run_llm_judge():
    """对 Day4 实验2 的两组答案做 LLM 评估"""
    print(f"\n{'=' * 70}")
    print("Part 2: LLM-as-Judge — 用 Haiku 评估答案质量")
    print("=" * 70)

    with open(RESULT_PATH) as f:
        day4_results = json.load(f)

    emb_results = day4_results["embedding_only"]
    rer_results = day4_results["embedding_rerank"]

    scores_emb = []
    scores_rer = []

    for qi in range(len(emb_results)):
        q = emb_results[qi]["question"]
        print(f"\nQ{qi+1}: \"{q}\"")

        # 评估方案 A
        judge_a = llm_judge(q, emb_results[qi]["answer"], f"chunks: {emb_results[qi]['chunks']}")
        scores_emb.append(judge_a["score"])

        # 评估方案 B
        judge_b = llm_judge(q, rer_results[qi]["answer"], f"chunks: {rer_results[qi]['chunks']}")
        scores_rer.append(judge_b["score"])

        diff = judge_b["score"] - judge_a["score"]
        diff_str = f"+{diff}" if diff > 0 else str(diff) if diff < 0 else "="
        print(f"  Emb-only:   {judge_a['score']}/5  {judge_a['reason']}")
        print(f"  Emb+Rerank: {judge_b['score']}/5  {judge_b['reason']}  [{diff_str}]")

    # 汇总
    print(f"\n{'=' * 70}")
    print("LLM-as-Judge 汇总")
    print(f"{'=' * 70}")

    print(f"\n  {'':>20} {'Emb-only':>10} {'Emb+Rerank':>12}")
    print(f"  {'─' * 44}")
    print(f"  {'平均分':>20} {np.mean(scores_emb):>10.2f} {np.mean(scores_rer):>12.2f}")
    print(f"  {'最低分':>20} {min(scores_emb):>10} {min(scores_rer):>12}")
    print(f"  {'最高分':>20} {max(scores_emb):>10} {max(scores_rer):>12}")

    # 逐题对比
    print(f"\n  逐题:")
    print(f"  {'问题':>4} {'Emb':>5} {'Rer':>5} {'变化':>5}")
    print(f"  {'─' * 22}")
    better = 0
    worse = 0
    same = 0
    for qi in range(len(scores_emb)):
        diff = scores_rer[qi] - scores_emb[qi]
        if diff > 0:
            symbol = f" +{diff}"
            better += 1
        elif diff < 0:
            symbol = f" {diff}"
            worse += 1
        else:
            symbol = "  ="
            same += 1
        print(f"  Q{qi+1:>2} {scores_emb[qi]:>5} {scores_rer[qi]:>5} {symbol}")

    print(f"\n  变好: {better}题, 变差: {worse}题, 不变: {same}题")


# ============================================================
# Part 3: 评估方法对比总结
# ============================================================

def summary():
    print(f"\n{'=' * 70}")
    print("总结: 三种评估方法对比")
    print(f"{'=' * 70}")
    print("""
  方法              优点                    缺点                  适用场景
  ─────────────────────────────────────────────────────────────────────
  人工标注          最准确                  贵、慢、不可扩展      小规模验证、基准集
  合成数据          可扩展、成本低          质量取决于生成模型    冷启动、大规模测试
  LLM-as-Judge      快速、可扩展            有偏差、不完全可靠    快速迭代、A/B 对比

  实际生产环境通常是:
  1. 先用 LLM-as-Judge 快速迭代 (每次调参后自动跑)
  2. 关键节点用人工标注验证 (发布前、大改后)
  3. 上线后用用户反馈 (点赞/点踩) 持续监控
""")

    print("观察要点:")
    print("  1. LLM-as-Judge 的分数和你的直觉一致吗?")
    print("  2. Judge 给 'cannot answer' 的回答打了几分? 合理吗?")
    print("  3. 检索指标 (P/R/MRR) 和最终答案质量的相关性强吗?")
    print("  4. 用 LLM 评估 LLM, 有什么根本性的问题?")
    print(f"{'=' * 70}")


def main():
    explain_retrieval_metrics()
    run_llm_judge()
    summary()


if __name__ == "__main__":
    main()
