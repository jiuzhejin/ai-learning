"""
周6 Day5 实验: 来源引用 (Source Citations)

核心问题: RAG 答案如何可追溯? "这个结论从哪来的?"

方案A: Prompt 引导引用
  - System prompt 要求标注 [Excerpt N] + 引用原文
  - 优点: 通用, 任何 LLM 都能用
  - 风险: 引用可能是编造的 (幻觉) → 自动验证

方案B: Anthropic Citations API
  - document content block + citations: {enabled: true}
  - API 返回结构化引用 (document_index + 字符范围 + 原文)
  - 优点: 引用 100% 准确 (API 保证), 可编程验证
  - 限制: 仅 Anthropic 支持

5 个问题 × 2 种方案, 重点验证引用准确性
预估成本: ~$0.05
"""
import numpy as np
from openai import OpenAI
import anthropic
import chromadb
import os
import time
import json
import hashlib
import re

OFOX_API_KEY = os.environ.get("OFOX_API_KEY", "")
openai_client = OpenAI(api_key=OFOX_API_KEY, base_url="https://api.ofox.io/v1")
claude_client = anthropic.Anthropic(api_key=OFOX_API_KEY, base_url="https://api.ofox.io/anthropic")

EMBED_MODEL = "text-embedding-3-small"
LLM_MODEL = "claude-sonnet-4-6-20250627"

WEEK5_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "week5")
BOOK_PATH = os.path.join(WEEK5_DIR, "book_50k.txt")
CHROMA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".chroma_rag")
CACHE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".cache")

# 5 个问题: 简单(1-2) + 综合(3) + 难(4) + 超出范围(5)
QUESTIONS = [
    "What is Anna Pavlovna's opinion about Napoleon?",
    "How does Pierre behave at Anna Pavlovna's soirée?",
    "How does Tolstoy portray high society's hypocrisy in the opening chapters?",
    "What motivates Prince Andrei to join the army?",
    "What happens at the Battle of Borodino?",  # 50k 切片中没有
]


# ============================================================
# 基础组件 (from Day3/Day4)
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


def embed_texts(texts, model=EMBED_MODEL, batch_size=100, use_cache=True):
    if use_cache:
        os.makedirs(CACHE_DIR, exist_ok=True)
        cache_path = get_cache_path(texts, model)
        if os.path.exists(cache_path):
            return np.load(cache_path)
    all_emb = []
    for i in range(0, len(texts), batch_size):
        resp = openai_client.embeddings.create(model=model, input=texts[i:i + batch_size])
        all_emb.extend([d.embedding for d in resp.data])
    result = np.array(all_emb)
    if use_cache:
        np.save(get_cache_path(texts, model), result)
    return result


def embed_query(text):
    return openai_client.embeddings.create(model=EMBED_MODEL, input=[text]).data[0].embedding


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


def retrieve(collection, query, top_k=3):
    q_vec = embed_query(query)
    res = collection.query(
        query_embeddings=[q_vec], n_results=top_k,
        include=["documents", "distances", "metadatas"],
    )
    return [
        {
            "text": res["documents"][0][i],
            "similarity": 1 - res["distances"][0][i],
            "index": res["metadatas"][0][i]["index"],
        }
        for i in range(len(res["documents"][0]))
    ]


# ============================================================
# 方案A: Prompt 引导引用
# ============================================================

SYSTEM_CITE = """You are a literary analysis assistant. Answer questions based ONLY on the provided context excerpts.

Rules:
- Use ONLY the information in the provided context to answer
- If the context doesn't contain enough information, say "Based on the provided excerpts, I cannot fully answer this question"
- Keep answers concise (3-5 sentences)
- CITE your sources: after each claim, add [Excerpt N] to indicate which excerpt supports it
- After your answer, add a "Sources:" section listing each cited excerpt with a brief exact quote:
  Sources:
  [Excerpt 1]: "exact quote from the excerpt that supports your claim..."
  [Excerpt 3]: "exact quote from the excerpt that supports your claim..."
"""


def run_prompt_cite(query, chunks):
    """方案A: prompt 引导引用 → 解析 + 验证引用准确性"""
    context_parts = []
    for i, chunk in enumerate(chunks):
        context_parts.append(f"[Excerpt {i + 1}] (chunk #{chunk['index']})\n{chunk['text']}")
    context = "\n\n---\n\n".join(context_parts)

    resp = claude_client.messages.create(
        model=LLM_MODEL, max_tokens=800, system=SYSTEM_CITE,
        messages=[{"role": "user", "content": f"Context:\n\n{context}\n\n---\nQuestion: {query}"}],
    )
    answer = resp.content[0].text

    # 1. 解析答案中的 [Excerpt N] 引用
    cited = sorted(set(int(m) for m in re.findall(r'\[Excerpt (\d+)\]', answer)))

    # 2. 解析 Sources 部分的引用原文
    quotes = {}
    src_match = re.search(r'\*{0,2}Sources?\*{0,2}:\*{0,2}\s*\n(.*)', answer, re.DOTALL)
    if src_match:
        for m in re.finditer(
            r'\[Excerpt (\d+)\]:\s*["\u201c](.+?)["\u201d]',
            src_match.group(1), re.DOTALL,
        ):
            quotes[int(m.group(1))] = m.group(2).strip()

    # 3. 验证: 引用原文是否真的在对应 chunk 中
    verified, total_checked = 0, 0
    verify_details = []
    for exc_num, quote in quotes.items():
        if 1 <= exc_num <= len(chunks):
            total_checked += 1
            chunk_text = chunks[exc_num - 1]["text"]
            # 取 quote 前 40 字符做子串匹配
            search = quote[:40].lower().strip()
            found = search in chunk_text.lower()
            if found:
                verified += 1
            verify_details.append({
                "excerpt": exc_num,
                "quote_preview": quote[:60],
                "found": found,
            })

    return {
        "answer": answer,
        "cited_excerpts": cited,
        "quotes": quotes,
        "verified": verified,
        "total_checked": total_checked,
        "verify_details": verify_details,
        "input_tokens": resp.usage.input_tokens,
        "output_tokens": resp.usage.output_tokens,
    }


# ============================================================
# 方案B: Anthropic Citations API
# ============================================================

def run_api_cite(query, chunks):
    """方案B: Citations API — document block + citations enabled"""
    # 构建 document content blocks
    content = []
    for i, chunk in enumerate(chunks):
        content.append({
            "type": "document",
            "source": {
                "type": "text",
                "media_type": "text/plain",
                "data": chunk["text"],
            },
            "title": f"Excerpt {i + 1} (chunk #{chunk['index']})",
            "citations": {"enabled": True},
        })
    content.append({
        "type": "text",
        "text": (
            "Answer concisely (3-5 sentences) based ONLY on the above excerpts. "
            "If the excerpts don't contain enough information, say so.\n\n"
            f"Question: {query}"
        ),
    })

    try:
        resp = claude_client.messages.create(
            model=LLM_MODEL, max_tokens=800,
            messages=[{"role": "user", "content": content}],
        )

        # 解析响应: 拼接文本, 提取结构化引用
        full_text = ""
        citations = []
        for block in resp.content:
            if hasattr(block, "text"):
                full_text += block.text
            # 引用可能在 block 级别
            if hasattr(block, "citations") and block.citations:
                for c in block.citations:
                    citations.append({
                        "cited_text": getattr(c, "cited_text", "")[:80],
                        "doc_index": getattr(c, "document_index", -1),
                        "doc_title": getattr(c, "document_title", ""),
                        "start": getattr(c, "start_char_index", -1),
                        "end": getattr(c, "end_char_index", -1),
                    })

        # 去重统计: 引用了哪些 document
        cited_docs = sorted(set(c["doc_index"] for c in citations if c["doc_index"] >= 0))

        return {
            "answer": full_text,
            "citations": citations,
            "citation_count": len(citations),
            "cited_docs": cited_docs,
            "input_tokens": resp.usage.input_tokens,
            "output_tokens": resp.usage.output_tokens,
            "error": None,
            "raw_blocks": len(resp.content),
        }
    except Exception as e:
        return {
            "answer": "",
            "citations": [],
            "citation_count": 0,
            "cited_docs": [],
            "input_tokens": 0,
            "output_tokens": 0,
            "error": str(e),
            "raw_blocks": 0,
        }


# ============================================================
# 主实验
# ============================================================

def main():
    # 加载 + 切分 + 建索引
    with open(BOOK_PATH) as f:
        text = f.read()
    chunks = chunk_recursive(text, max_size=500)
    collection = build_index(chunks)
    print(f"文档: {len(text)} 字符, {len(chunks)} chunks\n")

    results = []

    for qi, q in enumerate(QUESTIONS):
        print(f"\n{'=' * 70}")
        print(f"Q{qi + 1}: \"{q}\"")
        print(f"{'=' * 70}")

        # 检索 (两个方案用同样的 chunks)
        hits = retrieve(collection, q, top_k=3)
        sims_str = ", ".join(f"{h['similarity']:.3f}" for h in hits)
        print(f"检索: chunks={[h['index'] for h in hits]}, sims=[{sims_str}]")

        # === 方案A: Prompt 引导 ===
        print(f"\n  --- 方案A: Prompt 引导引用 ---")
        t0 = time.time()
        res_a = run_prompt_cite(q, hits)
        t_a = time.time() - t0

        # 显示答案 (截取前 8 行)
        lines = res_a["answer"].split("\n")
        for line in lines[:8]:
            print(f"  {line}")
        if len(lines) > 8:
            print(f"  ... ({len(lines) - 8} more lines)")

        print(f"\n  引用: {res_a['cited_excerpts']}")
        print(f"  Sources 验证 ({res_a['verified']}/{res_a['total_checked']} 准确):")
        for v in res_a["verify_details"]:
            flag = "\u2713" if v["found"] else "\u2717 \u5e7b\u89c9!"
            print(f"    [Excerpt {v['excerpt']}]: \"{v['quote_preview']}...\" \u2192 {flag}")
        print(f"  tokens: in={res_a['input_tokens']} out={res_a['output_tokens']} ({t_a:.1f}s)")

        # === 方案B: API 引用 ===
        print(f"\n  --- 方案B: Anthropic Citations API ---")
        t0 = time.time()
        res_b = run_api_cite(q, hits)
        t_b = time.time() - t0

        if res_b["error"]:
            print(f"  \u274c API 不支持或出错: {res_b['error'][:120]}")
        else:
            for line in res_b["answer"].split("\n")[:5]:
                print(f"  {line}")
            print(f"\n  响应 blocks: {res_b['raw_blocks']}")
            print(f"  结构化引用: {res_b['citation_count']} 条, 引用的文档: {res_b['cited_docs']}")
            for ci, c in enumerate(res_b["citations"][:5]):
                print(f"    #{ci + 1}: doc={c['doc_index']} "
                      f"chars={c['start']}-{c['end']} "
                      f"\"{c['cited_text']}\"")
            if res_b["citation_count"] > 5:
                print(f"    ... ({res_b['citation_count'] - 5} more)")
            print(f"  tokens: in={res_b['input_tokens']} out={res_b['output_tokens']} ({t_b:.1f}s)")

        results.append({
            "question": q,
            "chunks": [h["index"] for h in hits],
            "prompt_cite": {
                "cited_excerpts": res_a["cited_excerpts"],
                "verified": res_a["verified"],
                "total_checked": res_a["total_checked"],
                "verify_details": [
                    {"excerpt": v["excerpt"], "found": v["found"]}
                    for v in res_a["verify_details"]
                ],
                "input_tokens": res_a["input_tokens"],
                "output_tokens": res_a["output_tokens"],
            },
            "api_cite": {
                "citation_count": res_b["citation_count"],
                "cited_docs": res_b["cited_docs"],
                "citations": res_b["citations"],
                "input_tokens": res_b["input_tokens"],
                "output_tokens": res_b["output_tokens"],
                "error": res_b["error"],
            },
        })

    # ============================================================
    # 汇总
    # ============================================================
    print(f"\n{'=' * 70}")
    print("汇总对比")
    print(f"{'=' * 70}")

    total_a_in = sum(r["prompt_cite"]["input_tokens"] for r in results)
    total_a_out = sum(r["prompt_cite"]["output_tokens"] for r in results)
    total_b_in = sum(r["api_cite"]["input_tokens"] for r in results)
    total_b_out = sum(r["api_cite"]["output_tokens"] for r in results)

    total_verified = sum(r["prompt_cite"]["verified"] for r in results)
    total_checked = sum(r["prompt_cite"]["total_checked"] for r in results)
    accuracy_pct = total_verified / total_checked * 100 if total_checked else 0

    api_supported = not any(r["api_cite"]["error"] for r in results)
    total_api_cites = sum(r["api_cite"]["citation_count"] for r in results)

    total_prompt_cites = sum(len(r["prompt_cite"]["cited_excerpts"]) for r in results)

    cost_a = total_a_in * 3 / 1e6 + total_a_out * 15 / 1e6
    cost_b = total_b_in * 3 / 1e6 + total_b_out * 15 / 1e6

    print(f"\n  {'':>25} {'方案A (Prompt)':>18} {'方案B (API)':>18}")
    print(f"  {'─' * 62}")
    api_cite_str = str(total_api_cites) if api_supported else "N/A"
    print(f"  {'总引用数':>25} {total_prompt_cites:>18} {api_cite_str:>18}")
    api_acc_str = "100% (by design)" if api_supported else "N/A"
    print(f"  {'引用准确率':>25} {accuracy_pct:>17.0f}% {api_acc_str:>18}")
    print(f"  {'总 input tokens':>25} {total_a_in:>18} {total_b_in:>18}")
    print(f"  {'总 output tokens':>25} {total_a_out:>18} {total_b_out:>18}")
    print(f"  {'估算成本':>25} ${cost_a:>16.4f} ${cost_b:>16.4f}")

    # 逐题对比
    print(f"\n  逐题引用:")
    print(f"  {'Q':>4} {'A: Excerpts':>16} {'A: 验证':>12} {'B: Citations':>14} {'B: Docs':>12}")
    print(f"  {'─' * 60}")
    for qi, r in enumerate(results):
        a_exc = str(r["prompt_cite"]["cited_excerpts"])
        a_ver = f"{r['prompt_cite']['verified']}/{r['prompt_cite']['total_checked']}"
        if api_supported:
            b_cnt = str(r["api_cite"]["citation_count"])
            b_docs = str(r["api_cite"]["cited_docs"])
        else:
            b_cnt = "N/A"
            b_docs = "N/A"
        print(f"  Q{qi + 1:>2} {a_exc:>16} {a_ver:>12} {b_cnt:>14} {b_docs:>12}")

    # 保存
    save_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "day5_citation_results.json")
    with open(save_path, "w") as f:
        json.dump(results, f, indent=2, ensure_ascii=False)
    print(f"\n结果已保存: {save_path}")

    # 观察要点
    print(f"\n{'=' * 70}")
    print("观察要点:")
    print("  1. Prompt 引导的引用准确率是多少? 有没有幻觉引用 (quote 不在 chunk 中)?")
    print("  2. 超出范围的问题 (Q5), 两种方案如何处理? 会不会硬编引用?")
    print("  3. API 返回了多少个 content blocks? 和 Prompt 方案的单 block 有什么区别?")
    print("  4. API 的引用粒度 (字符级) vs Prompt 的引用粒度 (段落级), 哪个更有用?")
    print("  5. 成本差异: 引用功能让 output 变长了多少?")
    print("  6. OFOX 代理支持 Citations API 吗?")
    print(f"{'=' * 70}")


if __name__ == "__main__":
    main()
