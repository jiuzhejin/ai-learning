"""
周7 Day3: Reranker 接入正式 eval —— A(无rerank) vs B(rerank) 对决

背景:
  周6 Day4 只用 10 题手验过 reranker，结论"+35% 成本救回 1 题"是小样本手动判断。
  现在用 55 题正式体系 + Day2 的噪音floor 方法论重新回答:
  reranker 到底值不值这笔成本？

配置: 用 Day2 定下的最佳配置 chunk=2000 + merge(min_size=50) + top_k=2
  A 组(基线): 不重跑！直接复用昨天 day2_topk_results.json 的 run1(同配置)
              —— 检索指标确定性逐位复现，生成指标重跑只在 ±0.02 噪音里抖，
                 且 judge 噪音是每次调用随机的，重跑 A 也消不掉 A/B 间的噪音
  B 组: embedding 粗捞 wide=6 → Haiku 重排 → top_k=2（今天实跑）

判读纪律（eval-first / 噪音floor）:
  - 生成指标（Faith/Rel/Compl）有 ±0.02 的 judge 噪音（Day2 实测），小于它的"提升"不算数
  - 检索指标（Hit/MRR/R@k）是确定性的，差多少算多少
  - 决策看终点（Completeness），不看代理（Hit）

成本量级: 55 题 ×2 组生成 + 45 ×2 judge + 55 rerank ≈ 250 次调用
运行: ~/ai-learning/.venv/bin/python day3_rerank_eval.py
"""

import os
import json
from day1_eval import run_eval, SCRIPT_DIR

# 昨天基线文件 + 复用哪条 run（run1 = chunk2000/k2/min50，与本实验 A 组同配置）
BASELINE_FILE = os.path.join(SCRIPT_DIR, "day2_topk_results.json")
BASELINE_RUN_IDX = 1

# --- 实验配置（改这里）---
CHUNK_SIZE = 2000
TOP_K = 2
MIN_SIZE = 50
RERANK_WIDE = 6  # 粗捞窗口 = top_k * 3

# Day2 标定的噪音floor：生成指标小于此差值不可信
NOISE_FLOOR = 0.02

# --- 粗略单价（$/MTok），仅用于估个量级，不是精确账 ---
PRICE = {
    "sonnet_in": 3.0, "sonnet_out": 15.0,   # 生成 + judge 用 Sonnet
    "haiku_in": 1.0, "haiku_out": 5.0,       # rerank 用 Haiku
}

B_PATH = os.path.join(SCRIPT_DIR, "day3_rerank_B_results.json")


def load_baseline():
    """从昨天的 sweep 结果复用 A 组基线，不重跑。
    校验配置一致，防止文件被改后悄悄对错基线。"""
    d = json.load(open(BASELINE_FILE))
    run = d["runs"][BASELINE_RUN_IDX]
    cfg = run["config"]
    assert cfg["chunk_size"] == CHUNK_SIZE and cfg["top_k"] == TOP_K and cfg["min_size"] == MIN_SIZE, \
        f"基线配置不匹配本实验: {cfg}"
    print(f"A 组(基线) 复用 {os.path.basename(BASELINE_FILE)} run{BASELINE_RUN_IDX} "
          f"(chunk={cfg['chunk_size']} k={cfg['top_k']} min={cfg['min_size']})，不重跑")
    return run


def gen_cost(tokens):
    """生成 token 的美元估算（Sonnet）"""
    return tokens["input"] / 1e6 * PRICE["sonnet_in"] + tokens["output"] / 1e6 * PRICE["sonnet_out"]


def rerank_cost(tokens):
    """rerank token 的美元估算（Haiku）"""
    return (tokens.get("rerank_input", 0) / 1e6 * PRICE["haiku_in"]
            + tokens.get("rerank_output", 0) / 1e6 * PRICE["haiku_out"])


def flat(summary):
    """把嵌套 summary 摊平成 {指标名: 值}，便于对齐打印"""
    out = {}
    for section in ("retrieval", "generation", "end_to_end"):
        out.update(summary.get(section, {}))
    return out


def print_diff(name, a, b, is_gen):
    """打印单行对比，生成指标标注是否超过噪音floor"""
    delta = b - a
    if is_gen and abs(delta) < NOISE_FLOOR:
        tag = "  (< 噪音floor, 不可信)"
    elif delta > 0:
        tag = "  ↑"
    elif delta < 0:
        tag = "  ↓ 变差!"
    else:
        tag = ""
    print(f"  {name:<16} A={a:.3f}  B={b:.3f}  Δ={delta:+.3f}{tag}")


def main():
    print("\n" + "#" * 60)
    print(f"# A 组: 无 reranker (chunk={CHUNK_SIZE} k={TOP_K} merge={MIN_SIZE}) —— 复用昨天基线，不重跑")
    print("#" * 60)
    a = load_baseline()

    print("\n" + "#" * 60)
    print(f"# B 组: reranker on (wide={RERANK_WIDE} → top {TOP_K})")
    print("#" * 60)
    b = run_eval(chunk_size=CHUNK_SIZE, top_k=TOP_K, min_size=MIN_SIZE,
                 reranker=True, rerank_wide=RERANK_WIDE, results_path=B_PATH, verbose=False)

    # --- 对比 ---
    fa, fb = flat(a["summary"]), flat(b["summary"])
    gen_keys = {"Faithfulness", "Relevance", "Completeness"}

    print("\n" + "=" * 60)
    print("A(无rerank) vs B(rerank) 对比")
    print("=" * 60)
    print("\n--- 检索指标（确定性，差多少算多少）---")
    for k in fa:
        if k not in gen_keys and k not in ("Refusal_Rate", "Hallucination_Rate"):
            print_diff(k, fa[k], fb[k], is_gen=False)

    print("\n--- 生成指标（有 ±0.02 judge 噪音）---")
    for k in ("Faithfulness", "Relevance", "Completeness"):
        if k in fa:
            print_diff(k, fa[k], fb[k], is_gen=True)

    print("\n--- 端到端（不可回答题）---")
    for k in ("Refusal_Rate", "Hallucination_Rate"):
        if k in fa:
            print_diff(k, fa[k], fb[k], is_gen=False)

    print("\n--- multi_hop 子集（top_k 金丝雀）---")
    ma = a["summary"]["by_type"].get("multi_hop", {})
    mb = b["summary"]["by_type"].get("multi_hop", {})
    for k in ("Hit_Rate", "MRR", "Completeness"):
        if k in ma and k in mb:
            print_diff(f"mh_{k}", ma[k], mb[k], is_gen=(k == "Completeness"))

    print("\n--- 成本 ---")
    ta, tb = a["summary"]["total_tokens"], b["summary"]["total_tokens"]
    ca, cb = gen_cost(ta), gen_cost(tb)
    cb_rer = rerank_cost(tb)
    print(f"  A 生成成本:  ${ca:.4f}")
    print(f"  B 生成成本:  ${cb:.4f}")
    print(f"  B rerank 成本: ${cb_rer:.4f}  (Haiku, in={tb['rerank_input']} out={tb['rerank_output']})")
    print(f"  B 总成本:    ${cb + cb_rer:.4f}")
    extra = (cb + cb_rer) - ca
    pct = extra / ca * 100 if ca else 0
    print(f"  B 比 A 多花:  ${extra:.4f}  ({pct:+.0f}%)")

    print("\n" + "=" * 60)
    print("结论自检：B 在 Completeness（终点指标）上的提升，是否 > 噪音floor 0.02？")
    print("          如果不是，这 +35% 成本就不值——和周6 Day4 小样本结论对照。")
    print("=" * 60)


if __name__ == "__main__":
    main()
