"""
周6 Day1 穿插: 语义缓存 (Semantic Cache)

传统缓存: 精确匹配 key (hash)
语义缓存: 相似 query 命中同一缓存 (embedding + 相似度阈值)

实验:
1. 构建一个最简语义缓存 (dict + numpy)
2. 测试不同阈值下的命中率和误命中率
3. 讨论: 阈值设太高→缓存没用，设太低→答非所问

预估成本: ~$0.01 (少量 embedding + 几次 LLM 调用)
"""
import numpy as np
from openai import OpenAI
import anthropic
import os
import time

OFOX_API_KEY = os.environ.get("OFOX_API_KEY", "")

openai_client = OpenAI(api_key=OFOX_API_KEY, base_url="https://api.ofox.io/v1")
claude_client = anthropic.Anthropic(api_key=OFOX_API_KEY, base_url="https://api.ofox.io/anthropic")

EMBED_MODEL = "text-embedding-3-small"
LLM_MODEL = "claude-haiku-4-5-20241022"  # 用 Haiku 省钱


class SemanticCache:
    """最简语义缓存: embedding 向量 + 余弦相似度"""

    def __init__(self, threshold=0.90):
        self.threshold = threshold
        self.entries = []  # [{query, embedding, answer, timestamp}]

    def _embed(self, text):
        resp = openai_client.embeddings.create(model=EMBED_MODEL, input=text)
        return np.array(resp.data[0].embedding)

    def _cosine(self, a, b):
        return np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b))

    def get(self, query):
        """查询缓存，返回 (hit, answer, similarity) 或 (miss, None, best_sim)"""
        query_vec = self._embed(query)

        best_sim = 0.0
        best_entry = None

        for entry in self.entries:
            sim = self._cosine(query_vec, entry["embedding"])
            if sim > best_sim:
                best_sim = sim
                best_entry = entry

        if best_sim >= self.threshold and best_entry:
            return True, best_entry["answer"], best_sim, best_entry["query"]

        return False, None, best_sim, best_entry["query"] if best_entry else None

    def put(self, query, answer):
        """写入缓存"""
        embedding = self._embed(query)
        self.entries.append({
            "query": query,
            "embedding": embedding,
            "answer": answer,
            "timestamp": time.time(),
        })

    def size(self):
        return len(self.entries)


def ask_llm(question):
    """调用 LLM 回答问题"""
    resp = claude_client.messages.create(
        model=LLM_MODEL,
        max_tokens=200,
        messages=[{"role": "user", "content": question}],
    )
    return resp.content[0].text


def main():
    print("=" * 60)
    print("语义缓存实验")
    print("=" * 60)

    # === 阶段1: 构建缓存 ===
    print("\n--- 阶段1: 写入种子问题 ---")

    seed_questions = [
        "How do I read a file in Python?",
        "What is a REST API?",
        "How to sort a list in JavaScript?",
        "Explain what Docker does",
        "What is the difference between GET and POST?",
    ]

    cache = SemanticCache(threshold=0.88)

    for q in seed_questions:
        print(f"\n  Q: {q}")
        answer = ask_llm(q)
        cache.put(q, answer)
        print(f"  A: {answer[:80]}...")

    print(f"\n缓存大小: {cache.size()}")

    # === 阶段2: 测试查询 ===
    print(f"\n{'=' * 60}")
    print("--- 阶段2: 测试不同程度的改写 ---")
    print(f"阈值: {cache.threshold}")
    print(f"{'=' * 60}")

    test_queries = [
        # 高度相似 (应该命中)
        ("How to read a file using Python?", "同义改写", True),
        ("Python file reading", "关键词缩写", True),
        ("How can I open and read a text file in Python?", "扩展改写", True),
        # 相关但不同 (不应命中)
        ("How to write a file in Python?", "读→写", False),
        ("How to read a file in Java?", "Python→Java", False),
        # 完全不同 (不应命中)
        ("What is machine learning?", "无关话题", False),
        # 边界情况
        ("What's a RESTful API?", "REST→RESTful", True),
        ("Explain REST API", "换句式", True),
        ("How to make an API call?", "相关但不同", False),
    ]

    print(f"\n{'Query':<45} {'期望':>4} {'结果':>4} {'相似度':>7} {'命中源'}")
    print(f"{'─' * 95}")

    correct = 0
    for query, label, expected_hit in test_queries:
        hit, answer, sim, matched_query = cache.get(query)
        is_correct = (hit == expected_hit)
        correct += is_correct

        status = "HIT" if hit else "MISS"
        expect = "HIT" if expected_hit else "MISS"
        mark = "✓" if is_correct else "✗"

        matched_short = (matched_query[:25] + "...") if matched_query and len(matched_query) > 28 else (matched_query or "")
        print(f"  {mark} {query:<42} {expect:>4} {status:>4} {sim:>6.3f}  ← {matched_short}")

    print(f"\n准确率: {correct}/{len(test_queries)} ({correct/len(test_queries)*100:.0f}%)")

    # === 阶段3: 阈值扫描 ===
    print(f"\n{'=' * 60}")
    print("--- 阶段3: 阈值扫描 ---")
    print(f"{'=' * 60}")
    print(f"\n不同阈值下的命中/误命中情况:")
    print(f"  {'阈值':>6} {'正确命中':>8} {'正确拒绝':>8} {'误命中':>6} {'漏命中':>6} {'准确率':>6}")
    print(f"  {'─' * 50}")

    for threshold in [0.80, 0.85, 0.88, 0.90, 0.92, 0.95]:
        cache.threshold = threshold
        true_pos = 0  # 应该命中且命中
        true_neg = 0  # 应该不命中且没命中
        false_pos = 0  # 不应命中但命中了 (答非所问!)
        false_neg = 0  # 应该命中但没命中 (缓存没用)

        for query, _, expected_hit in test_queries:
            hit, _, _, _ = cache.get(query)
            if expected_hit and hit:
                true_pos += 1
            elif not expected_hit and not hit:
                true_neg += 1
            elif not expected_hit and hit:
                false_pos += 1
            else:
                false_neg += 1

        total = len(test_queries)
        accuracy = (true_pos + true_neg) / total
        print(f"  {threshold:>6.2f} {true_pos:>8} {true_neg:>8} {false_pos:>6} {false_neg:>6} {accuracy:>5.0%}")

    # === 总结 ===
    print(f"\n{'=' * 60}")
    print("语义缓存关键认知")
    print(f"{'=' * 60}")
    print("""
  1. 阈值是精度 vs 命中率的 tradeoff
     - 太高 (>0.95): 几乎只有完全相同的问题才命中，缓存没什么用
     - 太低 (<0.85): 相关但不同的问题也命中，答非所问
     - 甜点区: 0.88-0.92，取决于场景容错度

  2. 语义缓存适用场景
     - ✅ 客服/FAQ: 用户问法多样但意图有限
     - ✅ 文档问答: 类似问题反复出现
     - ❌ 代码生成: 微小差异导致完全不同的输出
     - ❌ 需要实时数据的场景

  3. 工程考量
     - 每次查询需要一次 embedding API 调用 (延迟 + 成本)
     - 缓存条目增多后检索变慢 (需要向量数据库)
     - 缓存失效: TTL + 主动更新
""")


if __name__ == "__main__":
    main()
