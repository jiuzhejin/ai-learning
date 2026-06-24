"""
周6 Day3 实验1: 端到端 RAG Pipeline

把 Day1-2 的组件串成完整管线:
  文档加载 → 切分 → Embedding → Chroma 存储 → 检索 → Claude 生成

目标:
1. 跑通完整流程，看每个阶段的耗时和成本
2. 观察检索结果如何影响 LLM 生成质量
3. 对比: 检索到 vs 检索不到相关内容时，LLM 怎么表现

测试材料: War and Peace 50k 切片
预估成本: ~$0.05 (embedding + 10次 Claude 调用)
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

# 10 个问题: 覆盖简单/中等/难/超出范围
QUESTIONS = [
    # 简单 — 答案集中在 1-2 个 chunk
    "What is Anna Pavlovna's opinion about Napoleon?",
    "Who is Prince Vasili and what does he want?",
    # 中等 — 需要综合多个 chunk
    "How does Pierre behave at Anna Pavlovna's soirée?",
    "What is the relationship between Princess Marya and her father?",
    # 难 — 信息分散、需要理解
    "How does Tolstoy portray high society's hypocrisy in the opening chapters?",
    "What different attitudes toward war are expressed by the characters?",
    # 具体事实
    "Describe the scene where the old Count Bezukhov is dying",
    "What motivates Prince Andrei to join the army?",
    # 超出范围 — 50k 切片中可能没有
    "What happens at the Battle of Borodino?",
    # 单词查询 — 测试检索的鲁棒性
    "Napoleon",
]


# ============================================================
# 阶段1: 切分 (复用 Day2 的 recursive 策略)
# ============================================================

def chunk_recursive(text, max_size=500, separators=None):
    """递归切分 — Day2 验证过的最佳策略"""
    if separators is None:
        separators = [
            "\nCHAPTER ",
            "\n\n",
            "\n",
            ". ",
            " ",
        ]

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


# ============================================================
# 阶段2: Embedding (带缓存)
# ============================================================

def get_cache_path(chunks, model):
    content_hash = hashlib.md5("".join(chunks).encode()).hexdigest()[:12]
    return os.path.join(CACHE_DIR, f"emb_{model}_{content_hash}_{len(chunks)}.npy")


def embed_texts(texts, model=EMBED_MODEL, batch_size=100, use_cache=True):
    """批量 embedding，带本地缓存"""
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


# ============================================================
# 阶段3: Chroma 存储 + 检索
# ============================================================

def build_index(chunks):
    """建 Chroma 索引（如已有则跳过）"""
    chroma_client = chromadb.PersistentClient(path=CHROMA_DIR)

    # 检查是否已有同样数量的文档
    try:
        collection = chroma_client.get_collection("rag_pipeline")
        if collection.count() == len(chunks):
            print(f"  索引已存在 ({collection.count()} chunks)，跳过")
            return collection
        else:
            chroma_client.delete_collection("rag_pipeline")
    except Exception:
        pass

    collection = chroma_client.get_or_create_collection(
        name="rag_pipeline",
        metadata={"hnsw:space": "cosine"},
    )

    embeddings = embed_texts(chunks)

    ids = [f"chunk_{i}" for i in range(len(chunks))]
    metadatas = [{"index": i, "length": len(c)} for i, c in enumerate(chunks)]

    collection.add(
        ids=ids,
        embeddings=embeddings.tolist(),
        documents=chunks,
        metadatas=metadatas,
    )

    print(f"  索引建完: {collection.count()} chunks")
    return collection


def retrieve(collection, query, top_k=3):
    """检索 top_k 个相关 chunk"""
    q_vec = embed_query(query)
    results = collection.query(
        query_embeddings=[q_vec],
        n_results=top_k,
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
# 阶段4: LLM 生成
# ============================================================

RAG_SYSTEM_PROMPT = """You are a literary analysis assistant. Answer questions based ONLY on the provided context excerpts.

Rules:
- Use ONLY the information in the provided context to answer
- If the context doesn't contain enough information, say "Based on the provided excerpts, I cannot fully answer this question" and explain what's missing
- Keep answers concise (3-5 sentences)
- Reference specific details from the context to support your answer"""


def generate_answer(query, chunks):
    """用检索到的 chunks 作为上下文，让 Claude 生成答案"""
    # 拼上下文
    context_parts = []
    for i, chunk in enumerate(chunks):
        context_parts.append(f"[Excerpt {i+1}] (similarity: {chunk['similarity']:.3f})\n{chunk['text']}")
    context = "\n\n---\n\n".join(context_parts)

    user_message = f"""Context excerpts from the book:

{context}

---

Question: {query}"""

    response = claude_client.messages.create(
        model=LLM_MODEL,
        max_tokens=500,
        system=RAG_SYSTEM_PROMPT,
        messages=[{"role": "user", "content": user_message}],
    )

    return {
        "answer": response.content[0].text,
        "input_tokens": response.usage.input_tokens,
        "output_tokens": response.usage.output_tokens,
        "stop_reason": response.stop_reason,
    }


# ============================================================
# 实验: 端到端 Pipeline
# ============================================================

def run_pipeline(questions, top_k=3):
    """完整 RAG 流程"""
    print("=" * 60)
    print(f"端到端 RAG Pipeline (top_k={top_k})")
    print("=" * 60)

    # --- 1. 加载 ---
    t0 = time.time()
    with open(BOOK_PATH) as f:
        text = f.read()
    t_load = time.time() - t0
    print(f"\n1. 加载: {len(text)} 字符, {t_load*1000:.0f}ms")

    # --- 2. 切分 ---
    t0 = time.time()
    chunks = chunk_recursive(text, max_size=500)
    t_chunk = time.time() - t0
    sizes = [len(c) for c in chunks]
    print(f"2. 切分: {len(chunks)} chunks, avg={np.mean(sizes):.0f}字符, {t_chunk*1000:.0f}ms")

    # --- 3. 建索引 (Embedding + Chroma) ---
    t0 = time.time()
    collection = build_index(chunks)
    t_index = time.time() - t0
    print(f"3. 建索引: {t_index:.1f}s")

    # --- 4. 逐个问题: 检索 + 生成 ---
    print(f"\n4. 问答 ({len(questions)} 个问题, top_k={top_k})")
    print("-" * 60)

    total_input = 0
    total_output = 0
    results = []

    for qi, q in enumerate(questions):
        print(f"\nQ{qi+1}: \"{q}\"")

        # 检索
        t0 = time.time()
        hits = retrieve(collection, q, top_k=top_k)
        t_retrieve = time.time() - t0

        # 显示检索结果
        print(f"  检索 ({t_retrieve*1000:.0f}ms):")
        for hi, h in enumerate(hits):
            preview = h["text"][:80].replace("\n", " ")
            print(f"    #{hi+1} sim={h['similarity']:.4f} idx={h['index']:>3} \"{preview}...\"")

        # 生成
        t0 = time.time()
        resp = generate_answer(q, hits)
        t_generate = time.time() - t0

        print(f"  生成 ({t_generate:.1f}s, in={resp['input_tokens']} out={resp['output_tokens']}):")
        # 答案每行缩进显示
        for line in resp["answer"].split("\n"):
            print(f"    {line}")

        total_input += resp["input_tokens"]
        total_output += resp["output_tokens"]

        results.append({
            "question": q,
            "top_k": top_k,
            "hits": [{"sim": h["similarity"], "idx": h["index"], "text_len": len(h["text"])} for h in hits],
            "answer": resp["answer"],
            "input_tokens": resp["input_tokens"],
            "output_tokens": resp["output_tokens"],
            "retrieve_ms": t_retrieve * 1000,
            "generate_s": t_generate,
        })

    # --- 汇总 ---
    print(f"\n{'=' * 60}")
    print("汇总")
    print(f"{'=' * 60}")
    print(f"  问题数: {len(questions)}")
    print(f"  top_k: {top_k}")
    print(f"  总 input tokens: {total_input}")
    print(f"  总 output tokens: {total_output}")
    # Sonnet 4.6 pricing: $3/M input, $15/M output
    cost_input = total_input * 3 / 1_000_000
    cost_output = total_output * 15 / 1_000_000
    print(f"  估算成本: ${cost_input + cost_output:.4f} (input ${cost_input:.4f} + output ${cost_output:.4f})")
    print(f"  平均每问: input={total_input/len(questions):.0f} output={total_output/len(questions):.0f}")

    return results


def main():
    results = run_pipeline(QUESTIONS, top_k=3)

    # 保存结果
    result_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "day3_pipeline_results.json")
    with open(result_path, "w") as f:
        json.dump(results, f, indent=2, ensure_ascii=False)
    print(f"\n结果已保存: {result_path}")

    print(f"\n{'=' * 60}")
    print("观察要点:")
    print("  1. 检索阶段 vs 生成阶段，耗时占比分别是多少?")
    print("  2. 超出范围的问题 (Battle of Borodino)，LLM 的行为是什么?")
    print("  3. 单词查询 (Napoleon) 检索到了什么? 答案质量如何?")
    print("  4. top-1 相似度低于多少时，答案开始不靠谱?")
    print("  5. context 里的 similarity 分数，LLM 会利用它吗?")
    print(f"{'=' * 60}")


if __name__ == "__main__":
    main()
