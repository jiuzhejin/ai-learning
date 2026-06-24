"""
周7 Day3 实验2: rerank_wide 横扫 —— 粗捞窗口的甜点区在哪

背景:
  实验1 发现 rerank 成本 ≈ wide × chunk_size，大块下 wide=6 就 +69%。
  问题: 更窄的 wide 能不能保住大部分收益、把成本压回去？
  对照昨天扫 chunk_size / top_k，今天扫第三个旋钮 wide，同一套方法论。

设计:
  固定 chunk=2000 + merge(min_size=50) + top_k=2（Day2 最佳）
  A 基线: 复用昨天 day2_topk_results.json run1（不重跑）
  wide=6: 复用实验1 的 day3_rerank_B_results.json（不重跑）
  wide=4/10/15: 今天实跑

判读纪律:
  - Completeness 是终点：看它随 wide 涨到哪封顶（边际收益拐点）
  - 检索指标确定性，差多少算多少
  - 成本看 rerank_input：应随 wide 近似线性增长
  - 甜点 = Compl 已封顶的最小 wide（再大只加钱不加质量）

运行: ~/ai-learning/.venv/bin/python day3_wide_sweep.py
"""

import os
import json
from day1_eval import run_eval, SCRIPT_DIR
from day3_rerank_eval import (
    load_baseline, flat, gen_cost, rerank_cost,
    CHUNK_SIZE, TOP_K, MIN_SIZE, NOISE_FLOOR,
)

WIDES = [4, 6, 10, 15]
REUSE_WIDE6 = os.path.join(SCRIPT_DIR, "day3_rerank_B_results.json")
SWEEP_PATH = os.path.join(SCRIPT_DIR, "day3_wide_sweep_results.json")


def run_one(wide):
    """跑（或复用）单个 wide 的 reranker eval"""
    if wide == 6 and os.path.exists(REUSE_WIDE6):
        print(f"\n[wide={wide}] 复用 day3_rerank_B_results.json，不重跑")
        return json.load(open(REUSE_WIDE6))
    print(f"\n[wide={wide}] 实跑 reranker eval ...")
    return run_eval(chunk_size=CHUNK_SIZE, top_k=TOP_K, min_size=MIN_SIZE,
                    reranker=True, rerank_wide=wide,
                    results_path=None, verbose=False)


def main():
    a = load_baseline()
    fa = flat(a["summary"])
    a_compl = fa["Completeness"]

    rows = []
    for w in WIDES:
        out = run_one(w)
        s = out["summary"]
        f = flat(s)
        t = s["total_tokens"]
        rows.append({
            "wide": w,
            "Hit": f["Hit_Rate"], "MRR": f["MRR"], "R@2": f["R@2"],
            "Compl": f["Completeness"],
            "rerank_in": t.get("rerank_input", 0),
            "total_cost": gen_cost(t) + rerank_cost(t),
            "mh_Compl": s["by_type"].get("multi_hop", {}).get("Completeness"),
        })

    # --- 对比表 ---
    print("\n" + "=" * 78)
    print(f"rerank_wide 横扫 (chunk={CHUNK_SIZE} k={TOP_K})  | A 基线 Compl={a_compl:.3f}")
    print("=" * 78)
    print(f"{'wide':>5} {'Hit':>6} {'MRR':>6} {'R@2':>6} {'Compl':>7} {'ΔvsA':>7} "
          f"{'mhCompl':>8} {'rerankTok':>10} {'$total':>8}")
    print("-" * 78)
    for r in rows:
        d = r["Compl"] - a_compl
        flag = "" if abs(d) >= NOISE_FLOOR else " (噪音内)"
        mh = f"{r['mh_Compl']:.3f}" if r["mh_Compl"] is not None else "  -  "
        print(f"{r['wide']:>5} {r['Hit']:>6.3f} {r['MRR']:>6.3f} {r['R@2']:>6.3f} "
              f"{r['Compl']:>7.3f} {d:>+7.3f} {mh:>8} {r['rerank_in']:>10,} {r['total_cost']:>8.4f}{flag}")

    # --- 边际分析: Compl 封顶点 + 成本/质量 ---
    print("\n--- 边际看点 ---")
    best = max(rows, key=lambda r: r["Compl"])
    print(f"  Compl 最高: wide={best['wide']} (Compl={best['Compl']:.3f})")
    # 找"已达最高 Compl 噪音范围内"的最小 wide = 甜点
    sweet = next((r for r in rows if best["Compl"] - r["Compl"] < NOISE_FLOOR), best)
    print(f"  甜点(达峰值噪音内的最小 wide): wide={sweet['wide']} "
          f"(Compl={sweet['Compl']:.3f}, ${sweet['total_cost']:.4f})")
    print(f"  rerank token 是否随 wide 近似线性: {[r['rerank_in'] for r in rows]}")

    with open(SWEEP_PATH, "w") as f:
        json.dump({"baseline_compl": a_compl, "rows": rows}, f, indent=2, ensure_ascii=False)
    print(f"\n结果已保存: {SWEEP_PATH}")


if __name__ == "__main__":
    main()
