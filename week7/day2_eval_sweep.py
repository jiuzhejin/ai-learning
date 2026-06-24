"""
周7 Day2: top_k 调优 sweep（固定 chunk=2000 merge on，变 top_k）

背景：chunk_size 横扫发现 chunk=2000(≈500 token，业界标准尺寸)全线质量最优，
但 input token 随块增大陡升(+76%)。而 chunk=2000 时平均仅 1.2 个相关块/题，
top_k=3 有约 2/3 预算喂在无关大块上 → 改攻 top_k。

判据（eval-first，开跑前钉死）:
  主判据: 质量(Hit/MRR/Compl)掉多少
  成本:   input token 省多少
  护栏:   Faithfulness 不掉、Halluc=0
  目标:   找"质量几乎不掉、成本大降"的最小 k（盲猜 k=2）

⚠️ 成本: chunk=2000 的 250 块 embedding 上一轮已缓存(0s)。3 个 k × 55 题，
   约 $0.3-0.4，10-15 分钟。InTok 会随 k 线性下降，正是本轮要量的东西。
"""

import os
import json
from day1_eval import run_eval, SCRIPT_DIR

FIXED_CHUNK = 2000      # 上一轮质量最优档
FIXED_MIN = 50          # merge on
TOLERANCE = 1.2
TOP_KS = [1, 2, 3]
SWEEP_PATH = os.path.join(SCRIPT_DIR, "day2_topk_results.json")


def row_metrics(summary, k):
    r = summary.get("retrieval", {})
    g = summary.get("generation", {})
    e = summary.get("end_to_end", {})
    tok = summary.get("total_tokens", {})
    return {
        "Hit": r.get("Hit_Rate"),
        "MRR": r.get("MRR"),
        "P_at_k": r.get(f"P@{k}"),
        "R_at_k": r.get(f"R@{k}"),
        "Faith": g.get("Faithfulness"),
        "Compl": g.get("Completeness"),
        "Halluc": e.get("Hallucination_Rate"),
        "InTok": tok.get("input"),
        "OutTok": tok.get("output"),
    }


def fmt(v):
    if isinstance(v, float):
        return f"{v:.3f}"
    if v is None:
        return "  -  "
    return str(v)


def main():
    print("=" * 72)
    print(f"Day2 top_k sweep | chunk={FIXED_CHUNK} merge on(min={FIXED_MIN}) | top_k ∈ {TOP_KS}")
    print("=" * 72)

    table = []
    all_runs = []

    def save_progress():
        with open(SWEEP_PATH, "w") as f:
            json.dump({
                "config": {"chunk_size": FIXED_CHUNK, "min_size": FIXED_MIN,
                           "tolerance": TOLERANCE, "top_ks": TOP_KS},
                "table": table,
                "runs": all_runs,
            }, f, indent=2, ensure_ascii=False)

    for k in TOP_KS:
        print(f"\n{'#' * 72}")
        print(f"# 跑 chunk={FIXED_CHUNK}, top_k={k}")
        print(f"{'#' * 72}")
        try:
            out = run_eval(
                chunk_size=FIXED_CHUNK, top_k=k,
                min_size=FIXED_MIN, tolerance=TOLERANCE,
                results_path=None, verbose=False,
            )
        except Exception as e:
            print(f"\n⚠️ top_k={k} 失败: {type(e).__name__}: {e}")
            print("   跳过此组合，继续后面的（已完成的已存盘，不会丢）")
            continue
        all_runs.append(out)
        table.append({
            "label": f"chunk={FIXED_CHUNK} top_k={k}",
            "n_chunks": out.get("n_chunks", "-"),
            **row_metrics(out["summary"], k),
        })
        save_progress()  # 每跑完一组立刻存，保护已花的钱

    # --- 对比表 ---
    print(f"\n\n{'=' * 72}")
    print("对比表 | 质量(Hit/MRR/Compl)掉多少  vs  成本(InTok)省多少；护栏 Faith/Halluc")
    print("=" * 72)
    header = f"{'config':<22}{'Hit':>8}{'MRR':>8}{'Compl':>8}{'Faith':>8}{'Halluc':>8}{'InTok':>9}"
    print(header)
    print("-" * len(header))
    for row in table:
        print(f"{row['label']:<22}{fmt(row['Hit']):>8}{fmt(row['MRR']):>8}{fmt(row['Compl']):>8}"
              f"{fmt(row['Faith']):>8}{fmt(row['Halluc']):>8}{row['InTok']:>9,}")

    print("\n注: 检索指标确定性可复现；生成指标(Compl/Faith)有 ~±0.02 噪音带，小差异别过度解读。")

    # --- 存盘（兜底；循环里每组已增量存过）---
    save_progress()
    print(f"\n结果已保存: {SWEEP_PATH}")


if __name__ == "__main__":
    main()
