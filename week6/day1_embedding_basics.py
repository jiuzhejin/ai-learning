"""
周6 Day1 实验1: Embedding 基础 — 向量表示与相似度度量

目标:
1. 理解 embedding 是什么 — 文本变成向量后，语义关系变成几何关系
2. 对比三种相似度度量: 余弦相似度 vs 欧式距离 vs 点积
3. 观察 embedding 的语义特性: 同义词近、反义词远、无关词更远

预估成本: ~$0.001 (几十个短文本 embedding)
"""
import numpy as np
from openai import OpenAI
import os

OFOX_API_KEY = os.environ.get("OFOX_API_KEY", "")
client = OpenAI(api_key=OFOX_API_KEY, base_url="https://api.ofox.io/v1")
MODEL = "text-embedding-3-small"


def get_embeddings(texts):
    """批量获取 embedding"""
    resp = client.embeddings.create(model=MODEL, input=texts)
    return {text: np.array(d.embedding) for text, d in zip(texts, resp.data)}


def cosine_similarity(a, b):
    """余弦相似度: 只看方向，忽略长度"""
    return np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b))


def euclidean_distance(a, b):
    """欧式距离: 直线距离，长度和方向都影响"""
    return np.linalg.norm(a - b)


def dot_product(a, b):
    """点积: 方向+长度的综合"""
    return np.dot(a, b)


def main():
    # === 实验 A: 语义关系 → 向量距离 ===
    print("=" * 60)
    print("实验 A: 语义关系如何映射为向量距离")
    print("=" * 60)

    # 基准句子 + 不同语义关系的句子
    sentences = [
        # 基准
        "The cat sat on the mat",
        # 同义改写 (应该最近)
        "A cat was sitting on a rug",
        # 相关但不同 (中等距离)
        "The dog lay on the carpet",
        # 同主题不同意思
        "Cats are popular pets worldwide",
        # 完全无关
        "The stock market crashed yesterday",
        # 语义相反
        "The cat jumped off the mat",
    ]

    labels = ["基准", "同义改写", "相关动物", "同主题", "完全无关", "语义相反"]

    print(f"\n基准句: \"{sentences[0]}\"")
    print(f"{'─' * 55}")

    embeddings = get_embeddings(sentences)
    base_vec = embeddings[sentences[0]]

    print(f"\n向量维度: {base_vec.shape[0]}")
    print(f"向量范数 (L2): {np.linalg.norm(base_vec):.4f}")
    print(f"  → OpenAI embedding 返回的向量已经归一化 (范数≈1)")

    print(f"\n{'对比句':<10} {'余弦相似度':>10} {'欧式距离':>10} {'点积':>10}")
    print(f"{'─' * 50}")

    for i in range(1, len(sentences)):
        vec = embeddings[sentences[i]]
        cos = cosine_similarity(base_vec, vec)
        euc = euclidean_distance(base_vec, vec)
        dot = dot_product(base_vec, vec)
        print(f"{labels[i]:<10} {cos:>10.4f} {euc:>10.4f} {dot:>10.4f}")

    print(f"\n观察:")
    print(f"  1. 余弦相似度和点积几乎一样 — 因为 OpenAI 返回单位向量 (norm=1)")
    print(f"  2. 欧式距离 = sqrt(2 - 2*cosine) — 归一化向量三者等价")
    print(f"  3. 排序是否符合语义直觉? 同义改写 > 相关 > 同主题 > 无关?")

    # === 实验 B: 归一化验证 ===
    print(f"\n{'=' * 60}")
    print("实验 B: 归一化验证 — 三种度量是否等价")
    print("=" * 60)

    # 验证所有向量的范数
    norms = [np.linalg.norm(embeddings[s]) for s in sentences]
    print(f"\n所有向量范数: {[f'{n:.6f}' for n in norms]}")
    print(f"最大偏差: {max(abs(n - 1.0) for n in norms):.8f}")
    print(f"→ 全部接近 1.0，证实 OpenAI 返回归一化向量")

    # 证明等价关系: euclidean = sqrt(2 - 2*cosine)
    print(f"\n验证 euclidean = sqrt(2 - 2*cosine):")
    for i in range(1, 4):
        vec = embeddings[sentences[i]]
        cos = cosine_similarity(base_vec, vec)
        euc_actual = euclidean_distance(base_vec, vec)
        euc_from_cos = np.sqrt(2 - 2 * cos)
        print(f"  {labels[i]}: 实际={euc_actual:.6f}, 公式={euc_from_cos:.6f}, 差={abs(euc_actual - euc_from_cos):.10f}")

    print(f"\n结论: 归一化向量下，三种度量完全等价，排序结果相同")
    print(f"       实际使用中选余弦相似度 (直觉好理解) 或点积 (计算最快)")

    # === 实验 C: Embedding 不能做什么 ===
    print(f"\n{'=' * 60}")
    print("实验 C: Embedding 的局限 — 不捕捉什么")
    print("=" * 60)

    # 否定
    negation_pairs = [
        ("I love this movie", "I hate this movie"),
        ("The service was excellent", "The service was terrible"),
    ]
    print(f"\n否定测试 (相反含义，embedding 能区分吗?):")
    for pos, neg in negation_pairs:
        embs = get_embeddings([pos, neg])
        sim = cosine_similarity(embs[pos], embs[neg])
        print(f"  \"{pos}\" vs \"{neg}\"")
        print(f"  相似度: {sim:.4f} — {'⚠️ 很高! embedding 不善于区分否定' if sim > 0.8 else '能区分'}")

    # 词序
    order_pairs = [
        ("the dog bit the man", "the man bit the dog"),
        ("A is better than B", "B is better than A"),
    ]
    print(f"\n词序测试 (顺序不同含义不同，embedding 能区分吗?):")
    for s1, s2 in order_pairs:
        embs = get_embeddings([s1, s2])
        sim = cosine_similarity(embs[s1], embs[s2])
        print(f"  \"{s1}\" vs \"{s2}\"")
        print(f"  相似度: {sim:.4f} — {'⚠️ 很高! embedding 不善于区分词序' if sim > 0.85 else '能区分'}")

    # === 实验 D: 检索场景模拟 ===
    print(f"\n{'=' * 60}")
    print("实验 D: 检索场景 — query 和 document 的语义匹配")
    print("=" * 60)

    query = "How to handle errors in Python?"
    documents = [
        "Python try-except blocks catch exceptions and prevent crashes. Use finally for cleanup.",
        "Error handling in JavaScript uses try-catch syntax similar to other languages.",
        "Python was created by Guido van Rossum in 1991 at CWI in the Netherlands.",
        "Exception handling best practices: catch specific exceptions, don't use bare except.",
        "The Python documentation recommends EAFP (Easier to Ask Forgiveness than Permission).",
    ]
    doc_labels = ["Python异常(直接相关)", "JS错误处理(跨语言)", "Python历史(同主题无关)", "最佳实践(高度相关)", "EAFP原则(间接相关)"]

    all_texts = [query] + documents
    embs = get_embeddings(all_texts)
    query_vec = embs[query]

    print(f"\nQuery: \"{query}\"")
    print(f"\n{'文档':<25} {'相似度':>8} {'排名'}")
    print(f"{'─' * 45}")

    scores = []
    for i, (doc, label) in enumerate(zip(documents, doc_labels)):
        sim = cosine_similarity(query_vec, embs[doc])
        scores.append((sim, label, doc))

    scores.sort(reverse=True)
    for rank, (sim, label, doc) in enumerate(scores, 1):
        print(f"  #{rank} {label:<22} {sim:.4f}  {doc[:40]}...")

    print(f"\n观察: 排序是否合理? 跨语言的 JS 文档排在哪里?")
    print(f"  → embedding 检索是语义匹配，不是关键词匹配")
    print(f"  → '错误处理' 的语义跨越了语言边界")


if __name__ == "__main__":
    main()
