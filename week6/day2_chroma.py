"""
周6 Day2 实验2: Chroma 向量数据库 vs numpy 暴力搜

三组对比:
A. 基础用法 — 建索引、查询、持久化、重启后恢复
B. 元数据过滤 — 按章节/位置过滤，numpy 做不到的事
C. 性能对比 — 不同数据量下 numpy vs Chroma 的检索延迟

测试材料: War and Peace 50k 切片
预估成本: ~$0.01 (复用实验1 的 embedding 缓存)
"""
import numpy as np
from openai import OpenAI
import chromadb
import os
import time
import re
import hashlib

OFOX_API_KEY = os.environ.get("OFOX_API_KEY", "")
client = OpenAI(api_key=OFOX_API_KEY, base_url="https://api.ofox.io/v1")
MODEL = "text-embedding-3-small"

WEEK5_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "week5")
BOOK_PATH = os.path.join(WEEK5_DIR, "book_50k.txt")
CHROMA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".chroma_db")

QUESTIONS = [
    "What is Anna Pavlovna's opinion about Napoleon?",
    "Who is Prince Vasili and what does he want?",
    "How does Pierre behave at the soirée that shocks the guests?",
    "Describe the scene where the old Count Bezukhov is dying",
    "What motivates Prince Andrei to join the army?",
]


# ============================================================
# 工具函数
# ============================================================

def chunk_text(text, size=500, overlap=100):
    """固定窗口切分 (和实验1一致)"""
    chunks = []
    start = 0
    while start < len(text):
        end = start + size
        chunks.append(text[start:end])
        start = end - overlap
    return chunks


def detect_chapter(text):
    """从 chunk 内容检测章节号"""
    match = re.search(r"CHAPTER\s+([IVXLC]+)", text)
    return match.group(1) if match else "unknown"


def embed_texts(texts, model=MODEL, batch_size=100):
    """批量 embedding"""
    all_embeddings = []
    for i in range(0, len(texts), batch_size):
        batch = texts[i:i + batch_size]
        resp = client.embeddings.create(model=model, input=batch)
        all_embeddings.extend([d.embedding for d in resp.data])
    return all_embeddings


def embed_query(text):
    """单条 embedding"""
    resp = client.embeddings.create(model=MODEL, input=[text])
    return resp.data[0].embedding


# ============================================================
# 实验 A: Chroma 基础用法
# ============================================================

def experiment_a(chunks):
    """建索引、查询、持久化"""
    print("=" * 60)
    print("实验 A: Chroma 基础用法")
    print("=" * 60)

    # --- 1. 建索引 ---
    print("\n--- 1. 建索引 ---")

    # 每次实验清理旧数据，保证可重复
    chroma_client = chromadb.PersistentClient(path=CHROMA_DIR)

    # 删除旧 collection（如果存在）
    try:
        chroma_client.delete_collection("war_and_peace")
    except Exception:
        pass

    collection = chroma_client.get_or_create_collection(
        name="war_and_peace",
        metadata={"hnsw:space": "cosine"},  # 使用余弦距离
    )

    # 准备元数据
    ids = [f"chunk_{i}" for i in range(len(chunks))]
    metadatas = []
    for i, chunk in enumerate(chunks):
        metadatas.append({
            "index": i,
            "length": len(chunk),
            "chapter": detect_chapter(chunk),
            "position": "start" if i < len(chunks) // 3
                        else "middle" if i < len(chunks) * 2 // 3
                        else "end",
        })

    # Embedding + 写入 Chroma
    print(f"  Embedding {len(chunks)} chunks...")
    t0 = time.time()
    embeddings = embed_texts(chunks)
    t_embed = time.time() - t0
    print(f"  Embedding 耗时: {t_embed:.1f}s")

    t0 = time.time()
    collection.add(
        ids=ids,
        embeddings=embeddings,
        documents=chunks,
        metadatas=metadatas,
    )
    t_index = time.time() - t0
    print(f"  写入 Chroma 耗时: {t_index:.3f}s")
    print(f"  Collection 文档数: {collection.count()}")

    # --- 2. 查询 ---
    print("\n--- 2. 查询 ---")
    q = QUESTIONS[0]
    q_vec = embed_query(q)

    t0 = time.time()
    results = collection.query(
        query_embeddings=[q_vec],
        n_results=3,
        include=["documents", "metadatas", "distances"],
    )
    t_query = time.time() - t0

    print(f"  Query: \"{q}\"")
    print(f"  查询耗时: {t_query * 1000:.1f}ms")
    print(f"  Top-3 结果:")
    for i in range(3):
        doc = results["documents"][0][i][:80].replace("\n", " ")
        dist = results["distances"][0][i]
        meta = results["metadatas"][0][i]
        # Chroma cosine 返回的是距离 (1 - similarity)
        sim = 1 - dist
        print(f"    #{i+1} sim={sim:.4f} chapter={meta['chapter']} "
              f"pos={meta['position']} \"{doc}...\"")

    # --- 3. 持久化验证 ---
    print("\n--- 3. 持久化验证 ---")
    del collection
    del chroma_client

    # 重新打开
    chroma_client2 = chromadb.PersistentClient(path=CHROMA_DIR)
    collection2 = chroma_client2.get_collection("war_and_peace")
    print(f"  重新打开后文档数: {collection2.count()}")
    print(f"  → 数据持久化成功，程序重启不丢失")

    # 再查一次验证
    results2 = collection2.query(
        query_embeddings=[q_vec],
        n_results=1,
        include=["distances"],
    )
    sim2 = 1 - results2["distances"][0][0]
    print(f"  重新查询 top-1 sim={sim2:.4f} (应和上面一致)")

    return collection2, embeddings


# ============================================================
# 实验 B: 元数据过滤
# ============================================================

def experiment_b(collection):
    """Chroma 的元数据过滤 — numpy 做不到的事"""
    print(f"\n{'=' * 60}")
    print("实验 B: 元数据过滤 — 向量数据库的独有能力")
    print("=" * 60)

    q = "Describe the scene where the old Count Bezukhov is dying"
    q_vec = embed_query(q)

    # --- 1. 不过滤 ---
    print(f"\n  Query: \"{q}\"")
    print(f"\n--- 1. 无过滤 (全局搜索) ---")
    results = collection.query(
        query_embeddings=[q_vec], n_results=3,
        include=["documents", "metadatas", "distances"],
    )
    for i in range(3):
        sim = 1 - results["distances"][0][i]
        meta = results["metadatas"][0][i]
        print(f"    #{i+1} sim={sim:.4f} chapter={meta['chapter']} pos={meta['position']}")

    # --- 2. 只搜后半部分 (临终场景应该在故事后面) ---
    print(f"\n--- 2. 过滤: 只搜 position='end' ---")
    results_end = collection.query(
        query_embeddings=[q_vec], n_results=3,
        include=["documents", "metadatas", "distances"],
        where={"position": "end"},
    )
    for i in range(min(3, len(results_end["distances"][0]))):
        sim = 1 - results_end["distances"][0][i]
        meta = results_end["metadatas"][0][i]
        doc = results_end["documents"][0][i][:80].replace("\n", " ")
        print(f"    #{i+1} sim={sim:.4f} chapter={meta['chapter']} \"{doc}...\"")

    # --- 3. 按 chunk 长度过滤 (只要长 chunk, 信息更完整) ---
    print(f"\n--- 3. 过滤: length >= 400 (只要长 chunk) ---")
    results_long = collection.query(
        query_embeddings=[q_vec], n_results=3,
        include=["documents", "metadatas", "distances"],
        where={"length": {"$gte": 400}},
    )
    for i in range(3):
        sim = 1 - results_long["distances"][0][i]
        meta = results_long["metadatas"][0][i]
        print(f"    #{i+1} sim={sim:.4f} chapter={meta['chapter']} length={meta['length']}")

    # --- 4. 组合过滤 ---
    print(f"\n--- 4. 组合过滤: position='end' AND length >= 400 ---")
    results_combo = collection.query(
        query_embeddings=[q_vec], n_results=3,
        include=["documents", "metadatas", "distances"],
        where={"$and": [
            {"position": "end"},
            {"length": {"$gte": 400}},
        ]},
    )
    for i in range(min(3, len(results_combo["distances"][0]))):
        sim = 1 - results_combo["distances"][0][i]
        meta = results_combo["metadatas"][0][i]
        print(f"    #{i+1} sim={sim:.4f} chapter={meta['chapter']} length={meta['length']}")

    print(f"\n  观察:")
    print(f"    - 过滤后的 top-1 sim 和无过滤的相比如何?")
    print(f"    - 如果答案确实在后半部分，过滤应该提高精度 (噪音变少)")
    print(f"    - 如果答案不在过滤范围内，反而会漏掉 — 过滤是双刃剑")
    print(f"    - numpy 要实现同样的过滤: 手动维护 metadata dict + 先过滤再算相似度")


# ============================================================
# 实验 C: 性能对比 — numpy vs Chroma
# ============================================================

def experiment_c(chunks, embeddings):
    """不同数据量下 numpy vs Chroma 检索延迟"""
    print(f"\n{'=' * 60}")
    print("实验 C: 性能对比 — numpy vs Chroma")
    print("=" * 60)

    q_vec = np.array(embed_query(QUESTIONS[0]))
    emb_array = np.array(embeddings)

    # 不同数据量: 取前 N 个 chunk
    sizes = [50, 100, 200, len(chunks)]

    print(f"\n  {'数据量':>8} {'numpy':>12} {'Chroma':>12} {'差距':>8}")
    print(f"  {'─' * 44}")

    for n in sizes:
        # numpy: 暴力搜
        sub_vecs = emb_array[:n]
        times_np = []
        for _ in range(20):
            t0 = time.time()
            sims = sub_vecs @ q_vec / (
                np.linalg.norm(sub_vecs, axis=1) * np.linalg.norm(q_vec)
            )
            np.argsort(sims)[::-1][:3]
            times_np.append(time.time() - t0)
        avg_np = np.median(times_np) * 1000

        # Chroma: 索引搜
        chroma_client = chromadb.PersistentClient(path=CHROMA_DIR)
        coll = chroma_client.get_collection("war_and_peace")
        times_cr = []
        for _ in range(20):
            t0 = time.time()
            coll.query(
                query_embeddings=[q_vec.tolist()],
                n_results=3,
                # 用 where 限制只搜前 n 个 chunk
                where={"index": {"$lt": n}},
            )
            times_cr.append(time.time() - t0)
        avg_cr = np.median(times_cr) * 1000

        ratio = avg_cr / avg_np if avg_np > 0 else float("inf")
        print(f"  {n:>8} {avg_np:>10.2f}ms {avg_cr:>10.2f}ms {ratio:>7.1f}x")

    print(f"\n  观察:")
    print(f"    - 475 个向量，numpy 和 Chroma 谁快?")
    print(f"    - Chroma 的开销来自哪里? (提示: 不是算法，是...)")
    print(f"    - 在什么量级下 Chroma 才开始有优势?")


# ============================================================
# 主函数
# ============================================================

def main():
    with open(BOOK_PATH) as f:
        text = f.read()
    print(f"文本大小: {len(text)} 字符")

    chunks = chunk_text(text, size=500, overlap=100)
    print(f"切分: {len(chunks)} chunks (500字符, 100 overlap)")

    # 实验 A: 基础用法
    collection, embeddings = experiment_a(chunks)

    # 实验 B: 元数据过滤
    experiment_b(collection)

    # 实验 C: 性能对比
    experiment_c(chunks, embeddings)

    print(f"\n{'=' * 60}")
    print("思考题:")
    print("  1. Chroma 返回的是 distance 不是 similarity, 为什么?")
    print("  2. 元数据过滤是先过滤再搜，还是先搜再过滤? 有什么区别?")
    print("  3. 什么场景下你会选 numpy? 什么场景选 Chroma?")
    print(f"{'=' * 60}")


if __name__ == "__main__":
    main()
