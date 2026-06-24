"""
周6 Day3 实验2: top_k 对答案质量和成本的影响

同样 10 个问题, top_k = 1 / 3 / 5 / 10 四组对比

观察:
1. top_k 增大后，input tokens 怎么涨?
2. 答案质量有没有变化? 哪些问题受 top_k 影响大?
3. 多出来的 chunk 是有用信息还是噪音?
4. 成本 vs 质量的甜点区在哪?

预估成本: ~$0.15 (4组 × 10问 = 40次 Claude 调用)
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
LLM_MODEL = "claude-sonnet-4-6-20250627"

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
# 复用实验1的组件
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


def retrieve(collection, query, top_k=3):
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


RAG_SYSTEM_PROMPT = """You are a literary analysis assistant. Answer questions based ONLY on the provided context excerpts.

Rules:
- Use ONLY the information in the provided context to answer
- If the context doesn't contain enough information, say "Based on the provided excerpts, I cannot fully answer this question" and explain what's missing
- Keep answers concise (3-5 sentences)
- Reference specific details from the context to support your answer"""


def generate_answer(query, chunks):
    context_parts = []
    for i, chunk in enumerate(chunks):
        context_parts.append(f"[Excerpt {i+1}] (similarity: {chunk['similarity']:.3f})\n{chunk['text']}")
    context = "\n\n---\n\n".join(context_parts)

    user_message = f"""Context excerpts from the book:

{context}

---

Question: {query}"""

    response = claude_client.messages.create(
        model=LLM_MODEL, max_tokens=500, system=RAG_SYSTEM_PROMPT,
        messages=[{"role": "user", "content": user_message}],
    )
    return {
        "answer": response.content[0].text,
        "input_tokens": response.usage.input_tokens,
        "output_tokens": response.usage.output_tokens,
    }


# ============================================================
# 实验: top_k 对比
# ============================================================

def run_topk_experiment():
    # 加载 + 切分 + 建索引
    with open(BOOK_PATH) as f:
        text = f.read()
    chunks = chunk_recursive(text, max_size=500)
    collection = build_index(chunks)
    print(f"文档: {len(text)} 字符, {len(chunks)} chunks")

    top_k_values = [1, 3, 5, 10]
    all_results = {}

    for top_k in top_k_values:
        print(f"\n{'=' * 60}")
        print(f"top_k = {top_k}")
        print(f"{'=' * 60}")

        total_input = 0
        total_output = 0
        results = []

        for qi, q in enumerate(QUESTIONS):
            hits = retrieve(collection, q, top_k=top_k)
            resp = generate_answer(q, hits)

            total_input += resp["input_tokens"]
            total_output += resp["output_tokens"]

            # 简洁输出: 只显示答案前 120 字符
            answer_preview = resp["answer"][:120].replace("\n", " ")
            sim_range = f"{hits[-1]['similarity']:.3f}-{hits[0]['similarity']:.3f}"
            print(f"  Q{qi+1} sim=[{sim_range}] in={resp['input_tokens']:>4} "
                  f"| {answer_preview}...")

            results.append({
                "question": q,
                "top_k": top_k,
                "sims": [h["similarity"] for h in hits],
                "answer": resp["answer"],
                "input_tokens": resp["input_tokens"],
                "output_tokens": resp["output_tokens"],
            })

        cost_input = total_input * 3 / 1_000_000
        cost_output = total_output * 15 / 1_000_000
        cost_total = cost_input + cost_output
        print(f"\n  汇总: input={total_input} output={total_output} "
              f"cost=${cost_total:.4f}")

        all_results[top_k] = {
            "results": results,
            "total_input": total_input,
            "total_output": total_output,
            "cost": cost_total,
        }

    # === 横向对比 ===
    print(f"\n{'=' * 60}")
    print("横向对比")
    print(f"{'=' * 60}")

    print(f"\n  {'top_k':>5} {'input':>8} {'output':>8} {'cost':>10} {'avg_in/q':>10}")
    print(f"  {'─' * 42}")
    for k in top_k_values:
        d = all_results[k]
        print(f"  {k:>5} {d['total_input']:>8} {d['total_output']:>8} "
              f"${d['cost']:>8.4f} {d['total_input']/len(QUESTIONS):>10.0f}")

    # 逐题 input token 对比
    print(f"\n  逐题 input tokens:")
    print(f"  {'问题':>4} {'k=1':>6} {'k=3':>6} {'k=5':>6} {'k=10':>6} {'10/1比':>7}")
    print(f"  {'─' * 38}")
    for qi in range(len(QUESTIONS)):
        tokens = [all_results[k]["results"][qi]["input_tokens"] for k in top_k_values]
        ratio = tokens[-1] / tokens[0] if tokens[0] > 0 else 0
        print(f"  Q{qi+1:>2} {tokens[0]:>6} {tokens[1]:>6} {tokens[2]:>6} {tokens[3]:>6} {ratio:>6.1f}x")

    # 逐题 "cannot answer" 检测
    print(f"\n  答案可用性 (✓=有实质答案, ✗=cannot answer):")
    print(f"  {'问题':>4} {'k=1':>5} {'k=3':>5} {'k=5':>5} {'k=10':>5}")
    print(f"  {'─' * 26}")
    for qi in range(len(QUESTIONS)):
        flags = []
        for k in top_k_values:
            answer = all_results[k]["results"][qi]["answer"]
            has_answer = "cannot" not in answer.lower()[:50]
            flags.append("✓" if has_answer else "✗")
        print(f"  Q{qi+1:>2} {flags[0]:>5} {flags[1]:>5} {flags[2]:>5} {flags[3]:>5}")

    # 保存
    result_path = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                               "day3_topk_results.json")
    save_data = {}
    for k in top_k_values:
        save_data[str(k)] = all_results[k]
    with open(result_path, "w") as f:
        json.dump(save_data, f, indent=2, ensure_ascii=False)
    print(f"\n结果已保存: {result_path}")

    print(f"\n{'=' * 60}")
    print("观察要点:")
    print("  1. input tokens 随 top_k 的增长是线性的吗?")
    print("  2. 有没有问题因为 top_k 增大而从 ✗ 变成 ✓?")
    print("  3. 有没有问题因为 top_k 增大而答案质量反而下降?")
    print("  4. output tokens 随 top_k 怎么变? 为什么?")
    print(f"{'=' * 60}")


if __name__ == "__main__":
    run_topk_experiment()
