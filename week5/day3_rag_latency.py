"""
周5 Day3 实验2: 最简 RAG 延迟拆解
对 100k 文档走 RAG 全流程，每个阶段单独计时
和实验1 的长上下文 100k 结果对比

预估成本: ~$0.01
"""
import anthropic
import numpy as np
from openai import OpenAI
import os
import time
import json

# === API 配置 ===
OFOX_API_KEY = os.environ.get("OFOX_API_KEY", "")

# Anthropic (LLM 生成)
claude_client = anthropic.Anthropic(
    api_key=OFOX_API_KEY,
    base_url="https://api.ofox.io/anthropic",
)
CLAUDE_MODEL = "claude-sonnet-4-6-20250627"

# OpenAI (Embedding)
openai_client = OpenAI(
    api_key=OFOX_API_KEY,
    base_url="https://api.ofox.io/v1",
)
EMBED_MODEL = "text-embedding-3-small"

DATA_DIR = os.path.dirname(os.path.abspath(__file__))

# 和实验1 同一个问题
QUESTION = "In the opening scene at Anna Pavlovna's soirée, what specific political topic does she raise, and what is her stance on it?"

# RAG 参数
CHUNK_SIZE = 2000       # 每个 chunk 的字符数 (~500 tokens)
CHUNK_OVERLAP = 200     # chunk 间重叠字符数，避免切断句子
TOP_K = 5


# ===== 离线阶段 =====

def chunk_document(text, chunk_size=CHUNK_SIZE, overlap=CHUNK_OVERLAP):
    """简单固定窗口切分，带重叠"""
    chunks = []
    start = 0
    while start < len(text):
        end = start + chunk_size
        chunk = text[start:end]
        chunks.append({
            "text": chunk,
            "start": start,
            "end": min(end, len(text)),
        })
        start = end - overlap
    return chunks


def embed_texts(texts, batch_size=100):
    """批量 embedding，OpenAI API 单次最多 2048 个"""
    all_embeddings = []
    for i in range(0, len(texts), batch_size):
        batch = texts[i:i + batch_size]
        resp = openai_client.embeddings.create(model=EMBED_MODEL, input=batch)
        all_embeddings.extend([d.embedding for d in resp.data])
    return np.array(all_embeddings)


# ===== 在线阶段 =====

def search_similar(query_vec, chunk_vecs, top_k=TOP_K):
    """余弦相似度检索 top-k"""
    # query_vec: (1536,), chunk_vecs: (N, 1536)
    # 归一化后点积 = 余弦相似度
    query_norm = query_vec / np.linalg.norm(query_vec)
    chunk_norms = chunk_vecs / np.linalg.norm(chunk_vecs, axis=1, keepdims=True)
    similarities = chunk_norms @ query_norm
    top_indices = np.argsort(similarities)[::-1][:top_k]
    return top_indices, similarities[top_indices]


def generate_answer(context_chunks, question):
    """用检索到的 chunks 调 LLM 生成回答，streaming 测 TTFT"""
    # 拼接 chunks
    context = "\n\n---\n\n".join(
        f"[Chunk {i+1}] {chunk['text']}" for i, chunk in enumerate(context_chunks)
    )

    start = time.time()
    ttft = None
    chunks = []

    with claude_client.messages.stream(
        model=CLAUDE_MODEL,
        max_tokens=512,
        messages=[{
            "role": "user",
            "content": f"""Below are relevant excerpts retrieved from a book:

<context>
{context}
</context>

Answer the following question based ONLY on the context above.
Be concise (3-5 sentences). If the context doesn't contain enough information, say so.

Question: {question}"""
        }],
    ) as stream:
        for event in stream:
            if hasattr(event, "type"):
                if event.type == "content_block_delta" and ttft is None:
                    ttft = time.time() - start
                if event.type == "content_block_delta":
                    chunks.append(event.delta.text)

        final = stream.get_final_message()
        input_tokens = final.usage.input_tokens
        output_tokens = final.usage.output_tokens

    total = time.time() - start
    answer = "".join(chunks)

    return {
        "answer": answer,
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "llm_ttft_sec": round(ttft, 3) if ttft else None,
        "llm_total_sec": round(total, 3),
    }


def main():
    print("=== 实验2: RAG 延迟拆解 (100k 文档) ===\n")

    # --- 加载文档 ---
    book_path = os.path.join(DATA_DIR, "book_100k.txt")
    with open(book_path, "r", encoding="utf-8") as f:
        book_text = f.read()
    print(f"文档: book_100k.txt ({len(book_text):,} 字符, ~{len(book_text)//4:,} tokens)")

    timings = {}

    # === 离线阶段 ===
    print(f"\n{'='*50}")
    print("离线阶段 (一次性)")
    print(f"{'='*50}")

    # 1. 切分
    t0 = time.time()
    chunks = chunk_document(book_text)
    timings["chunk"] = time.time() - t0
    print(f"\n[1] 切分: {len(chunks)} 个 chunk, 每个 ~{CHUNK_SIZE} 字符 (~{CHUNK_SIZE//4} tokens)")
    print(f"    重叠: {CHUNK_OVERLAP} 字符")
    print(f"    耗时: {timings['chunk']*1000:.1f}ms")

    # 2. Embedding
    print(f"\n[2] Embedding {len(chunks)} 个 chunk...")
    t0 = time.time()
    chunk_texts = [c["text"] for c in chunks]
    chunk_vecs = embed_texts(chunk_texts)
    timings["embed_chunks"] = time.time() - t0
    print(f"    向量矩阵: {chunk_vecs.shape}")
    print(f"    耗时: {timings['embed_chunks']:.3f}s")

    # === 在线阶段 ===
    print(f"\n{'='*50}")
    print("在线阶段 (每次查询)")
    print(f"{'='*50}")
    print(f"\n问题: {QUESTION[:60]}...")

    # 3. Query embedding
    t0 = time.time()
    q_resp = openai_client.embeddings.create(model=EMBED_MODEL, input=QUESTION)
    query_vec = np.array(q_resp.data[0].embedding)
    timings["embed_query"] = time.time() - t0
    print(f"\n[3] Query embedding:")
    print(f"    耗时: {timings['embed_query']*1000:.1f}ms")

    # 4. 向量检索
    t0 = time.time()
    top_indices, similarities = search_similar(query_vec, chunk_vecs)
    timings["search"] = time.time() - t0
    print(f"\n[4] 向量检索 top-{TOP_K}:")
    print(f"    耗时: {timings['search']*1000:.3f}ms")
    for i, (idx, sim) in enumerate(zip(top_indices, similarities)):
        preview = chunks[idx]["text"][:80].replace("\n", " ")
        print(f"    #{i+1} chunk[{idx}] sim={sim:.4f}: {preview}...")

    # 5. LLM 生成
    retrieved_chunks = [chunks[idx] for idx in top_indices]
    context_chars = sum(len(c["text"]) for c in retrieved_chunks)
    print(f"\n[5] LLM 生成 (context: {context_chars:,} 字符, ~{context_chars//4:,} tokens)...")

    t0 = time.time()
    llm_result = generate_answer(retrieved_chunks, QUESTION)
    timings["llm_total"] = time.time() - t0
    timings["llm_ttft"] = llm_result["llm_ttft_sec"]

    print(f"    TTFT:     {llm_result['llm_ttft_sec']}s")
    print(f"    总耗时:   {llm_result['llm_total_sec']}s")
    print(f"    tokens:   in={llm_result['input_tokens']:,}  out={llm_result['output_tokens']}")
    print(f"    回答:     {llm_result['answer'][:200]}...")

    # === 汇总 ===
    print(f"\n{'='*50}")
    print("延迟汇总")
    print(f"{'='*50}")

    online_total = timings["embed_query"] + timings["search"] + timings["llm_total"]

    print(f"\n离线 (一次性):")
    print(f"  切分:           {timings['chunk']*1000:>8.1f}ms")
    print(f"  Embedding:      {timings['embed_chunks']:>8.3f}s")
    print(f"  离线合计:       {timings['chunk'] + timings['embed_chunks']:>8.3f}s")

    print(f"\n在线 (每次查询):")
    print(f"  Query embedding:{timings['embed_query']*1000:>8.1f}ms")
    print(f"  向量检索:       {timings['search']*1000:>8.3f}ms")
    print(f"  LLM TTFT:       {timings['llm_ttft']:>8.3f}s")
    print(f"  LLM 总耗时:     {timings['llm_total']:>8.3f}s")
    print(f"  在线合计:       {online_total:>8.3f}s")

    # 和实验1 对比
    print(f"\n{'='*50}")
    print("vs 实验1 长上下文 100k")
    print(f"{'='*50}")

    exp1_path = os.path.join(DATA_DIR, "day3_latency_results.json")
    if os.path.exists(exp1_path):
        with open(exp1_path, "r") as f:
            exp1 = json.load(f)
        lc = next((r for r in exp1 if r["size"] == "100k"), None)
        if lc:
            print(f"\n{'':>20} {'长上下文':>12} {'RAG':>12} {'差异':>10}")
            print(f"  {'-'*48}")
            print(f"  {'Input tokens':>18} {lc['input_tokens']:>12,} {llm_result['input_tokens']:>12,} {lc['input_tokens']/llm_result['input_tokens']:>9.0f}x")
            print(f"  {'TTFT':>18} {lc['ttft_sec']:>11}s {timings['llm_ttft']:>11.3f}s {lc['ttft_sec']/timings['llm_ttft']:>9.1f}x")
            print(f"  {'总耗时':>18} {lc['total_sec']:>11}s {online_total:>11.3f}s {lc['total_sec']/online_total:>9.1f}x")

            lc_cost = lc["cost"]
            rag_cost = (
                llm_result["input_tokens"] / 1_000_000 * 3
                + llm_result["output_tokens"] / 1_000_000 * 15
            )
            print(f"  {'成本':>18} ${lc_cost:>11} ${rag_cost:>11.4f} {lc_cost/rag_cost:>9.0f}x")
    else:
        print("\n(未找到实验1 结果，请先跑 day3_latency.py)")

    # 成本
    embed_cost = len(book_text) // 4 / 1_000_000 * 0.02
    llm_cost = (
        llm_result["input_tokens"] / 1_000_000 * 3
        + llm_result["output_tokens"] / 1_000_000 * 15
    )
    print(f"\n本次成本: embedding ${embed_cost:.4f} + LLM ${llm_cost:.4f} = ${embed_cost + llm_cost:.4f}")

    # 保存
    result = {
        "timings": {k: round(v, 6) for k, v in timings.items()},
        "chunks_count": len(chunks),
        "chunk_size": CHUNK_SIZE,
        "chunk_overlap": CHUNK_OVERLAP,
        "top_k": TOP_K,
        "retrieved_indices": top_indices.tolist(),
        "similarities": similarities.tolist(),
        "llm_result": {
            "input_tokens": llm_result["input_tokens"],
            "output_tokens": llm_result["output_tokens"],
            "answer": llm_result["answer"],
        },
    }
    out_path = os.path.join(DATA_DIR, "day3_rag_results.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    print(f"\n结果已保存: {out_path}")


if __name__ == "__main__":
    main()
