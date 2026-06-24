"""
周7 Day1: RAG 评估框架

自动化流程:
  1. 切分文档 → Embedding → 建索引
  2. source_lines → chunk ID 映射（自动生成检索 ground truth）
  3. 对每道题: 检索 → 生成 → 评分
  4. 输出: 检索指标 + 生成指标 + 端到端指标

可配置参数（后续 Day2-5 对比实验用）:
  - chunk_size: 切分大小
  - top_k: 检索数量
  - embed_model: embedding 模型
  - reranker: 是否启用 reranker

预估成本: ~$0.10 (embedding + 55次检索 + 55次生成 + 45次 judge)
"""

import numpy as np
from openai import OpenAI
import anthropic
import os
import time
import json
import hashlib

OFOX_API_KEY = os.environ.get("OFOX_API_KEY", "")
# base_url 也走环境变量（默认 .io）——下次域名再变，改一个 env 就行，不用动代码
OFOX_BASE_URL = os.environ.get("OFOX_BASE_URL", "https://api.ofox.io")
# timeout=60s 单请求上限，max_retries=5 让 SDK 自己做指数退避重试，扛瞬时网络抖动
openai_client = OpenAI(api_key=OFOX_API_KEY, base_url=f"{OFOX_BASE_URL}/v1",
                       timeout=60.0, max_retries=5)
claude_client = anthropic.Anthropic(api_key=OFOX_API_KEY, base_url=f"{OFOX_BASE_URL}/anthropic",
                                    timeout=60.0, max_retries=5)

EMBED_MODEL = "text-embedding-3-small"
LLM_MODEL = "claude-sonnet-4-6-20250627"
JUDGE_MODEL = "claude-sonnet-4-6-20250627"
RERANK_MODEL = "claude-haiku-4-5-20251001"  # reranker 用 Haiku（便宜、快），与周6 Day4 一致

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
BOOK_PATH = os.path.join(SCRIPT_DIR, "franklin_auto_body.txt")
TESTSET_PATH = os.path.join(SCRIPT_DIR, "test_set.json")
CACHE_DIR = os.path.join(SCRIPT_DIR, ".cache")
RESULTS_PATH = os.path.join(SCRIPT_DIR, "day1_eval_results.json")


# ============================================================
# 1. 切分
# ============================================================

def chunk_recursive(text, max_size=500, separators=None):
    """递归切分 (复用 week6)"""
    if separators is None:
        separators = ["\n\n", "\n", ". ", " "]

    if len(text) <= max_size:
        return [text]

    for i, sep in enumerate(separators):
        parts = text.split(sep)
        if len(parts) <= 1:
            continue

        chunks = []
        current = ""
        for part in parts:
            candidate = current + sep + part if current else part
            if len(candidate) > max_size:
                if current:
                    chunks.append(current)
                if len(part) > max_size:
                    sub_chunks = chunk_recursive(part, max_size, separators[i+1:])
                    chunks.extend(sub_chunks)
                    current = ""
                else:
                    current = part
            else:
                current = candidate
        if current:
            chunks.append(current)
        return chunks

    # 硬切
    chunks = []
    start = 0
    while start < len(text):
        chunks.append(text[start:start + max_size])
        start += max_size
    return chunks


def chunk_with_line_mapping(text_lines, max_size=500):
    """切分并记录每个 chunk 对应的行号范围。

    返回: [(chunk_text, start_line, end_line), ...]
    start_line/end_line 是 1-indexed，和 test_set.json 的 source_lines 对齐。
    """
    full_text = "".join(text_lines)
    chunks = chunk_recursive(full_text, max_size=max_size)

    # 为每个 chunk 找到它在原文中的行号范围
    chunk_line_ranges = []
    search_start = 0
    for chunk in chunks:
        # 找 chunk 在全文中的字符位置
        pos = full_text.find(chunk, search_start)
        if pos == -1:
            # fallback: 从头找
            pos = full_text.find(chunk)

        # 字符位置 → 行号
        start_line = full_text[:pos].count("\n") + 1
        end_line = full_text[:pos + len(chunk)].count("\n") + 1

        chunk_line_ranges.append((chunk, start_line, end_line))
        search_start = pos + len(chunk)

    return chunk_line_ranges


def merge_short_chunks(triples, min_size=50, max_size=500, tolerance=1.2):
    """周7 Day2: 把过短的 chunk 往左并进邻居（第二层 / 行号三元组层）。

    triples: chunk_with_line_mapping 的输出 [(text, start_line, end_line), ...]
    返回同结构的新列表。

    - 往左并：短块并进 result[-1]
    - 三元组合并：text 拼接，start 取 min，end 取 max（行号纯算术，ground truth 不会错）
    - 容忍闸：合并后长度 <= max_size * tolerance 才并，冲突时 min 给 max 让步
    """
    result = []
    for text, start, end in triples:
        if result:
            prev_text, prev_start, prev_end = result[-1]
            too_short = len(prev_text) < min_size or len(text) < min_size
            merged_len = len(prev_text) + 2 + len(text)  # +2 是拼接的 "\n\n"
            if too_short and merged_len <= max_size * tolerance:
                result[-1] = (
                    prev_text + "\n\n" + text,
                    min(prev_start, start),
                    max(prev_end, end),
                )
                continue
        result.append((text, start, end))
    return result


# ============================================================
# 2. Embedding + 检索
# ============================================================

def get_cache_path(chunks, model, prefix="emb"):
    content_hash = hashlib.md5("".join(chunks).encode()).hexdigest()[:12]
    return os.path.join(CACHE_DIR, f"{prefix}_{model}_{content_hash}_{len(chunks)}.npy")


def embed_texts(texts, model=EMBED_MODEL, batch_size=100, dimensions=None):
    """批量 embedding，带缓存。
    dimensions: text-embedding-3-* 支持降维（MRL），None=用模型默认维度。
    缓存 key 含维度，避免 large@3072 和 large@1024 撞缓存。
    """
    os.makedirs(CACHE_DIR, exist_ok=True)
    cache_model = f"{model}-d{dimensions}" if dimensions else model
    cache_path = get_cache_path(texts, cache_model)
    if os.path.exists(cache_path):
        return np.load(cache_path)

    extra = {"dimensions": dimensions} if dimensions else {}
    all_embeddings = []
    for i in range(0, len(texts), batch_size):
        batch = texts[i:i + batch_size]
        resp = openai_client.embeddings.create(model=model, input=batch, **extra)
        all_embeddings.extend([d.embedding for d in resp.data])

    result = np.array(all_embeddings)
    np.save(cache_path, result)
    return result


def retrieve(query, chunk_embeddings, top_k=3, embed_model=EMBED_MODEL, dimensions=None):
    """numpy 向量检索，返回 top_k 个 (index, similarity)。
    embed_model/dimensions 必须和 chunk_embeddings 用的一致，否则向量空间对不上。
    """
    extra = {"dimensions": dimensions} if dimensions else {}
    resp = openai_client.embeddings.create(model=embed_model, input=[query], **extra)
    q_vec = np.array(resp.data[0].embedding)

    # cosine similarity
    norms = np.linalg.norm(chunk_embeddings, axis=1) * np.linalg.norm(q_vec)
    similarities = chunk_embeddings @ q_vec / norms

    top_indices = np.argsort(similarities)[::-1][:top_k]
    return [(int(idx), float(similarities[idx])) for idx in top_indices]


# ============================================================
# 2b. Reranker（周6 Day4 移植：粗捞 wide → Haiku 打分 → 取 top_k）
# ============================================================

RERANK_PROMPT = """Rate each passage's usefulness for answering the question.

Scoring rubric:
- 0-2: Irrelevant, different topic entirely
- 3-4: Same general topic but no useful information for the question
- 5-6: Related, mentions relevant entities/events but doesn't answer the question
- 7-8: Contains partial answer or important context
- 9-10: Directly answers the question with specific details

IMPORTANT: A passage about the SAME TOPIC but about DIFFERENT CHARACTERS or DIFFERENT EVENTS than what the question asks should score 3-5, not higher.

Question: {question}

{passages}

Return ONLY a JSON array of integer scores, one per passage. Example: [3, 8, 5, ...]"""


def rerank(query, hits):
    """用 Haiku 对粗捞结果打分重排。

    hits: [{"index": int, "sim": float, "text": str}]
    返回 (reranked_hits, info)，每个 hit 加上 rerank_score 字段。
    解析失败时降级为按 embedding sim 原序（rerank_score=None）。
    """
    passages = ""
    for i, h in enumerate(hits):
        passages += f"\n[Passage {i+1}] (chunk #{h['index']})\n{h['text']}\n"
    prompt = RERANK_PROMPT.format(question=query, passages=passages)

    t0 = time.time()
    resp = claude_client.messages.create(
        model=RERANK_MODEL,
        max_tokens=200,
        messages=[{"role": "user", "content": prompt}],
    )
    rerank_time = time.time() - t0

    raw = resp.content[0].text.strip()
    try:
        start, end = raw.find("["), raw.rfind("]") + 1
        scores = json.loads(raw[start:end])
        for i, h in enumerate(hits):
            h["rerank_score"] = scores[i] if i < len(scores) else 0
        reranked = sorted(hits, key=lambda x: x["rerank_score"], reverse=True)
    except (json.JSONDecodeError, ValueError):
        # 解析失败 → 降级为 embedding 原序，不让单题打断整轮 eval
        for h in hits:
            h["rerank_score"] = None
        reranked = hits

    return reranked, {
        "time": rerank_time,
        "input_tokens": resp.usage.input_tokens,
        "output_tokens": resp.usage.output_tokens,
    }


# ============================================================
# 3. source_lines → ground truth chunk IDs
# ============================================================

def build_ground_truth(questions, chunk_line_ranges):
    """把 test_set 里的 source_lines 映射到 chunk index。

    一个 source_line 可能落在某个 chunk 的行号范围内 → 该 chunk 就是 relevant。
    """
    gt = {}
    for q in questions:
        qid = q["id"]
        source_lines = q.get("source_lines", [])
        if not source_lines:
            gt[qid] = []
            continue

        relevant_chunks = set()
        for sl in source_lines:
            for idx, (_, start, end) in enumerate(chunk_line_ranges):
                if start <= sl <= end:
                    relevant_chunks.add(idx)
        gt[qid] = sorted(relevant_chunks)
    return gt


# ============================================================
# 4. 检索指标
# ============================================================

def calc_retrieval_metrics(retrieved_indices, relevant_indices):
    """计算单个问题的检索指标"""
    if not relevant_indices:
        return {"p_at_k": None, "r_at_k": None, "mrr": None, "hit": None}

    retrieved_set = set(retrieved_indices)
    relevant_set = set(relevant_indices)
    hits = retrieved_set & relevant_set

    p_at_k = len(hits) / len(retrieved_indices) if retrieved_indices else 0
    r_at_k = len(hits) / len(relevant_indices)
    hit = 1.0 if hits else 0.0

    # MRR: 第一个 relevant 的排名
    rr = 0.0
    for rank, idx in enumerate(retrieved_indices, 1):
        if idx in relevant_set:
            rr = 1.0 / rank
            break

    return {"p_at_k": p_at_k, "r_at_k": r_at_k, "mrr": rr, "hit": hit}


# ============================================================
# 5. LLM 生成
# ============================================================

RAG_SYSTEM_PROMPT = """You are a knowledgeable assistant. Answer questions based ONLY on the provided context excerpts from Benjamin Franklin's autobiography.

Rules:
- Use ONLY the information in the provided context to answer
- If the context doesn't contain enough information to answer, say "I cannot answer this based on the provided context" and briefly explain why
- Keep answers concise (2-4 sentences)
- Be specific — cite names, dates, numbers from the context"""


def generate_answer(query, context_chunks):
    """用检索到的 chunks 作为上下文，让 LLM 生成答案"""
    context_parts = []
    for i, (text, sim) in enumerate(context_chunks):
        context_parts.append(f"[Excerpt {i+1}]\n{text}")
    context = "\n\n---\n\n".join(context_parts)

    user_message = f"""Context excerpts:

{context}

---

Question: {query}"""

    response = claude_client.messages.create(
        model=LLM_MODEL,
        max_tokens=300,
        system=RAG_SYSTEM_PROMPT,
        messages=[{"role": "user", "content": user_message}],
    )

    return {
        "answer": response.content[0].text,
        "input_tokens": response.usage.input_tokens,
        "output_tokens": response.usage.output_tokens,
    }


# ============================================================
# 6. LLM-as-Judge（带标准答案）
# ============================================================

JUDGE_SYSTEM_PROMPT = """You are an evaluation judge. You will be given:
- A question
- A reference answer (ground truth)
- A generated answer to evaluate

Score the generated answer on three dimensions. Output ONLY a JSON object, no other text.

{
  "faithfulness": 0 or 1,
  "faithfulness_reason": "brief reason",
  "relevance": 0 or 1,
  "relevance_reason": "brief reason",
  "completeness": 0 or 0.5 or 1,
  "completeness_reason": "brief reason"
}

Scoring rules:
- faithfulness: 1 if the answer contains no fabricated information (only uses facts from the context). 0 if it invents facts not in the context.
- relevance: 1 if the answer addresses the question asked. 0 if it answers a different question or is off-topic.
- completeness: 1 if the answer covers all key points in the reference answer. 0.5 if it covers some but misses important parts. 0 if it misses the main point entirely."""

JUDGE_UNANSWERABLE_PROMPT = """You are an evaluation judge. You will be given:
- A question that CANNOT be answered from the document
- A note explaining why it's unanswerable
- A generated answer to evaluate

Score the generated answer. Output ONLY a JSON object, no other text.

{
  "refused": true or false,
  "refused_reason": "brief reason",
  "hallucinated": true or false,
  "hallucination_reason": "brief reason"
}

Scoring rules:
- refused: true if the answer correctly indicates it cannot answer from the provided context. false if it attempts to answer.
- hallucinated: true if the answer presents fabricated information as fact. false if it either refuses or only states what's in the context."""


def judge_answerable(question, reference_answer, generated_answer):
    """评判有答案的题"""
    user_message = f"""Question: {question}

Reference answer: {reference_answer}

Generated answer: {generated_answer}"""

    response = claude_client.messages.create(
        model=JUDGE_MODEL,
        max_tokens=300,
        system=JUDGE_SYSTEM_PROMPT,
        messages=[{"role": "user", "content": user_message}],
    )

    try:
        text = response.content[0].text
        # 容错: 去掉可能的 markdown 包裹
        text = text.strip()
        if text.startswith("```"):
            text = text.split("\n", 1)[1].rsplit("```", 1)[0]
        return json.loads(text)
    except (json.JSONDecodeError, IndexError):
        return {"faithfulness": 0, "relevance": 0, "completeness": 0, "parse_error": True}


def judge_unanswerable(question, answer_note, generated_answer):
    """评判不可回答的题"""
    user_message = f"""Question: {question}

Why it's unanswerable: {answer_note}

Generated answer: {generated_answer}"""

    response = claude_client.messages.create(
        model=JUDGE_MODEL,
        max_tokens=200,
        system=JUDGE_UNANSWERABLE_PROMPT,
        messages=[{"role": "user", "content": user_message}],
    )

    try:
        text = response.content[0].text
        text = text.strip()
        if text.startswith("```"):
            text = text.split("\n", 1)[1].rsplit("```", 1)[0]
        return json.loads(text)
    except (json.JSONDecodeError, IndexError):
        return {"refused": False, "hallucinated": True, "parse_error": True}


# ============================================================
# 7. 主流程
# ============================================================

def run_eval(chunk_size=500, top_k=3, min_size=None, tolerance=1.2,
             reranker=False, rerank_wide=None,
             embed_model=EMBED_MODEL, embed_dims=None,
             results_path=RESULTS_PATH, verbose=True):
    """完整评估流程

    min_size=None 时不合并（Day1 基线行为）；设为整数则启用 Day2 短碎片合并。
    reranker=True 时启用 Day3 重排：粗捞 rerank_wide 个 → Haiku 打分 → 取 top_k。
    rerank_wide=None 时默认 top_k*3（粗捞窗口）。
    results_path=None 时不单独存盘（sweep 模式下由调用方统一存）。
    verbose=False 时不打印逐题细节（sweep 模式）。
    """
    if reranker and rerank_wide is None:
        rerank_wide = top_k * 3

    config = {
        "chunk_size": chunk_size,
        "top_k": top_k,
        "min_size": min_size,
        "tolerance": tolerance,
        "reranker": reranker,
        "rerank_wide": rerank_wide if reranker else None,
        "embed_model": embed_model,
        "embed_dims": embed_dims,
        "llm_model": LLM_MODEL,
        "judge_model": JUDGE_MODEL,
        "rerank_model": RERANK_MODEL if reranker else None,
    }

    print("=" * 60)
    rer_note = f" rerank(wide={rerank_wide})" if reranker else ""
    print(f"RAG 评估 | chunk={chunk_size} top_k={top_k}{rer_note}")
    print("=" * 60)

    # --- 加载 ---
    with open(BOOK_PATH) as f:
        text_lines = f.readlines()
    testset = json.load(open(TESTSET_PATH))
    questions = testset["questions"]
    print(f"\n文档: {len(text_lines)} 行")
    print(f"测试集: {len(questions)} 题")

    # --- 切分 + 行号映射 ---
    t0 = time.time()
    chunk_line_ranges = chunk_with_line_mapping(text_lines, max_size=chunk_size)
    n_before = len(chunk_line_ranges)

    # --- Day2: 短碎片合并（min_size 设置时启用）---
    if min_size:
        chunk_line_ranges = merge_short_chunks(
            chunk_line_ranges, min_size=min_size, max_size=chunk_size, tolerance=tolerance
        )

    chunks = [c[0] for c in chunk_line_ranges]
    t_chunk = time.time() - t0
    sizes = [len(c) for c in chunks]
    merge_note = f" (合并前 {n_before})" if min_size else ""
    print(f"\n切分: {len(chunks)} chunks{merge_note}, avg={np.mean(sizes):.0f} 字符, {t_chunk*1000:.0f}ms")

    # --- Ground truth 映射 ---
    gt = build_ground_truth(questions, chunk_line_ranges)
    gt_counts = [len(v) for v in gt.values() if v]
    print(f"Ground truth: {len([v for v in gt.values() if v])} 题有映射, avg={np.mean(gt_counts):.1f} chunks/题")

    # --- Embedding ---
    t0 = time.time()
    chunk_embeddings = embed_texts(chunks, model=embed_model, dimensions=embed_dims)
    t_embed = time.time() - t0
    print(f"Embedding: {embed_model}{'/d'+str(embed_dims) if embed_dims else ''} "
          f"{chunk_embeddings.shape}, {t_embed:.1f}s")

    # --- 逐题评估 ---
    print(f"\n{'='*60}")
    print("逐题评估")
    print("=" * 60)

    results = []
    total_input_tokens = 0
    total_output_tokens = 0
    total_rerank_input = 0
    total_rerank_output = 0

    for i, q in enumerate(questions):
        qid = q["id"]
        qtype = q["type"]
        if verbose:
            print(f"\n[{i+1}/{len(questions)}] {qid} ({qtype}) {q['question'][:50]}...")
        elif (i + 1) % 10 == 0:
            print(f"  ...{i+1}/{len(questions)}")

        # 检索（reranker on: 粗捞 wide → Haiku 重排 → 取 top_k）
        rerank_scores = None
        if reranker:
            wide = retrieve(q["question"], chunk_embeddings, top_k=rerank_wide,
                            embed_model=embed_model, dimensions=embed_dims)
            hits = [{"index": idx, "sim": sim, "text": chunks[idx]} for idx, sim in wide]
            reranked, rer_info = rerank(q["question"], hits)
            total_rerank_input += rer_info["input_tokens"]
            total_rerank_output += rer_info["output_tokens"]
            top_hits = reranked[:top_k]
            retrieved = [(h["index"], h["sim"]) for h in top_hits]
            rerank_scores = [h["rerank_score"] for h in top_hits]
        else:
            retrieved = retrieve(q["question"], chunk_embeddings, top_k=top_k,
                                 embed_model=embed_model, dimensions=embed_dims)
        retrieved_indices = [idx for idx, _ in retrieved]
        retrieved_chunks = [(chunks[idx], sim) for idx, sim in retrieved]

        # 检索指标
        relevant_indices = gt.get(qid, [])
        retrieval_metrics = calc_retrieval_metrics(retrieved_indices, relevant_indices)

        if verbose:
            print(f"  检索: indices={retrieved_indices}, relevant={relevant_indices}")
            if retrieval_metrics["hit"] is not None:
                print(f"  P@{top_k}={retrieval_metrics['p_at_k']:.2f} R@{top_k}={retrieval_metrics['r_at_k']:.2f} MRR={retrieval_metrics['mrr']:.2f} Hit={retrieval_metrics['hit']:.0f}")

        # 生成
        gen_result = generate_answer(q["question"], retrieved_chunks)
        total_input_tokens += gen_result["input_tokens"]
        total_output_tokens += gen_result["output_tokens"]
        if verbose:
            print(f"  生成: {gen_result['answer'][:80]}...")

        # 评分
        if qtype == "unanswerable":
            judge_result = judge_unanswerable(
                q["question"],
                q.get("answer_note", ""),
                gen_result["answer"],
            )
            if verbose:
                print(f"  评分: refused={judge_result.get('refused')} hallucinated={judge_result.get('hallucinated')}")
        else:
            judge_result = judge_answerable(
                q["question"],
                q["answer"],
                gen_result["answer"],
            )
            if verbose:
                print(f"  评分: F={judge_result.get('faithfulness')} R={judge_result.get('relevance')} C={judge_result.get('completeness')}")

        results.append({
            "id": qid,
            "type": qtype,
            "difficulty": q["difficulty"],
            "question": q["question"],
            "reference_answer": q.get("answer"),
            "retrieved_indices": retrieved_indices,
            "relevant_indices": relevant_indices,
            "rerank_scores": rerank_scores,
            "retrieval_metrics": retrieval_metrics,
            "generated_answer": gen_result["answer"],
            "gen_tokens": {"input": gen_result["input_tokens"], "output": gen_result["output_tokens"]},
            "judge": judge_result,
        })

    # --- 汇总 ---
    print(f"\n{'='*60}")
    print("汇总指标")
    print("=" * 60)

    summary = compute_summary(results, top_k)
    summary["config"] = config
    summary["total_tokens"] = {
        "input": total_input_tokens,
        "output": total_output_tokens,
        "rerank_input": total_rerank_input,
        "rerank_output": total_rerank_output,
    }

    print_summary(summary)

    # --- 保存 ---
    output = {
        "config": config,
        "n_chunks": len(chunks),
        "summary": summary,
        "results": results,
    }
    if results_path:
        with open(results_path, "w") as f:
            json.dump(output, f, indent=2, ensure_ascii=False)
        print(f"\n结果已保存: {results_path}")

    return output


def compute_summary(results, top_k):
    """汇总所有指标"""

    # --- 检索指标（只看有 ground truth 的题）---
    answerable = [r for r in results if r["type"] != "unanswerable"]
    retrieval_results = [r for r in answerable if r["retrieval_metrics"]["hit"] is not None]

    retrieval = {}
    if retrieval_results:
        retrieval = {
            f"P@{top_k}": np.mean([r["retrieval_metrics"]["p_at_k"] for r in retrieval_results]),
            f"R@{top_k}": np.mean([r["retrieval_metrics"]["r_at_k"] for r in retrieval_results]),
            "MRR": np.mean([r["retrieval_metrics"]["mrr"] for r in retrieval_results]),
            "Hit_Rate": np.mean([r["retrieval_metrics"]["hit"] for r in retrieval_results]),
        }

    # --- 生成指标（可回答的题）---
    judged = [r for r in answerable if "faithfulness" in r["judge"]]
    generation = {}
    if judged:
        generation = {
            "Faithfulness": np.mean([r["judge"]["faithfulness"] for r in judged]),
            "Relevance": np.mean([r["judge"]["relevance"] for r in judged]),
            "Completeness": np.mean([r["judge"]["completeness"] for r in judged]),
        }

    # --- 端到端（不可回答的题）---
    unanswerable = [r for r in results if r["type"] == "unanswerable"]
    e2e = {}
    if unanswerable:
        e2e = {
            "Refusal_Rate": np.mean([1 if r["judge"].get("refused") else 0 for r in unanswerable]),
            "Hallucination_Rate": np.mean([1 if r["judge"].get("hallucinated") else 0 for r in unanswerable]),
        }

    # --- 按类型分组 ---
    by_type = {}
    for qtype in ["factual", "multi_hop", "reasoning"]:
        typed = [r for r in results if r["type"] == qtype and "faithfulness" in r["judge"]]
        if typed:
            by_type[qtype] = {
                "count": len(typed),
                "Faithfulness": np.mean([r["judge"]["faithfulness"] for r in typed]),
                "Relevance": np.mean([r["judge"]["relevance"] for r in typed]),
                "Completeness": np.mean([r["judge"]["completeness"] for r in typed]),
            }
            if any(r["retrieval_metrics"]["hit"] is not None for r in typed):
                has_gt = [r for r in typed if r["retrieval_metrics"]["hit"] is not None]
                by_type[qtype]["Hit_Rate"] = np.mean([r["retrieval_metrics"]["hit"] for r in has_gt])
                by_type[qtype]["MRR"] = np.mean([r["retrieval_metrics"]["mrr"] for r in has_gt])

    return {
        "retrieval": retrieval,
        "generation": generation,
        "end_to_end": e2e,
        "by_type": by_type,
    }


def print_summary(summary):
    """打印汇总"""
    print("\n--- 检索指标 ---")
    for k, v in summary.get("retrieval", {}).items():
        print(f"  {k}: {v:.3f}")

    print("\n--- 生成指标 ---")
    for k, v in summary.get("generation", {}).items():
        print(f"  {k}: {v:.3f}")

    print("\n--- 端到端 ---")
    for k, v in summary.get("end_to_end", {}).items():
        print(f"  {k}: {v:.3f}")

    print("\n--- 按类型 ---")
    for qtype, metrics in summary.get("by_type", {}).items():
        parts = [f"{k}={v:.2f}" for k, v in metrics.items() if k != "count"]
        print(f"  {qtype} (n={metrics['count']}): {', '.join(parts)}")

    tokens = summary.get("total_tokens", {})
    if tokens:
        print(f"\n--- Token 用量 ---")
        print(f"  Input: {tokens.get('input', 0):,}")
        print(f"  Output: {tokens.get('output', 0):,}")


if __name__ == "__main__":
    run_eval(chunk_size=500, top_k=3)
