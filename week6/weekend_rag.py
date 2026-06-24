"""
周6 Weekend: 完整 RAG Pipeline — Streaming + 错误处理

整合周6全部组件:
- Day1: Embedding (text-embedding-3-small)
- Day2: Recursive chunking + Chroma
- Day3: 端到端 pipeline (top_k=3)
- Day4: Reranker (Haiku, 可选)
- Day5: 来源引用 (Prompt 引导)

新增:
1. Streaming 输出 — 生成阶段逐字输出
2. 错误处理 — 各阶段失败的降级/重试策略
3. 交互式循环 — 连续提问

用法: python weekend_rag.py
命令:
  直接输入问题 → 检索 + 生成
  /rerank on|off  → 开关 Reranker
  /topk N         → 设置检索数量
  /cost           → 显示累计成本
  /quit           → 退出
"""
import numpy as np
from openai import OpenAI
import anthropic
import chromadb
import os
import sys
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


# ============================================================
# 基础组件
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
        chunks, current = [], ""
        for part in parts:
            candidate = current + sep + part if current else part
            if len(candidate) > max_size:
                if current:
                    chunks.append(current)
                if len(part) > max_size:
                    chunks.extend(chunk_recursive(part, max_size, separators[i + 1:]))
                    current = ""
                else:
                    current = part
            else:
                current = candidate
        if current:
            chunks.append(current)
        return chunks
    return [text[j:j + max_size] for j in range(0, len(text), max_size)]


def get_cache_path(chunks, model):
    content_hash = hashlib.md5("".join(chunks).encode()).hexdigest()[:12]
    return os.path.join(CACHE_DIR, f"emb_{model}_{content_hash}_{len(chunks)}.npy")


def embed_texts(texts, model=EMBED_MODEL, batch_size=100):
    os.makedirs(CACHE_DIR, exist_ok=True)
    cache_path = get_cache_path(texts, model)
    if os.path.exists(cache_path):
        return np.load(cache_path)
    all_emb = []
    for i in range(0, len(texts), batch_size):
        resp = openai_client.embeddings.create(model=model, input=texts[i:i + batch_size])
        all_emb.extend([d.embedding for d in resp.data])
    result = np.array(all_emb)
    np.save(cache_path, result)
    return result


def embed_query(text):
    """查询 embedding, 带重试"""
    for attempt in range(2):
        try:
            return openai_client.embeddings.create(model=EMBED_MODEL, input=[text]).data[0].embedding
        except Exception as e:
            if attempt == 0:
                print(f"  [!] Embedding 失败, 重试... ({e})")
                time.sleep(1)
            else:
                raise


def build_index(chunks):
    client = chromadb.PersistentClient(path=CHROMA_DIR)
    try:
        col = client.get_collection("rag_pipeline")
        if col.count() == len(chunks):
            return col
        client.delete_collection("rag_pipeline")
    except Exception:
        pass
    col = client.get_or_create_collection("rag_pipeline", metadata={"hnsw:space": "cosine"})
    embs = embed_texts(chunks)
    col.add(
        ids=[f"chunk_{i}" for i in range(len(chunks))],
        embeddings=embs.tolist(),
        documents=chunks,
        metadatas=[{"index": i, "length": len(c)} for i, c in enumerate(chunks)],
    )
    return col


# ============================================================
# 检索
# ============================================================

def retrieve(collection, query, top_k=3):
    """检索 top_k 个相关 chunk, 带错误处理"""
    try:
        q_vec = embed_query(query)
    except Exception as e:
        print(f"  [!] Embedding 失败: {e}")
        return None

    try:
        res = collection.query(
            query_embeddings=[q_vec], n_results=top_k,
            include=["documents", "distances", "metadatas"],
        )
    except Exception as e:
        print(f"  [!] Chroma 检索失败: {e}")
        return None

    return [
        {
            "text": res["documents"][0][i],
            "similarity": 1 - res["distances"][0][i],
            "index": res["metadatas"][0][i]["index"],
        }
        for i in range(len(res["documents"][0]))
    ]


# ============================================================
# Reranker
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
    """Reranker, 失败时返回原排序"""
    passages = ""
    for i, h in enumerate(hits):
        passages += f"\n[Passage {i + 1}] (chunk #{h['index']})\n{h['text']}\n"

    try:
        resp = claude_client.messages.create(
            model=RERANK_MODEL, max_tokens=200,
            messages=[{"role": "user", "content": RERANK_PROMPT.format(question=query, passages=passages)}],
        )
        raw = resp.content[0].text.strip()
        start = raw.find("[")
        end = raw.rfind("]") + 1
        scores = json.loads(raw[start:end])

        for i, h in enumerate(hits):
            h["rerank_score"] = scores[i] if i < len(scores) else 0

        reranked = sorted(hits, key=lambda x: x["rerank_score"], reverse=True)
        rerank_cost = resp.usage.input_tokens * 0.8 / 1e6 + resp.usage.output_tokens * 4 / 1e6
        return reranked, rerank_cost
    except Exception as e:
        print(f"  [!] Reranker 失败, 使用 Embedding 排序: {e}")
        return hits, 0


# ============================================================
# Streaming 生成
# ============================================================

SYSTEM_PROMPT = """You are a literary analysis assistant. Answer questions based ONLY on the provided context excerpts.

Rules:
- Use ONLY the information in the provided context to answer
- If the context doesn't contain enough information, say "Based on the provided excerpts, I cannot fully answer this question" and explain what's missing
- Keep answers concise (3-5 sentences)
- Cite your sources with [Excerpt N] after each claim"""


def generate_stream(query, chunks):
    """Streaming 生成, 带重试 (首次失败降级为非 streaming)"""
    context_parts = []
    for i, chunk in enumerate(chunks):
        context_parts.append(f"[Excerpt {i + 1}] (chunk #{chunk['index']})\n{chunk['text']}")
    context = "\n\n---\n\n".join(context_parts)

    user_msg = f"Context:\n\n{context}\n\n---\nQuestion: {query}"
    messages = [{"role": "user", "content": user_msg}]

    # 尝试 streaming
    try:
        full_text = ""
        input_tokens = 0
        output_tokens = 0

        with claude_client.messages.stream(
            model=GEN_MODEL, max_tokens=800, system=SYSTEM_PROMPT,
            messages=messages,
        ) as stream:
            for text in stream.text_stream:
                print(text, end="", flush=True)
                full_text += text

            # stream 结束后获取 usage
            final = stream.get_final_message()
            input_tokens = final.usage.input_tokens
            output_tokens = final.usage.output_tokens

        print()  # 换行
        return {
            "answer": full_text,
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "streamed": True,
        }
    except KeyboardInterrupt:
        print("\n  [中断]")
        return {
            "answer": full_text,
            "input_tokens": 0,
            "output_tokens": 0,
            "streamed": True,
        }
    except Exception as e:
        print(f"\n  [!] Streaming 失败, 降级为非 streaming: {e}")

        # 降级: 非 streaming
        try:
            resp = claude_client.messages.create(
                model=GEN_MODEL, max_tokens=800, system=SYSTEM_PROMPT,
                messages=messages,
            )
            answer = resp.content[0].text
            print(answer)
            return {
                "answer": answer,
                "input_tokens": resp.usage.input_tokens,
                "output_tokens": resp.usage.output_tokens,
                "streamed": False,
            }
        except Exception as e2:
            print(f"  [!] 生成失败: {e2}")
            return None


# ============================================================
# 主流程
# ============================================================

def handle_query(collection, query, top_k=3, use_reranker=False):
    """完整查询流程: 检索 → [Rerank] → 生成"""
    cost = 0

    # 1. 检索
    retrieve_k = top_k * 3 if use_reranker else top_k
    t0 = time.time()
    hits = retrieve(collection, query, top_k=retrieve_k)
    t_retrieve = time.time() - t0

    if hits is None:
        return None

    # 低相似度警告
    max_sim = max(h["similarity"] for h in hits)
    if max_sim < 0.35:
        print(f"  [!] 最高相似度仅 {max_sim:.3f}, 检索结果可能不相关")

    # 2. Rerank (可选)
    rerank_info = ""
    if use_reranker:
        t0 = time.time()
        hits, rerank_cost = rerank(query, hits)
        t_rerank = time.time() - t0
        cost += rerank_cost
        hits = hits[:top_k]  # 取 rerank 后的 top_k

        # Reranker 全低分警告
        max_score = max(h.get("rerank_score", 0) for h in hits)
        if max_score <= 2:
            print(f"  [!] Reranker 最高分仅 {max_score}, 可能没有相关内容")

        scores_str = [str(h.get("rerank_score", "?")) for h in hits]
        rerank_info = f"  rerank=[{','.join(scores_str)}] ({t_rerank:.1f}s)"

    # 显示检索结果
    sims = [f"{h['similarity']:.3f}" for h in hits]
    chunks_idx = [str(h["index"]) for h in hits]
    print(f"  检索: chunks=[{','.join(chunks_idx)}] sims=[{','.join(sims)}] ({t_retrieve:.1f}s){rerank_info}")

    # 3. Streaming 生成
    print()
    result = generate_stream(query, hits)

    if result is None:
        return None

    # 成本
    gen_cost = result["input_tokens"] * 3 / 1e6 + result["output_tokens"] * 15 / 1e6
    cost += gen_cost
    stream_flag = "streaming" if result["streamed"] else "非streaming(降级)"
    print(f"\n  [{stream_flag}] in={result['input_tokens']} out={result['output_tokens']} cost=${cost:.4f}")

    return cost


def main():
    # 初始化
    print("加载文档...")
    try:
        with open(BOOK_PATH) as f:
            text = f.read()
    except FileNotFoundError:
        print(f"文件不存在: {BOOK_PATH}")
        print("请先运行 week5/day1_prepare.py 准备测试材料")
        sys.exit(1)

    chunks = chunk_recursive(text, max_size=500)
    print(f"切分: {len(chunks)} chunks")

    print("建索引...")
    try:
        collection = build_index(chunks)
    except Exception as e:
        print(f"建索引失败: {e}")
        sys.exit(1)

    print(f"就绪: {len(text)} 字符, {len(chunks)} chunks")

    # 状态
    top_k = 3
    use_reranker = False
    total_cost = 0
    query_count = 0

    print(f"\n设置: top_k={top_k}, reranker={'on' if use_reranker else 'off'}")
    print("命令: /rerank on|off, /topk N, /cost, /quit")
    print("-" * 50)

    # 交互循环
    while True:
        try:
            query = input("\n> ").strip()
        except (EOFError, KeyboardInterrupt):
            break

        if not query:
            continue

        # 命令处理
        if query.startswith("/"):
            parts = query.split()
            cmd = parts[0].lower()

            if cmd == "/quit":
                break
            elif cmd == "/rerank" and len(parts) > 1:
                use_reranker = parts[1].lower() == "on"
                print(f"  Reranker: {'on' if use_reranker else 'off'}")
            elif cmd == "/topk" and len(parts) > 1:
                try:
                    top_k = int(parts[1])
                    print(f"  top_k: {top_k}")
                except ValueError:
                    print("  用法: /topk N")
            elif cmd == "/cost":
                print(f"  累计: {query_count} 次查询, ${total_cost:.4f}")
            else:
                print("  命令: /rerank on|off, /topk N, /cost, /quit")
            continue

        # 查询
        cost = handle_query(collection, query, top_k=top_k, use_reranker=use_reranker)
        if cost is not None:
            total_cost += cost
            query_count += 1

    # 退出
    print(f"\n累计: {query_count} 次查询, ${total_cost:.4f}")
    print("bye")


if __name__ == "__main__":
    main()
