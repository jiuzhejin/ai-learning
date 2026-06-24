"""
周7 Day3 预判: embedding recall@k —— 各 wide 的天花板

逻辑: reranker 只能从 embedding 粗捞的 top-wide 池子里挑。
  若 gold chunk 不在 top-wide 内，reranker 再强也救不回。
  所以 embedding 的 Hit@k (≥1 个 gold 落在 top-k) 就是 wide=k 时 reranker 后 Hit 的上限。

只算检索，用已缓存的 chunk 向量 + 55 次 query embedding（几乎 $0），不碰生成/judge。
运行: ~/ai-learning/.venv/bin/python day3_recall_ceiling.py
"""

import numpy as np
from day1_eval import (
    chunk_with_line_mapping, merge_short_chunks, embed_texts,
    build_ground_truth, openai_client, EMBED_MODEL,
    BOOK_PATH, TESTSET_PATH,
)
import json

KS = [2, 4, 6, 10, 15]


def main():
    lines = open(BOOK_PATH).readlines()
    cr = chunk_with_line_mapping(lines, max_size=2000)
    cr = merge_short_chunks(cr, min_size=50, max_size=2000, tolerance=1.2)
    chunks = [c[0] for c in cr]
    emb = embed_texts(chunks)  # 命中缓存，不重算
    norms = np.linalg.norm(emb, axis=1)

    testset = json.load(open(TESTSET_PATH))
    questions = testset["questions"]
    gt = build_ground_truth(questions, cr)

    # 只看可回答且有 ground truth 的题（和 eval 的检索指标口径一致）
    qs = [q for q in questions if q["type"] != "unanswerable" and gt.get(q["id"])]
    print(f"参与统计: {len(qs)} 题（可回答且有 GT）\n")

    # 批量 embed 所有 query
    q_vecs = openai_client.embeddings.create(
        model=EMBED_MODEL, input=[q["question"] for q in qs])
    q_vecs = [np.array(d.embedding) for d in q_vecs.data]

    hit_at = {k: 0 for k in KS}
    for q, qv in zip(qs, q_vecs):
        sims = emb @ qv / (norms * np.linalg.norm(qv))
        ranked = np.argsort(sims)[::-1]
        gold = set(gt[q["id"]])
        for k in KS:
            if gold & set(ranked[:k].tolist()):
                hit_at[k] += 1

    n = len(qs)
    print(f"{'k':>4} {'Hit@k(天花板)':>14}")
    print("-" * 22)
    prev = None
    for k in KS:
        rate = hit_at[k] / n
        delta = f"  (+{rate-prev:.3f})" if prev is not None else ""
        print(f"{k:>4} {rate:>14.3f}{delta}")
        prev = rate

    print("\n--- 判读 ---")
    r4, r6 = hit_at[4] / n, hit_at[6] / n
    if abs(r4 - r6) < 0.02:
        print(f"recall@4({r4:.3f}) ≈ recall@6({r6:.3f}) → wide=4 天花板不输 6，倾向 wide=4 是甜点")
    else:
        print(f"recall@4({r4:.3f}) < recall@6({r6:.3f}) 差 {r6-r4:.3f} → wide=4 被天花板压住，需 wide=6")
    print("注意: 这是天花板(检索)，reranker 实际能否摸到还要看它挑得准不准——以 sweep 的 Compl 为终点判据")


if __name__ == "__main__":
    main()
