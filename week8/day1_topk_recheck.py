"""
周8 Day1: 组合优化 —— top_k 坐标下降回头复检

背景（为什么要复检）:
  周7 调五个旋钮是"坐标下降"：每次只动一个、其它摁住。但摁住的值是分时定的——
  top_k=2 是 Day2「reranker 还不存在」时选的。Day3/Day4 已实锤两个交互
  （代理饱和≠终点饱和、reranker 是大平衡器），所以"局部最优拼起来=全局最优"
  这个前提不成立，必须在「其它全摁最终值」下回头验 top_k。

  假设方向: top_k 该往上走——reranker 现在从 wide=10 池子精排，第3/4槽位质量也被拉高了，
           k=2 可能偏小（机制同 Day3 发现 wide 该加大）。
  左邻居 k=1 免测: Day2 已知 k=1 craters multi_hop，且 reranker 救不了"只给1块"
                 （multi_hop 结构上要拼多块）——用已知知识换钱，不重测。

判据（eval-first，开跑前钉死）:
  主判据: Completeness（终点指标）
  显著线: ΔCompl ≥ 0.03 才算"该往上调"；±0.02 是 judge 噪音带，0.03 内当没动
  金丝雀: multi_hop 的 Completeness（top_k 的金丝雀，要拼多块）
  方向参考: Hit / MRR（确定性、可复现，交叉验方向；但 R@k 的 k 不同不可直接比）
  结论形态: 若 k=3/k=4 都没 ≥0.03 → "k=2 在 reranker 开启后仍是最优"（干净的发现）

成本:
  k=2 不重跑——直接读 Day4 缓存（small-1536 + rerank 那格 = Compl 0.867）
  只新跑 k=3 / k=4，各 55 题、reranker 开，约 10-15 分钟、几毛钱
  每组跑完立刻存盘，保护已花的钱

⚠️ 控制变量铁律: rerank_wide 必须显式钉 10。默认是 top_k*3，
   不写死则 k=3→wide=9、k=4→wide=12，等于同时动两个旋钮，结果不可解释。
"""

import os
import sys
import json

# 复用 week7 的 eval 框架（day1_eval 内部路径走自己的 __file__，数据仍指向 week7）
WEEK7_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "week7")
sys.path.insert(0, WEEK7_DIR)
from day1_eval import run_eval  # noqa: E402

# ---- 出厂配置（其它旋钮全摁最终值，只动 top_k）----
FIXED_CHUNK = 2000
FIXED_MIN = 50
FIXED_TOL = 1.2
FIXED_RERANK = True
FIXED_WIDE = 10          # ★ 显式钉死，不让它跟着 top_k 变
# embed_model 用 day1_eval 默认 text-embedding-3-small（出厂配置）

TOP_KS = [3, 4]          # 新跑；k=2 读 Day4 缓存
NOISE = 0.03             # 显著线：ΔCompl ≥ 0.03 才算"该动"

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
DAY4_RESULTS = os.path.join(WEEK7_DIR, "day4_embedding_results.json")
OUT_PATH = os.path.join(SCRIPT_DIR, "day1_topk_recheck_results.json")


def load_k2_baseline():
    """从 Day4 结果读 k=2 基准（rerank 区 small-1536 那格）。"""
    d = json.load(open(DAY4_RESULTS))
    label, m = next((lab, m) for lab, m in d["rerank"] if lab == "small-1536")
    return {
        "top_k": 2,
        "Hit": m["Hit"],
        "MRR": m["MRR"],
        "Compl": m["Compl"],
        "mh_Compl": m["mh_Compl"],
        "reused": True,
    }


def run_k(k):
    """实跑一个 top_k（其它全摁最终值），抽出决策指标。"""
    out = run_eval(
        chunk_size=FIXED_CHUNK, top_k=k,
        min_size=FIXED_MIN, tolerance=FIXED_TOL,
        reranker=FIXED_RERANK, rerank_wide=FIXED_WIDE,   # wide 钉死
        results_path=None, verbose=False,
    )
    s = out["summary"]
    return {
        "top_k": k,
        "Hit": s["retrieval"]["Hit_Rate"],
        "MRR": s["retrieval"]["MRR"],
        "Compl": s["generation"]["Completeness"],
        "mh_Compl": s["by_type"]["multi_hop"]["Completeness"],
        "reused": False,
    }


def verdict(compl, base_compl):
    d = compl - base_compl
    if d >= NOISE:
        return f"↑ 该上调（ΔCompl=+{d:.3f} ≥ {NOISE}）"
    if d <= -NOISE:
        return f"↓ 更差（ΔCompl={d:.3f}）"
    return f"≈ 噪音内（ΔCompl={d:+.3f}），k=2 仍最优"


def main():
    print("=" * 78)
    print(f"周8 Day1 | top_k 复检 | 固定 chunk={FIXED_CHUNK} merge(min={FIXED_MIN}) "
          f"rerank(wide={FIXED_WIDE}) embed=small | top_k: 2(缓存) + {TOP_KS}(新跑)")
    print(f"显著线 ΔCompl ≥ {NOISE}（±0.02 judge 噪音带内不算数）")
    print("=" * 78)

    rows = []

    # --- k=2 基准（复用 Day4）---
    try:
        base = load_k2_baseline()
        rows.append(base)
        print(f"\n[k=2] 复用 Day4 缓存: Compl={base['Compl']:.3f} "
              f"mh_Compl={base['mh_Compl']:.3f} Hit={base['Hit']:.3f} MRR={base['MRR']:.3f}")
    except Exception as e:
        print(f"\n⚠️ 读 k=2 基准失败: {type(e).__name__}: {e}")
        print("   把 day4_embedding_results.json 结构贴出来，先别继续——没基准无从判定")
        return

    base_compl = base["Compl"]
    base_mh = base["mh_Compl"]

    def save():
        json.dump({
            "config": {"chunk_size": FIXED_CHUNK, "min_size": FIXED_MIN,
                       "tolerance": FIXED_TOL, "reranker": FIXED_RERANK,
                       "rerank_wide": FIXED_WIDE, "embed_model": "text-embedding-3-small",
                       "noise_threshold": NOISE},
            "baseline_k2": base,
            "rows": rows,
        }, open(OUT_PATH, "w"), indent=2, ensure_ascii=False)

    save()  # 先把基准落盘

    # --- 新跑 k=3 / k=4 ---
    for k in TOP_KS:
        print(f"\n{'#' * 78}")
        print(f"# 实跑 top_k={k} (wide 钉死={FIXED_WIDE})")
        print(f"{'#' * 78}")
        try:
            row = run_k(k)
        except Exception as e:
            print(f"⚠️ top_k={k} 失败: {type(e).__name__}: {e}")
            print("   跳过此组，已跑的已存盘不会丢")
            continue
        rows.append(row)
        save()  # 每组跑完立刻存，保护已花的钱
        print(f"[k={k}] Compl={row['Compl']:.3f} mh_Compl={row['mh_Compl']:.3f} "
              f"Hit={row['Hit']:.3f} MRR={row['MRR']:.3f}")

    # --- 对比表 + 判定 ---
    print(f"\n\n{'=' * 78}")
    print("复检结果 | 决策看 Compl（终点）；mh_Compl 是 top_k 金丝雀；Hit/MRR 方向参考")
    print("=" * 78)
    header = f"{'top_k':>6}{'Compl':>9}{'ΔCompl':>9}{'mh_Compl':>10}{'Δmh':>8}{'Hit':>8}{'MRR':>8}  {'判定':<28}"
    print(header)
    print("-" * len(header))
    for r in rows:
        dc = r["Compl"] - base_compl
        dmh = r["mh_Compl"] - base_mh
        tag = "（基准）" if r["top_k"] == 2 else verdict(r["Compl"], base_compl)
        print(f"{r['top_k']:>6}{r['Compl']:>9.3f}{dc:>+9.3f}{r['mh_Compl']:>10.3f}"
              f"{dmh:>+8.3f}{r['Hit']:>8.3f}{r['MRR']:>8.3f}  {tag:<28}")

    print(f"\n注: R@k 因 k 不同未列入横比（@k 范围会变）。结论以 Compl 为准，mh/Hit/MRR 交叉验方向。")
    print(f"结果已保存: {OUT_PATH}")


if __name__ == "__main__":
    main()
