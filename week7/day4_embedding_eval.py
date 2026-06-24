"""
周7 Day4: embedding 模型对比 —— 检索端最后一块空白

背景:
  检索端四大旋钮 chunk/top_k/reranker/wide 已在 55 题体系打穿，只剩 embedding 模型没过正式 eval。
  周6 Day1 只用 10 题看了检索一致性，没端到端。今天补上，闭环阶段二 RAG 调优。

核心预判（接 Day3 recall 天花板）:
  Day3 算过 small 的 recall@10=0.956——带 reranker(wide=10) 时 small 检索已近满格。
  => 预判: 换 large，在「带 reranker」时几乎没空间；在「裸检索 top-2」(small 仅 Hit@2=0.667)时才有腾挪余地。
  即: 更强 embedding 的价值，可能被下游 reranker「吸收」掉。

设计: 模型 × 两 regime
  模型: small(1536) / large(3072) / large 降维到 1024（周6 的 MRL 降维问题）
  regime A: 无 reranker，裸 top_k=2（隔离 embedding 原始质量）
  regime B: reranker wide=10（最终配置，看 embedding 还有没有用）
  固定: chunk=2000 + merge(min_size=50) + top_k=2

复用（省钱）:
  small/A  = day2_topk_results.json run1（同配置，全量 summary）
  small/B  = day3_wide_sweep_results.json wide=10 行
  其余 4 格实跑。embedding 成本本身可忽略（周6 结论 ~1.3%），large 贵在 API 单价但量级很小。

成本: 4 实跑格 × (55生成+45judge)，其中 2 格 +55 rerank ≈ 510 次调用
  想省可把 MODELS 里 large-1024 注释掉 → 降到 ~255 次

判读纪律: Completeness 是终点；检索看 Hit/recall；带不带 reranker 两栏对照看「价值活在哪层」
运行: ~/ai-learning/.venv/bin/python day4_embedding_eval.py
"""

import os
import json
from day1_eval import run_eval, SCRIPT_DIR
from day3_rerank_eval import flat

CHUNK_SIZE, TOP_K, MIN_SIZE, WIDE = 2000, 2, 50, 10
NOISE_FLOOR = 0.02

# (label, model, dimensions)
MODELS = [
    ("small-1536", "text-embedding-3-small", None),
    ("large-3072", "text-embedding-3-large", None),
    ("large-1024", "text-embedding-3-large", 1024),  # 降维：省内存/算力，质量保得住吗
]

DAY2_TOPK = os.path.join(SCRIPT_DIR, "day2_topk_results.json")
DAY3_SWEEP = os.path.join(SCRIPT_DIR, "day3_wide_sweep_results.json")
LARGE3072 = os.path.join(SCRIPT_DIR, "day4_large3072_cells.json")  # 已跑完手动存盘，复用免重算
OUT = os.path.join(SCRIPT_DIR, "day4_embedding_results.json")


def cell(label, model, dims, reranker):
    """取一个格子的指标 dict {Hit,MRR,R@2,Compl,mh_Compl}。能复用就复用，否则实跑。"""
    # --- 复用 small ---
    if model == "text-embedding-3-small" and dims is None:
        if not reranker and os.path.exists(DAY2_TOPK):
            s = json.load(open(DAY2_TOPK))["runs"][1]["summary"]
            f = flat(s)
            print(f"[{label}/无rerank] 复用 day2_topk run1")
            return {"Hit": f["Hit_Rate"], "MRR": f["MRR"], "R@2": f["R@2"],
                    "Compl": f["Completeness"],
                    "mh_Compl": s["by_type"]["multi_hop"]["Completeness"], "reused": True}
        if reranker and os.path.exists(DAY3_SWEEP):
            row = next(r for r in json.load(open(DAY3_SWEEP))["rows"] if r["wide"] == WIDE)
            print(f"[{label}/rerank] 复用 day3_wide_sweep wide={WIDE}")
            return {"Hit": row["Hit"], "MRR": row["MRR"], "R@2": row["R@2"],
                    "Compl": row["Compl"], "mh_Compl": row["mh_Compl"], "reused": True}
    # --- 复用 large-3072（已跑完手动存盘）---
    if model == "text-embedding-3-large" and dims is None and os.path.exists(LARGE3072):
        c = json.load(open(LARGE3072))["rerank" if reranker else "no_rerank"]
        print(f"[{label}/{'rerank' if reranker else '无rerank'}] 复用 day4_large3072_cells")
        return {**c, "reused": True}
    # --- 实跑 ---
    tag = f"{label}/{'rerank' if reranker else '无rerank'}"
    print(f"\n[{tag}] 实跑 ...")
    out = run_eval(chunk_size=CHUNK_SIZE, top_k=TOP_K, min_size=MIN_SIZE,
                   reranker=reranker, rerank_wide=WIDE if reranker else None,
                   embed_model=model, embed_dims=dims,
                   results_path=None, verbose=False)
    s = out["summary"]; f = flat(s)
    return {"Hit": f["Hit_Rate"], "MRR": f["MRR"], "R@2": f["R@2"],
            "Compl": f["Completeness"],
            "mh_Compl": s["by_type"]["multi_hop"]["Completeness"], "reused": False}


def print_table(title, cells):
    print(f"\n--- {title} ---")
    print(f"{'model':>12} {'Hit':>6} {'MRR':>6} {'R@2':>6} {'Compl':>7} {'mhCompl':>8}")
    print("-" * 50)
    for label, c in cells:
        print(f"{label:>12} {c['Hit']:>6.3f} {c['MRR']:>6.3f} {c['R@2']:>6.3f} "
              f"{c['Compl']:>7.3f} {c['mh_Compl']:>8.3f}")


def main():
    results = {"no_rerank": [], "rerank": []}
    for label, model, dims in MODELS:
        results["no_rerank"].append((label, cell(label, model, dims, reranker=False)))
        results["rerank"].append((label, cell(label, model, dims, reranker=True)))

    print("\n" + "=" * 60)
    print(f"embedding 模型对比 (chunk={CHUNK_SIZE} k={TOP_K}, rerank wide={WIDE})")
    print("=" * 60)
    print_table("Regime A: 无 reranker（裸检索，隔离 embedding 原始质量）", results["no_rerank"])
    print_table("Regime B: reranker wide=10（最终配置，看 embedding 还有没有用）", results["rerank"])

    # --- 验证预判 ---
    print("\n--- 预判验证：large 的价值活在哪层？---")
    sa = dict(results["no_rerank"])["small-1536"]
    la = dict(results["no_rerank"])["large-3072"]
    sb = dict(results["rerank"])["small-1536"]
    lb = dict(results["rerank"])["large-3072"]
    da_compl = la["Compl"] - sa["Compl"]
    db_compl = lb["Compl"] - sb["Compl"]
    print(f"  无rerank: large vs small  ΔCompl={da_compl:+.3f} ΔHit={la['Hit']-sa['Hit']:+.3f}"
          f"{'  (>噪音floor 真涨)' if abs(da_compl)>=NOISE_FLOOR else '  (噪音内)'}")
    print(f"  带rerank: large vs small  ΔCompl={db_compl:+.3f} ΔHit={lb['Hit']-sb['Hit']:+.3f}"
          f"{'  (>噪音floor 真涨)' if abs(db_compl)>=NOISE_FLOOR else '  (噪音内)'}")
    print("  预判: 带 reranker 时 small 已近满格(recall@10=0.956)，large 应几乎没空间(Δ落噪音内)")
    print("        若属实 => 强 embedding 的价值被下游 reranker 吸收，省钱该选 small")

    # --- 降维 ---
    if any(l == "large-1024" for l, *_ in MODELS):
        l1024_a = dict(results["no_rerank"]).get("large-1024")
        if l1024_a:
            d = l1024_a["Compl"] - la["Compl"]
            # 注意分方向：d>0 是降维反而更好（小语料维度灾难），d<0 才是掉了
            if abs(d) < NOISE_FLOOR:
                verdict = "  持平（噪音内）"
            elif d > 0:
                verdict = "  降维反而更高（小语料 3072 维过剩，截断去噪）"
            else:
                verdict = "  掉了（降维有质量代价）"
            print(f"\n--- 降维(MRL): large-1024 vs large-3072(无rerank) ---")
            print(f"  ΔCompl={d:+.3f}{verdict}  (维度省 2/3)")

    with open(OUT, "w") as f:
        json.dump(results, f, indent=2, ensure_ascii=False)
    print(f"\n结果已保存: {OUT}")


if __name__ == "__main__":
    main()
