"""
周8 Day1（续）: 组合优化 —— chunk_size 坐标下降回头复检

背景（为什么补这一刀）:
  chunk=2000 和 top_k 一样，是 Day2「reranker 还不存在」时定的（旧前提）。
  top_k 复检已揪出 reranker×top_k 的真交互，那同档嫌疑人 chunk 也必须在
  「其它全摁最终值」下回头验，组合优化才算真正封口。

  假设方向: 往上探。Day2 已扫 300/500/1000/1500/2000 单调上升、2000 没见顶，
           真正约束是成本（input token）。问题：reranker 开着后 2000 还是最优吗？
  下方 (<2000) 免测: Day2 已知单调更差，且"块更小=上下文更碎、reranker 补不回
                    缺的内容"——用已知知识换钱（同 top_k 的 k=1 逻辑）。
  注脚: Day2 单调性是 reranker 关着测的，新前提下下方先验未必严格成立，但道理够硬，接受。

判据（eval-first，沿用 top_k 复检）:
  主判据: Completeness（终点）
  显著线: ΔCompl ≥ 0.03；±0.02 judge 噪音带内不算
  金丝雀: multi_hop 的 Completeness
  方向参考: Hit / MRR（确定性；R@k 因 top_k 不变这里可比）
  成本副指标: InTok（chunk 越大每题喂的字符越多 → input 越贵，正是 Day2 说的约束）

成本:
  chunk=2000 基准读 Day4 缓存不重跑；只新跑 chunk=3000（必要时再加 4000）
  每组跑完立刻存盘

⚠️ 控制变量: 只动 chunk，top_k=2 / merge(min50) / reranker(wide=10) / embed=small 全钉死。
"""

import os
import sys
import json

WEEK7_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "week7")
sys.path.insert(0, WEEK7_DIR)
from day1_eval import run_eval  # noqa: E402

# ---- 出厂配置（其它旋钮全摁最终值，只动 chunk）----
FIXED_TOPK = 2
FIXED_MIN = 50
FIXED_TOL = 1.2
FIXED_RERANK = True
FIXED_WIDE = 10
# embed_model 用默认 text-embedding-3-small

CHUNKS = [3000]          # 新跑（往上探）；chunk=2000 读 Day4 缓存
NOISE = 0.03

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
DAY4_RESULTS = os.path.join(WEEK7_DIR, "day4_embedding_results.json")
OUT_PATH = os.path.join(SCRIPT_DIR, "day1_chunk_recheck_results.json")


def load_chunk2000_baseline():
    """chunk=2000 基准 = 出厂配置，从 Day4 结果读（rerank 区 small-1536 那格）。"""
    d = json.load(open(DAY4_RESULTS))
    label, m = next((lab, m) for lab, m in d["rerank"] if lab == "small-1536")
    return {
        "chunk_size": 2000,
        "Hit": m["Hit"], "MRR": m["MRR"],
        "Compl": m["Compl"], "mh_Compl": m["mh_Compl"],
        "InTok": None, "reused": True,
    }


def run_chunk(c):
    """实跑一个 chunk_size（其它全摁最终值），抽决策指标 + 成本。"""
    out = run_eval(
        chunk_size=c, top_k=FIXED_TOPK,
        min_size=FIXED_MIN, tolerance=FIXED_TOL,
        reranker=FIXED_RERANK, rerank_wide=FIXED_WIDE,
        results_path=None, verbose=False,
    )
    s = out["summary"]
    return {
        "chunk_size": c,
        "Hit": s["retrieval"]["Hit_Rate"],
        "MRR": s["retrieval"]["MRR"],
        "Compl": s["generation"]["Completeness"],
        "mh_Compl": s["by_type"]["multi_hop"]["Completeness"],
        "InTok": out["summary"].get("total_tokens", {}).get("input"),
        "reused": False,
    }


def verdict(compl, base_compl):
    d = compl - base_compl
    if d >= NOISE:
        return f"↑ 该上调（ΔCompl=+{d:.3f} ≥ {NOISE}）"
    if d <= -NOISE:
        return f"↓ 更差（ΔCompl={d:.3f}）"
    return f"≈ 噪音内（ΔCompl={d:+.3f}），chunk=2000 仍最优"


def main():
    print("=" * 80)
    print(f"周8 Day1 续 | chunk 复检 | 固定 top_k={FIXED_TOPK} merge(min={FIXED_MIN}) "
          f"rerank(wide={FIXED_WIDE}) embed=small | chunk: 2000(缓存) + {CHUNKS}(新跑)")
    print(f"显著线 ΔCompl ≥ {NOISE}（±0.02 judge 噪音带内不算数；下方<2000 免测）")
    print("=" * 80)

    rows = []

    try:
        base = load_chunk2000_baseline()
        rows.append(base)
        print(f"\n[chunk=2000] 复用 Day4 缓存: Compl={base['Compl']:.3f} "
              f"mh_Compl={base['mh_Compl']:.3f} Hit={base['Hit']:.3f} MRR={base['MRR']:.3f}")
    except Exception as e:
        print(f"\n⚠️ 读 chunk=2000 基准失败: {type(e).__name__}: {e}")
        print("   没基准无从判定，先停")
        return

    base_compl, base_mh = base["Compl"], base["mh_Compl"]

    def save():
        json.dump({
            "config": {"top_k": FIXED_TOPK, "min_size": FIXED_MIN, "tolerance": FIXED_TOL,
                       "reranker": FIXED_RERANK, "rerank_wide": FIXED_WIDE,
                       "embed_model": "text-embedding-3-small",
                       "chunks": CHUNKS, "noise_threshold": NOISE},
            "baseline_chunk2000": base,
            "rows": rows,
        }, open(OUT_PATH, "w"), indent=2, ensure_ascii=False)

    save()

    for c in CHUNKS:
        print(f"\n{'#' * 80}")
        print(f"# 实跑 chunk={c} (top_k 钉死={FIXED_TOPK}, wide 钉死={FIXED_WIDE})")
        print(f"{'#' * 80}")
        try:
            row = run_chunk(c)
        except Exception as e:
            print(f"⚠️ chunk={c} 失败: {type(e).__name__}: {e}")
            print("   跳过此组，已跑的已存盘")
            continue
        rows.append(row)
        save()
        intok = f"{row['InTok']:,}" if row['InTok'] else "-"
        print(f"[chunk={c}] Compl={row['Compl']:.3f} mh_Compl={row['mh_Compl']:.3f} "
              f"Hit={row['Hit']:.3f} MRR={row['MRR']:.3f} InTok={intok}")

    # --- 对比表 + 判定 ---
    print(f"\n\n{'=' * 80}")
    print("复检结果 | 决策看 Compl（终点）；mh_Compl 金丝雀；Hit/MRR 方向参考；InTok 成本")
    print("=" * 80)
    header = (f"{'chunk':>7}{'Compl':>9}{'ΔCompl':>9}{'mh_Compl':>10}{'Δmh':>8}"
              f"{'Hit':>8}{'MRR':>8}{'InTok':>10}  {'判定':<28}")
    print(header)
    print("-" * len(header))
    for r in rows:
        dc = r["Compl"] - base_compl
        dmh = r["mh_Compl"] - base_mh
        intok = f"{r['InTok']:,}" if r['InTok'] else "-"
        tag = "（基准）" if r["chunk_size"] == 2000 else verdict(r["Compl"], base_compl)
        print(f"{r['chunk_size']:>7}{r['Compl']:>9.3f}{dc:>+9.3f}{r['mh_Compl']:>10.3f}"
              f"{dmh:>+8.3f}{r['Hit']:>8.3f}{r['MRR']:>8.3f}{intok:>10}  {tag:<28}")

    print(f"\n注: 决策以 Compl 为准；chunk 越大 InTok 越贵（Day2 的成本约束），"
          f"涨幅没过 0.03 就别为它多烧 token。")
    print(f"结果已保存: {OUT_PATH}")


if __name__ == "__main__":
    main()
