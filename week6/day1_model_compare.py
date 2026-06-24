"""
周6 Day1 实验2: Embedding 模型对比 + 维度缩减

对比:
- text-embedding-3-small (1536维, $0.02/1M tokens)
- text-embedding-3-large (3072维, $0.13/1M tokens)
- text-embedding-3-large + dimensions 降维 (256/512/1024)

测试维度: 检索准确率、延迟、成本
测试材料: War and Peace 100k 切片，10 个精心设计的问题

预估成本: ~$0.05 (多次 embedding 100k 文本)
"""
import numpy as np
from openai import OpenAI
import os
import time
import json

OFOX_API_KEY = os.environ.get("OFOX_API_KEY", "")
client = OpenAI(api_key=OFOX_API_KEY, base_url="https://api.ofox.io/v1")

DATA_DIR = os.path.dirname(os.path.abspath(__file__))
WEEK5_DIR = os.path.join(os.path.dirname(DATA_DIR), "week5")

# 切分参数 (和周5一致)
CHUNK_SIZE = 2000
CHUNK_OVERLAP = 200
TOP_K = 5

# 测试问题 — 从简单定位到需要语义理解的
# 设计原则: 覆盖不同难度，让模型差异显现
QUESTIONS = [
    # 简单: 关键词直接命中
    {
        "q": "What is Anna Pavlovna's opinion about Napoleon?",
        "hint": "Opening scene, strong negative stance",
    },
    # 简单: 人名定位
    {
        "q": "Who is Prince Vasili and what does he want?",
        "hint": "Political figure, scheming about inheritance",
    },
    # 中等: 需要理解场景
    {
        "q": "How does Pierre behave at the soirée that shocks the guests?",
        "hint": "Socially awkward, defends Napoleon",
    },
    # 中等: 情感理解
    {
        "q": "What is the relationship between Princess Marya and her father?",
        "hint": "Fear and duty, strict father",
    },
    # 中等: 事件检索
    {
        "q": "Describe the scene where the old Count Bezukhov is dying",
        "hint": "Deathbed, fight over inheritance/portfolio",
    },
    # 难: 主题性问题 (答案分散在多处)
    {
        "q": "How does Tolstoy portray high society's hypocrisy?",
        "hint": "Multiple examples across chapters",
    },
    # 难: 改写/同义词
    {
        "q": "Which character struggles with finding meaning in life?",
        "hint": "Pierre's existential crisis",
    },
    # 难: 推理性
    {
        "q": "What motivates Prince Andrei to join the army?",
        "hint": "Dissatisfaction with society life, glory",
    },
    # 边界: 不在文本中
    {
        "q": "What happens at the Battle of Borodino?",
        "hint": "Likely NOT in 100k slice (comes much later)",
    },
    # 边界: 很短的问题
    {
        "q": "Napoleon",
        "hint": "Single word, tests how model handles short queries",
    },
]


def chunk_document(text, chunk_size=CHUNK_SIZE, overlap=CHUNK_OVERLAP):
    """固定窗口切分"""
    chunks = []
    start = 0
    while start < len(text):
        end = start + chunk_size
        chunks.append({"text": text[start:end], "start": start, "end": min(end, len(text))})
        start = end - overlap
    return chunks


def embed_texts(texts, model, dimensions=None, batch_size=100):
    """批量 embedding，支持 dimensions 参数"""
    all_embeddings = []
    for i in range(0, len(texts), batch_size):
        batch = texts[i:i + batch_size]
        kwargs = {"model": model, "input": batch}
        if dimensions:
            kwargs["dimensions"] = dimensions
        resp = client.embeddings.create(**kwargs)
        all_embeddings.extend([d.embedding for d in resp.data])
    return np.array(all_embeddings)


def search(query_vec, chunk_vecs, top_k=TOP_K):
    """余弦相似度检索"""
    # 归一化
    q_norm = query_vec / np.linalg.norm(query_vec)
    c_norms = chunk_vecs / np.linalg.norm(chunk_vecs, axis=1, keepdims=True)
    sims = c_norms @ q_norm
    top_idx = np.argsort(sims)[::-1][:top_k]
    return top_idx, sims[top_idx]


def main():
    # 加载文档
    book_path = os.path.join(WEEK5_DIR, "book_100k.txt")
    if not os.path.exists(book_path):
        print(f"错误: 找不到 {book_path}")
        print("请先确认 week5 的测试文件存在")
        return

    with open(book_path, "r", encoding="utf-8") as f:
        book_text = f.read()

    chunks = chunk_document(book_text)
    chunk_texts = [c["text"] for c in chunks]
    print(f"文档: book_100k.txt ({len(book_text):,} 字符)")
    print(f"切分: {len(chunks)} 个 chunk (size={CHUNK_SIZE}, overlap={CHUNK_OVERLAP})")

    # 模型配置
    configs = [
        {"name": "small-1536", "model": "text-embedding-3-small", "dims": None},
        {"name": "large-3072", "model": "text-embedding-3-large", "dims": None},
        {"name": "large-1024", "model": "text-embedding-3-large", "dims": 1024},
        {"name": "large-512",  "model": "text-embedding-3-large", "dims": 512},
        {"name": "large-256",  "model": "text-embedding-3-large", "dims": 256},
    ]

    # 每种配置: embedding 所有 chunks + 所有 queries，记录延迟和检索结果
    results = {}

    for cfg in configs:
        name = cfg["name"]
        print(f"\n{'=' * 60}")
        print(f"配置: {name} (model={cfg['model']}, dims={cfg['dims'] or 'full'})")
        print(f"{'=' * 60}")

        # Embed chunks
        t0 = time.time()
        chunk_vecs = embed_texts(chunk_texts, cfg["model"], cfg["dims"])
        embed_time = time.time() - t0
        print(f"  Chunk embedding: {chunk_vecs.shape}, 耗时 {embed_time:.2f}s")

        # Embed queries
        query_texts = [q["q"] for q in QUESTIONS]
        t0 = time.time()
        query_vecs = embed_texts(query_texts, cfg["model"], cfg["dims"])
        query_time = time.time() - t0
        print(f"  Query embedding: {query_vecs.shape}, 耗时 {query_time:.3f}s")

        # 检索每个问题
        config_results = []
        for i, q in enumerate(QUESTIONS):
            top_idx, sims = search(query_vecs[i], chunk_vecs)
            config_results.append({
                "question": q["q"],
                "hint": q["hint"],
                "top_indices": top_idx.tolist(),
                "top_sims": sims.tolist(),
                "top1_preview": chunks[top_idx[0]]["text"][:100].replace("\n", " "),
            })

        results[name] = {
            "embed_time_sec": round(embed_time, 3),
            "query_time_sec": round(query_time, 3),
            "vector_dims": chunk_vecs.shape[1],
            "queries": config_results,
        }

        # 打印 top-1 摘要
        print(f"\n  检索结果 (top-1):")
        for i, qr in enumerate(config_results):
            print(f"    Q{i+1}: sim={qr['top_sims'][0]:.4f} chunk[{qr['top_indices'][0]}] | {qr['top1_preview'][:60]}...")

    # === 对比分析 ===
    print(f"\n{'=' * 60}")
    print("对比分析")
    print(f"{'=' * 60}")

    # 延迟对比
    print(f"\n延迟对比 ({len(chunks)} chunks embedding):")
    print(f"  {'配置':<12} {'维度':>6} {'Chunk耗时':>10} {'Query耗时':>10}")
    print(f"  {'─' * 42}")
    for cfg in configs:
        r = results[cfg["name"]]
        print(f"  {cfg['name']:<12} {r['vector_dims']:>6} {r['embed_time_sec']:>9.2f}s {r['query_time_sec']:>9.3f}s")

    # 成本对比
    print(f"\n成本对比 (embedding {len(book_text)//4:,} tokens):")
    print(f"  {'配置':<12} {'单价/1M tokens':>15} {'本次成本':>10}")
    print(f"  {'─' * 40}")
    tokens = len(book_text) // 4
    prices = {"small": 0.02, "large": 0.13}
    for cfg in configs:
        price = prices["small"] if "small" in cfg["name"] else prices["large"]
        cost = tokens / 1_000_000 * price
        print(f"  {cfg['name']:<12} ${price:>13} ${cost:>9.5f}")

    # 检索一致性 — 各配置的 top-1 chunk index 是否相同
    print(f"\n检索一致性 (top-1 chunk index):")
    print(f"  {'Question':<6}", end="")
    for cfg in configs:
        print(f" {cfg['name']:>11}", end="")
    print()
    print(f"  {'─' * 68}")

    agreement_count = 0
    total_questions = len(QUESTIONS)

    for i in range(len(QUESTIONS)):
        print(f"  Q{i+1:<5}", end="")
        indices = []
        for cfg in configs:
            idx = results[cfg["name"]]["queries"][i]["top_indices"][0]
            indices.append(idx)
            print(f" {idx:>11}", end="")
        # 检查是否全部一致
        if len(set(indices)) == 1:
            print("  ✓", end="")
            agreement_count += 1
        else:
            print("  ✗ 不一致", end="")
        print()

    print(f"\n  一致率: {agreement_count}/{total_questions} ({agreement_count/total_questions*100:.0f}%)")

    # top-5 重叠率
    print(f"\n检索一致性 (top-5 重叠率 vs small-1536 基线):")
    baseline = "small-1536"
    print(f"  {'配置':<12} {'平均重叠':>8} {'最低重叠':>8}")
    print(f"  {'─' * 30}")
    for cfg in configs:
        if cfg["name"] == baseline:
            continue
        overlaps = []
        for i in range(len(QUESTIONS)):
            base_set = set(results[baseline]["queries"][i]["top_indices"])
            comp_set = set(results[cfg["name"]]["queries"][i]["top_indices"])
            overlap = len(base_set & comp_set) / TOP_K
            overlaps.append(overlap)
        print(f"  {cfg['name']:<12} {np.mean(overlaps):>7.0%} {min(overlaps):>7.0%}")

    # 保存完整结果
    out_path = os.path.join(DATA_DIR, "day1_model_compare_results.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2)
    print(f"\n结果已保存: {out_path}")

    # 关键结论提示
    print(f"\n{'=' * 60}")
    print("思考题:")
    print("  1. large 相比 small 的 top-1 相似度分数是否更高? 这说明什么?")
    print("  2. 降维到 256 时检索质量下降了多少? 值得用 large 降维代替 small 吗?")
    print("  3. 延迟差距和成本差距哪个更显著? 生产环境该怎么选?")
    print("  4. 单词 query ('Napoleon') 各模型表现有差异吗?")
    print(f"{'=' * 60}")


if __name__ == "__main__":
    main()
