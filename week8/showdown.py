"""
周8 长上下文 vs RAG 正式对决（阶段二压轴）

唯一变量 = 上下文来源（RAG 检索 top-2  vs  长上下文塞全本 90k），其余全钉死:
  - 生成器:  deepseek-chat（两臂同一个，缓存也在这）  ← 唯一从 week7 改的轴
  - Reranker: Haiku @OFOX（RAG 内部组件，不动）
  - Judge:    Sonnet @OFOX（跟 week7 同一把尺，分数可横比）
  - Embedding: text-embedding-3-small @OFOX（DeepSeek 没 embedding）
  - 语料:     franklin_auto_body.txt（跟 week7 完全一致）

三维记账: 质量(judge 复用) / 成本(真实 cache_read 拆分) / 延迟(TTFT + 端到端)
逐题增量存盘 + 断点续跑（OFOX/DeepSeek 半路挂了不丢数据）

运行:
  ~/ai-learning/.venv/bin/python week8/showdown.py rag      # RAG 臂（= 重基线）
  ~/ai-learning/.venv/bin/python week8/showdown.py rag2     # RAG 臂第二遍（测 DeepSeek 噪音 floor）
  ~/ai-learning/.venv/bin/python week8/showdown.py lc       # 长上下文臂
  ~/ai-learning/.venv/bin/python week8/showdown.py sum      # 汇总三维对照
"""

import os
import sys
import json
import time
import numpy as np
import anthropic

# 复用 week7 的全部积木（检索/rerank/judge/汇总都不变，只换生成器）
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "week7"))
import day1_eval as ev

# ---- DeepSeek 生成器（Anthropic 格式端点，smoke 测试已确认） ----
DEEPSEEK_KEY = os.environ.get("DEEPSEEK_API_KEY", "")
deepseek_client = anthropic.Anthropic(
    api_key=DEEPSEEK_KEY, base_url="https://api.deepseek.com/anthropic",
    timeout=180.0, max_retries=5,  # 90k 输入 + 网络抖动，给足超时和重试
)
GEN_MODEL = "deepseek-chat"  # 不思考，对齐 week7 Sonnet 基线

# ---- 出厂配置（week8 Day1 封口，唯一不同是生成器搬 DeepSeek） ----
FACTORY = dict(chunk_size=2000, min_size=50, top_k=2, rerank_wide=10,
               embed_model="text-embedding-3-small", embed_dims=None)

# ---- DeepSeek-chat 价格（USD/1M token）—— 2026-06-24 官方文档核对 ----
#   占位旧值(元): miss=0.5/hit=0.05/out=2.0；真实(USD): miss=0.14/hit=0.0028/out=0.28
#   关键变化: hit/miss 比 0.10→0.02（缓存比假设便宜5倍）→ LC 臂更便宜 → 成本比缩小
#   注: deepseek-chat 已映射 v4-flash 非思考(2026-07-24下线)；标准价，未计夜间半价档
#   token 数是实测真值；成本是 token×单价的派生量，改这里即可重算
PRICE = {"input_miss": 0.14, "input_hit": 0.0028, "output": 0.28}

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
BODY_PATH = os.path.join(SCRIPT_DIR, "..", "week7", "franklin_auto_body.txt")
RESULTS = {
    "rag":  os.path.join(SCRIPT_DIR, "showdown_rag_results.json"),
    "rag2": os.path.join(SCRIPT_DIR, "showdown_rag2_results.json"),
    "lc":   os.path.join(SCRIPT_DIR, "showdown_lc_results.json"),
}

LC_SYSTEM_PROMPT = """You are a knowledgeable assistant. Answer questions based ONLY on the full text of Benjamin Franklin's autobiography provided below.

Rules:
- Use ONLY the information in the provided autobiography to answer
- If the autobiography doesn't contain enough information to answer, say "I cannot answer this based on the provided context" and briefly explain why
- Keep answers concise (2-4 sentences)
- Be specific — cite names, dates, numbers from the text"""


# ============================================================
# DeepSeek 生成（streaming 取 TTFT，final message 取 usage）
# ============================================================
def _generate_ds(system, user_content):
    """统一的 DeepSeek 生成调用。user_content 可以是 str 或 content block 列表。
    返回 answer / ttft / total_time / usage(含缓存字段)。"""
    t0 = time.time()
    ttft = None
    parts = []
    with deepseek_client.messages.stream(
        model=GEN_MODEL, max_tokens=300, system=system,
        messages=[{"role": "user", "content": user_content}],
    ) as stream:
        for text in stream.text_stream:
            if ttft is None:
                ttft = time.time() - t0
            parts.append(text)
        final = stream.get_final_message()
    u = final.usage
    return {
        "answer": "".join(parts),
        "ttft": ttft,
        "total_time": time.time() - t0,
        "usage": {
            "input_tokens": u.input_tokens,
            "output_tokens": u.output_tokens,
            "cache_read": getattr(u, "cache_read_input_tokens", 0) or 0,
            "cache_creation": getattr(u, "cache_creation_input_tokens", 0) or 0,
        },
    }


def generate_rag(query, context_chunks):
    """RAG 生成:检索到的 chunks 当上下文（system + 格式跟 week7 一字不差）"""
    parts = [f"[Excerpt {i+1}]\n{text}" for i, (text, sim) in enumerate(context_chunks)]
    context = "\n\n---\n\n".join(parts)
    user_message = f"Context excerpts:\n\n{context}\n\n---\n\nQuestion: {query}"
    return _generate_ds(ev.RAG_SYSTEM_PROMPT, user_message)


def generate_lc(query, corpus):
    """长上下文生成:全本当稳定前缀（隐式缓存），问题当变化后缀。
    corpus 单独成块 → 55 题前缀完全一致 → 第1题后全部 cache_read 命中。"""
    content = [
        {"type": "text", "text": corpus},                  # 稳定前缀 ~90k，自动缓存
        {"type": "text", "text": f"\n\nQuestion: {query}"},  # 变化后缀
    ]
    return _generate_ds(LC_SYSTEM_PROMPT, content)


# ============================================================
# 建索引（RAG 臂用；复用 week7 切分/合并/embedding/GT 映射）
# ============================================================
def build_index():
    with open(BODY_PATH) as f:
        text_lines = f.readlines()
    questions = json.load(open(ev.TESTSET_PATH))["questions"]

    triples = ev.chunk_with_line_mapping(text_lines, max_size=FACTORY["chunk_size"])
    triples = ev.merge_short_chunks(triples, min_size=FACTORY["min_size"],
                                    max_size=FACTORY["chunk_size"])
    chunks = [c[0] for c in triples]
    gt = ev.build_ground_truth(questions, triples)
    chunk_emb = ev.embed_texts(chunks, model=FACTORY["embed_model"],
                               dimensions=FACTORY["embed_dims"])
    print(f"索引: {len(chunks)} chunks, embedding {chunk_emb.shape}")
    return chunks, chunk_emb, gt, questions


# ============================================================
# 断点续跑:结果存 {config, records:{qid:rec}}，每题存一次
# ============================================================
def load_progress(path):
    if os.path.exists(path):
        d = json.load(open(path))
        return d.get("records", {})
    return {}


def save_progress(path, config, records):
    json.dump({"config": config, "records": records}, open(path, "w"),
              indent=2, ensure_ascii=False)


def judge_one(q, answer):
    """复用 week7 judge（Sonnet@OFOX），按题型分流"""
    if q["type"] == "unanswerable":
        return ev.judge_unanswerable(q["question"], q.get("answer_note", ""), answer)
    return ev.judge_answerable(q["question"], q["answer"], answer)


NULL_RETRIEVAL = {"p_at_k": None, "r_at_k": None, "mrr": None, "hit": None}


def run_rag_arm(path, arm_label):
    print(f"\n{'='*60}\nRAG 臂 [{arm_label}] —— 生成器=DeepSeek, 其余=OFOX\n{'='*60}")
    chunks, chunk_emb, gt, questions = build_index()
    config = {"arm": arm_label, "gen_model": GEN_MODEL, **FACTORY}
    records = load_progress(path)
    if records:
        print(f"断点续跑: 已有 {len(records)} 题，跳过")

    for i, q in enumerate(questions):
        qid = q["id"]
        if qid in records:
            continue

        # 检索（计时）
        t0 = time.time()
        wide = ev.retrieve(q["question"], chunk_emb, top_k=FACTORY["rerank_wide"],
                           embed_model=FACTORY["embed_model"], dimensions=FACTORY["embed_dims"])
        t_retrieve = time.time() - t0
        # rerank（Haiku@OFOX）
        hits = [{"index": idx, "sim": sim, "text": chunks[idx]} for idx, sim in wide]
        reranked, rer = ev.rerank(q["question"], hits)
        top_hits = reranked[:FACTORY["top_k"]]
        retrieved = [(h["index"], h["sim"]) for h in top_hits]
        retrieved_idx = [idx for idx, _ in retrieved]
        retrieved_chunks = [(chunks[idx], sim) for idx, sim in retrieved]

        # 检索指标
        rm = ev.calc_retrieval_metrics(retrieved_idx, gt.get(qid, []))
        # 生成（DeepSeek）
        gen = generate_rag(q["question"], retrieved_chunks)
        # 评分
        judge = judge_one(q, gen["answer"])

        records[qid] = {
            "id": qid, "type": q["type"], "difficulty": q["difficulty"],
            "question": q["question"], "reference_answer": q.get("answer"),
            "retrieved_indices": retrieved_idx, "relevant_indices": gt.get(qid, []),
            "retrieval_metrics": rm, "generated_answer": gen["answer"], "judge": judge,
            "gen_usage": gen["usage"], "ttft": gen["ttft"],
            "latency": {"retrieve": t_retrieve, "rerank": rer["time"],
                        "generate": gen["total_time"]},
            "rerank_tokens": {"input": rer["input_tokens"], "output": rer["output_tokens"]},
        }
        save_progress(path, config, records)
        c = judge.get("completeness", "—") if q["type"] != "unanswerable" else \
            f"refused={judge.get('refused')}"
        print(f"[{i+1}/55] {qid} ({q['type']}) Hit={rm['hit']} C={c} "
              f"in={gen['usage']['input_tokens']} ttft={gen['ttft']:.2f}s")
    print(f"\nRAG 臂 [{arm_label}] 完成 → {path}")


def run_lc_arm(path):
    print(f"\n{'='*60}\n长上下文臂 —— 全本 90k 塞前缀（隐式缓存）, 生成器=DeepSeek\n{'='*60}")
    with open(BODY_PATH) as f:
        corpus = f.read()
    questions = json.load(open(ev.TESTSET_PATH))["questions"]
    print(f"语料: {len(corpus)} 字符 (~{len(corpus)//4} token)")
    config = {"arm": "lc", "gen_model": GEN_MODEL, "corpus": "franklin_auto_body.txt"}
    records = load_progress(path)
    if records:
        print(f"断点续跑: 已有 {len(records)} 题，跳过")

    for i, q in enumerate(questions):
        qid = q["id"]
        if qid in records:
            continue
        gen = generate_lc(q["question"], corpus)
        judge = judge_one(q, gen["answer"])
        records[qid] = {
            "id": qid, "type": q["type"], "difficulty": q["difficulty"],
            "question": q["question"], "reference_answer": q.get("answer"),
            "retrieval_metrics": dict(NULL_RETRIEVAL),  # LC 无检索，占位让汇总不报错
            "generated_answer": gen["answer"], "judge": judge,
            "gen_usage": gen["usage"], "ttft": gen["ttft"],
            "latency": {"retrieve": 0, "rerank": 0, "generate": gen["total_time"]},
        }
        save_progress(path, config, records)
        u = gen["usage"]
        c = judge.get("completeness", "—") if q["type"] != "unanswerable" else \
            f"refused={judge.get('refused')}"
        print(f"[{i+1}/55] {qid} ({q['type']}) C={c} "
              f"in={u['input_tokens']} cache_read={u['cache_read']} ttft={gen['ttft']:.2f}s")
    print(f"\n长上下文臂 完成 → {path}")


# ============================================================
# 三维汇总
# ============================================================
def cost_of(records):
    """成本拆分:实际(带缓存) vs 假设无缓存，看缓存省了多少"""
    inp = sum(r["gen_usage"]["input_tokens"] for r in records)
    cr = sum(r["gen_usage"]["cache_read"] for r in records)
    out = sum(r["gen_usage"]["output_tokens"] for r in records)
    actual = (inp * PRICE["input_miss"] + cr * PRICE["input_hit"]
              + out * PRICE["output"]) / 1e6
    uncached = ((inp + cr) * PRICE["input_miss"] + out * PRICE["output"]) / 1e6
    return {"input_full": inp, "cache_read": cr, "output": out,
            "cost_actual": actual, "cost_uncached": uncached}


def latency_of(records):
    e2e = [r["latency"]["retrieve"] + r["latency"]["rerank"] + r["latency"]["generate"]
           for r in records]
    ttft = [r["ttft"] for r in records if r["ttft"] is not None]
    return {"ttft_median": float(np.median(ttft)), "ttft_mean": float(np.mean(ttft)),
            "e2e_median": float(np.median(e2e)), "e2e_mean": float(np.mean(e2e))}


def summarize():
    print(f"\n{'='*60}\n长上下文 vs RAG —— 三维对照\n{'='*60}")
    arms = {}
    for key in ["rag", "rag2", "lc"]:
        if not os.path.exists(RESULTS[key]):
            continue
        recs = list(load_progress(RESULTS[key]).values())
        if not recs:
            continue
        arms[key] = recs

    if "rag" not in arms or "lc" not in arms:
        print("还缺数据。先把 rag 和 lc 两臂都跑完。已有:", list(arms.keys()))
        return

    print("\n— 质量（Completeness 头条，按 sub-population 拆）—")
    print(f"{'类型':<14}{'RAG':>8}{'长上下文':>10}{'Δ(LC-RAG)':>12}")
    for qtype in ["factual", "multi_hop", "reasoning"]:
        def compl(recs):
            xs = [r["judge"]["completeness"] for r in recs
                  if r["type"] == qtype and "completeness" in r["judge"]]
            return np.mean(xs) if xs else float("nan")
        cr, cl = compl(arms["rag"]), compl(arms["lc"])
        print(f"{qtype:<14}{cr:>8.3f}{cl:>10.3f}{cl-cr:>+12.3f}")
    # 整体 Completeness
    def all_compl(recs):
        xs = [r["judge"]["completeness"] for r in recs if "completeness" in r["judge"]]
        return np.mean(xs) if xs else float("nan")
    print(f"{'整体':<14}{all_compl(arms['rag']):>8.3f}{all_compl(arms['lc']):>10.3f}"
          f"{all_compl(arms['lc'])-all_compl(arms['rag']):>+12.3f}")

    # unanswerable: 拒答率/幻觉率
    print("\n— 无答案题（拒答率↑好 / 幻觉率↓好）—")
    for key in ["rag", "lc"]:
        un = [r for r in arms[key] if r["type"] == "unanswerable"]
        if un:
            ref = np.mean([1 if r["judge"].get("refused") else 0 for r in un])
            hal = np.mean([1 if r["judge"].get("hallucinated") else 0 for r in un])
            print(f"  {key:<5} 拒答率={ref:.2f}  幻觉率={hal:.2f}  (n={len(un)})")

    # 噪音 floor（如果跑了 rag2）
    if "rag2" in arms:
        d = abs(all_compl(arms["rag"]) - all_compl(arms["rag2"]))
        print(f"\n— DeepSeek 噪音 floor: |rag - rag2| Completeness = {d:.3f} "
              f"（显著线应 > 此值）—")

    print("\n— 成本（生成器 token，USD/1M: "
          f"miss={PRICE['input_miss']} hit={PRICE['input_hit']} out={PRICE['output']}）—")
    for key in ["rag", "lc"]:
        c = cost_of(arms[key])
        save = (1 - c["cost_actual"]/c["cost_uncached"])*100 if c["cost_uncached"] else 0
        print(f"  {key:<5} 全价in={c['input_full']:>7,} cache_read={c['cache_read']:>8,} "
              f"out={c['output']:>6,} | 实际${c['cost_actual']:.4f} "
              f"无缓存${c['cost_uncached']:.4f} (缓存省{save:.0f}%)")
    rc, lc = cost_of(arms["rag"]), cost_of(arms["lc"])
    if rc["cost_actual"]:
        print(f"  → 长上下文/RAG 成本比(实际): {lc['cost_actual']/rc['cost_actual']:.1f}x")

    print("\n— 延迟（秒）—")
    for key in ["rag", "lc"]:
        l = latency_of(arms[key])
        print(f"  {key:<5} TTFT中位={l['ttft_median']:.2f} 端到端中位={l['e2e_median']:.2f}")

    print(f"\n— 参照: week7 RAG@Claude 出厂配置 Completeness=0.867（同 judge 可横比）—")
    print(f"  RAG@DeepSeek 整体 Completeness={all_compl(arms['rag']):.3f} "
          f"→ 换生成模型的迁移损益")


if __name__ == "__main__":
    if not DEEPSEEK_KEY:
        raise SystemExit("DEEPSEEK_API_KEY 未设置")
    cmd = sys.argv[1] if len(sys.argv) > 1 else "sum"
    if cmd == "rag":
        run_rag_arm(RESULTS["rag"], "rag")
    elif cmd == "rag2":
        run_rag_arm(RESULTS["rag2"], "rag2")
    elif cmd == "lc":
        run_lc_arm(RESULTS["lc"])
    elif cmd == "sum":
        summarize()
    else:
        print(f"未知命令: {cmd}（用 rag / rag2 / lc / sum）")
