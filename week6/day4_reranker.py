"""
周6 Day4 实验1+2: LLM Reranker

Day3 发现: Embedding 按话题匹配, "Prince Andrei 参军" 检索到 "Berg 参军",
sim 高但答不了。Reranker 的目标是修正这种排序错误。

方案: retrieve wide, rerank narrow
1. Embedding 粗捞 top_k=10
2. Haiku 对 10 个 chunk 打分 (0-10), 区分 "同话题" vs "能回答"
3. 按 Haiku 分数重排, 取 top 3
4. Sonnet 生成答案

对比:
A. Embedding-only: top_k=3 直接生成 (Day3 baseline)
B. Embedding + Rerank: top_k=10 → Haiku 重排 → top 3 → 生成

预估成本: ~$0.08 (10 次 Haiku rerank + 20 次 Sonnet 生成)
"""
import numpy as np
from openai import OpenAI
import anthropic
import chromadb
import os
import time
import json
import hashlib

OFOX_API_KEY = os.environ.get("OFOX_API_KEY", "")
openai_client = OpenAI(api_key=OFOX_API_KEY, base_url="https://api.ofox.io/v1")
claude_client = anthropic.Anthropic(api_key=OFOX_API_KEY, base_url="https://api.ofox.io/anthropic")

EMBED_MODEL = "text-embedding-3-small"
RERANK_MODEL = "claude-haiku-4-5-20251001"
GEN_MODEL = "claude-sonnet-4-6-20250627"

WEEK5_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "week5")
BOOK_PATH = os.path.join(WEEK5_DIR, "book_50k.txt")
CHROMA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".chroma_rag")
CACHE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".cache")

QUESTIONS = [
    "What is Anna Pavlovna's opinion about Napoleon?",
    "Who is Prince Vasili and what does he want?",
    "How does Pierre behave at Anna Pavlovna's soirée?",
    "What is the relationship between Princess Marya and her father?",
    "How does Tolstoy portray high society's hypocrisy in the opening chapters?",
    "What different attitudes toward war are expressed by the characters?",
    "Describe the scene where the old Count Bezukhov is dying",
    "What motivates Prince Andrei to join the army?",
    "What happens at the Battle of Borodino?",
    "Napoleon",
]


# ============================================================
# 复用 Day3 组件
# ============================================================

def chunk_recursive(text, max_size=500, separators=None):
    if separators is None:
        separators = ["\nCHAPTER ", "\n\n", "\n", ". ", " "]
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
    chunks = []
    start = 0
    while start < len(text):
        chunks.append(text[start:start + max_size])
        start += max_size
    return chunks


def get_cache_path(chunks, model):
    content_hash = hashlib.md5("".join(chunks).encode()).hexdigest()[:12]
    return os.path.join(CACHE_DIR, f"emb_{model}_{content_hash}_{len(chunks)}.npy")


def embed_texts(texts, model=EMBED_MODEL, batch_size=100, use_cache=True):
    if use_cache:
        os.makedirs(CACHE_DIR, exist_ok=True)
        cache_path = get_cache_path(texts, model)
        if os.path.exists(cache_path):
            return np.load(cache_path)
    all_embeddings = []
    for i in range(0, len(texts), batch_size):
        batch = texts[i:i + batch_size]
        resp = openai_client.embeddings.create(model=model, input=batch)
        all_embeddings.extend([d.embedding for d in resp.data])
    result = np.array(all_embeddings)
    if use_cache:
        os.makedirs(CACHE_DIR, exist_ok=True)
        np.save(get_cache_path(texts, model), result)
    return result


def embed_query(text):
    resp = openai_client.embeddings.create(model=EMBED_MODEL, input=[text])
    return resp.data[0].embedding


def build_index(chunks):
    chroma_client = chromadb.PersistentClient(path=CHROMA_DIR)
    try:
        collection = chroma_client.get_collection("rag_pipeline")
        if collection.count() == len(chunks):
            return collection
        else:
            chroma_client.delete_collection("rag_pipeline")
    except Exception:
        pass
    collection = chroma_client.get_or_create_collection(
        name="rag_pipeline", metadata={"hnsw:space": "cosine"},
    )
    embeddings = embed_texts(chunks)
    ids = [f"chunk_{i}" for i in range(len(chunks))]
    metadatas = [{"index": i, "length": len(c)} for i, c in enumerate(chunks)]
    collection.add(ids=ids, embeddings=embeddings.tolist(), documents=chunks, metadatas=metadatas)
    return collection


def retrieve(collection, query, top_k=10):
    q_vec = embed_query(query)
    results = collection.query(
        query_embeddings=[q_vec], n_results=top_k,
        include=["documents", "distances", "metadatas"],
    )
    hits = []
    for i in range(len(results["documents"][0])):
        hits.append({
            "text": results["documents"][0][i],
            "similarity": 1 - results["distances"][0][i],
            "index": results["metadatas"][0][i]["index"],
        })
    return hits


# ============================================================
# Reranker: 用 Haiku 给 chunk 打分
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
    """用 Haiku 对检索结果打分重排"""
    # 构建 passages 文本
    passages = ""
    for i, h in enumerate(hits):
        passages += f"\n[Passage {i+1}] (chunk #{h['index']})\n{h['text']}\n"

    prompt = RERANK_PROMPT.format(question=query, passages=passages)

    t0 = time.time()
    response = claude_client.messages.create(
        model=RERANK_MODEL,
        max_tokens=200,
        messages=[{"role": "user", "content": prompt}],
    )
    rerank_time = time.time() - t0

    # 解析分数
    raw = response.content[0].text.strip()
    # 提取 JSON 数组 (处理可能的多余文本)
    start = raw.find("[")
    end = raw.rfind("]") + 1
    scores = json.loads(raw[start:end])

    # 给每个 hit 加上 rerank 分数
    for i, h in enumerate(hits):
        h["rerank_score"] = scores[i] if i < len(scores) else 0

    # 按 rerank 分数降序排列
    reranked = sorted(hits, key=lambda x: x["rerank_score"], reverse=True)

    return reranked, {
        "time": rerank_time,
        "input_tokens": response.usage.input_tokens,
        "output_tokens": response.usage.output_tokens,
        "scores": scores,
    }


# ============================================================
# 生成
# ============================================================

RAG_SYSTEM_PROMPT = """You are a literary analysis assistant. Answer questions based ONLY on the provided context excerpts.

Rules:
- Use ONLY the information in the provided context to answer
- If the context doesn't contain enough information, say "Based on the provided excerpts, I cannot fully answer this question" and explain what's missing
- Keep answers concise (3-5 sentences)
- Reference specific details from the context to support your answer"""


def generate_answer(query, chunks):
    context_parts = []
    for i, chunk in enumerate(chunks):
        context_parts.append(f"[Excerpt {i+1}]\n{chunk['text']}")
    context = "\n\n---\n\n".join(context_parts)

    user_message = f"""Context excerpts from the book:

{context}

---

Question: {query}"""

    response = claude_client.messages.create(
        model=GEN_MODEL, max_tokens=500, system=RAG_SYSTEM_PROMPT,
        messages=[{"role": "user", "content": user_message}],
    )
    return {
        "answer": response.content[0].text,
        "input_tokens": response.usage.input_tokens,
        "output_tokens": response.usage.output_tokens,
    }


# ============================================================
# 实验1: Embedding vs Reranker 排序对比
# ============================================================

def experiment1_ranking_compare(collection):
    """对比 Embedding 排序 vs Reranker 排序"""
    print("=" * 70)
    print("实验1: Embedding 排序 vs Reranker 排序")
    print("=" * 70)

    total_rerank_tokens = 0

    for qi, q in enumerate(QUESTIONS):
        # Embedding 检索 top_k=10
        hits = retrieve(collection, q, top_k=10)

        # Rerank
        reranked, rerank_info = rerank(q, hits)
        total_rerank_tokens += rerank_info["input_tokens"] + rerank_info["output_tokens"]

        print(f"\nQ{qi+1}: \"{q}\"")
        print(f"  Rerank 耗时: {rerank_info['time']:.1f}s")

        # 对比: 显示 Embedding 排序 vs Reranker 排序
        print(f"  {'Rank':>4} {'Emb排序':>40} {'Rerank排序':>40}")
        print(f"  {'─' * 84}")

        for rank in range(min(5, len(hits))):
            # Embedding 排序的第 rank 个
            emb_hit = hits[rank]
            emb_preview = emb_hit["text"][:30].replace("\n", " ")
            emb_info = f"idx={emb_hit['index']:>3} sim={emb_hit['similarity']:.3f} \"{emb_preview}\""

            # Reranker 排序的第 rank 个
            rer_hit = reranked[rank]
            rer_preview = rer_hit["text"][:30].replace("\n", " ")
            rer_info = f"idx={rer_hit['index']:>3} score={rer_hit['rerank_score']:>2} \"{rer_preview}\""

            # 标记排序变化
            changed = "  " if emb_hit["index"] == rer_hit["index"] else "!!"
            print(f"  {rank+1:>3}. {emb_info:<40} {changed} {rer_info:<40}")

        # 排序变化统计
        emb_top3_idx = set(h["index"] for h in hits[:3])
        rer_top3_idx = set(h["index"] for h in reranked[:3])
        overlap = len(emb_top3_idx & rer_top3_idx)
        print(f"  top-3 重合: {overlap}/3")

    print(f"\n  Rerank 总 tokens: {total_rerank_tokens}")
    rerank_cost = total_rerank_tokens * 1 / 1_000_000  # Haiku ~$1/M
    print(f"  Rerank 总成本: ${rerank_cost:.4f}")


# ============================================================
# 实验2: 端到端对比 (Embedding-only vs Embedding+Rerank)
# ============================================================

def experiment2_e2e_compare(collection):
    """端到端对比: 加 Reranker 后答案质量和成本变化"""
    print(f"\n{'=' * 70}")
    print("实验2: 端到端对比")
    print("=" * 70)

    results_a = []  # Embedding-only
    results_b = []  # Embedding + Rerank

    total_cost_a = 0
    total_cost_b = 0

    for qi, q in enumerate(QUESTIONS):
        print(f"\nQ{qi+1}: \"{q}\"")

        # === 方案 A: Embedding top_k=3 直接生成 ===
        hits_a = retrieve(collection, q, top_k=3)
        resp_a = generate_answer(q, hits_a)

        cost_a = resp_a["input_tokens"] * 3 / 1e6 + resp_a["output_tokens"] * 15 / 1e6
        total_cost_a += cost_a

        # === 方案 B: Embedding top_k=10 → Rerank → top 3 → 生成 ===
        hits_b_raw = retrieve(collection, q, top_k=10)
        reranked, rerank_info = rerank(q, hits_b_raw)
        hits_b = reranked[:3]  # 取 rerank 后的 top 3
        resp_b = generate_answer(q, hits_b)

        # Rerank 成本 (Haiku: $0.80/M in, $4/M out)
        rerank_cost = rerank_info["input_tokens"] * 0.8 / 1e6 + rerank_info["output_tokens"] * 4 / 1e6
        gen_cost_b = resp_b["input_tokens"] * 3 / 1e6 + resp_b["output_tokens"] * 15 / 1e6
        cost_b = rerank_cost + gen_cost_b
        total_cost_b += cost_b

        # 显示
        has_answer_a = "cannot" not in resp_a["answer"].lower()[:50]
        has_answer_b = "cannot" not in resp_b["answer"].lower()[:50]
        flag_a = "✓" if has_answer_a else "✗"
        flag_b = "✓" if has_answer_b else "✗"

        # 检索到的 chunk 对比
        idx_a = [h["index"] for h in hits_a]
        idx_b = [h["index"] for h in hits_b]
        changed = "→ 不同 chunks!" if idx_a != idx_b else "→ 相同 chunks"

        print(f"  方案A (Emb-only):  {flag_a}  chunks={idx_a}")
        print(f"  方案B (Emb+Rerank): {flag_b}  chunks={idx_b}  scores={[h['rerank_score'] for h in hits_b]}  {changed}")

        answer_a_preview = resp_a["answer"][:100].replace("\n", " ")
        answer_b_preview = resp_b["answer"][:100].replace("\n", " ")
        print(f"  A: {answer_a_preview}...")
        print(f"  B: {answer_b_preview}...")

        results_a.append({
            "question": q,
            "chunks": idx_a,
            "sims": [h["similarity"] for h in hits_a],
            "answer": resp_a["answer"],
            "has_answer": has_answer_a,
            "cost": cost_a,
        })
        results_b.append({
            "question": q,
            "chunks": idx_b,
            "rerank_scores": [h["rerank_score"] for h in hits_b],
            "answer": resp_b["answer"],
            "has_answer": has_answer_b,
            "cost": cost_b,
        })

    # === 汇总 ===
    print(f"\n{'=' * 70}")
    print("汇总对比")
    print(f"{'=' * 70}")

    answered_a = sum(1 for r in results_a if r["has_answer"])
    answered_b = sum(1 for r in results_b if r["has_answer"])

    print(f"\n  {'':>20} {'方案A (Emb-only)':>20} {'方案B (Emb+Rerank)':>20}")
    print(f"  {'─' * 62}")
    print(f"  {'可回答问题':>20} {answered_a:>17}/10 {answered_b:>17}/10")
    print(f"  {'总成本':>20} ${total_cost_a:>16.4f} ${total_cost_b:>16.4f}")
    print(f"  {'成本倍率':>20} {'1.0x':>17} {total_cost_b/total_cost_a:>16.1f}x")

    # 逐题变化
    print(f"\n  逐题变化:")
    print(f"  {'问题':>4} {'A':>3} {'B':>3} {'变化':>6} {'chunks 变了?':>14}")
    print(f"  {'─' * 32}")
    for qi in range(len(QUESTIONS)):
        fa = "✓" if results_a[qi]["has_answer"] else "✗"
        fb = "✓" if results_b[qi]["has_answer"] else "✗"
        change = ""
        if fa == "✗" and fb == "✓":
            change = " ↑救回"
        elif fa == "✓" and fb == "✗":
            change = " ↓变差"
        elif fa == fb:
            change = ""
        chunks_changed = "是" if results_a[qi]["chunks"] != results_b[qi]["chunks"] else "否"
        print(f"  Q{qi+1:>2}  {fa:>3} {fb:>3} {change:>6}  {chunks_changed:>10}")

    # 保存
    result_path = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                               "day4_reranker_results.json")
    with open(result_path, "w") as f:
        json.dump({"embedding_only": results_a, "embedding_rerank": results_b}, f,
                  indent=2, ensure_ascii=False)
    print(f"\n结果已保存: {result_path}")

    print(f"\n{'=' * 70}")
    print("观察要点:")
    print("  1. Reranker 改变了哪些问题的 top-3 chunks? 改对了还是改错了?")
    print("  2. Q8 (Prince Andrei) 的排序变了吗? Berg/Boris 被降权了吗?")
    print("  3. 成本增加了多少? 值不值?")
    print("  4. 有没有 Reranker 反而把结果搞差的情况?")
    print("  5. Rerank 分数和 Embedding 相似度的排序差异大吗?")
    print(f"{'=' * 70}")


# ============================================================
# 主函数
# ============================================================

def main():
    with open(BOOK_PATH) as f:
        text = f.read()
    chunks = chunk_recursive(text, max_size=500)
    collection = build_index(chunks)
    print(f"文档: {len(text)} 字符, {len(chunks)} chunks\n")

    experiment1_ranking_compare(collection)
    experiment2_e2e_compare(collection)


if __name__ == "__main__":
    main()
