"""
周6 Day3 穿插: Embedding 批量调用优化

问题: embed_texts 里的 batch_size 参数到底有什么影响?

实验设计:
- 同样 525 个 chunk, batch_size = 1 / 10 / 50 / 100 / 525(全量)
- 每组跑 3 次取中位数
- 测量: 总耗时, 请求次数, 每请求平均耗时, 吞吐 (chunks/s)

关键变量: batch_size
控制变量: 相同文本, 相同模型, 不用缓存

预估成本: ~$0.01 (5组 × 3次 × 525 chunks embedding)
注意: batch_size=1 要发 525 个请求, 可能要 2-3 分钟
"""
import numpy as np
from openai import OpenAI
import os
import time

OFOX_API_KEY = os.environ.get("OFOX_API_KEY", "")
client = OpenAI(api_key=OFOX_API_KEY, base_url="https://api.ofox.io/v1")
MODEL = "text-embedding-3-small"

WEEK5_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "week5")
BOOK_PATH = os.path.join(WEEK5_DIR, "book_50k.txt")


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


def embed_with_batch_size(texts, batch_size):
    """用指定 batch_size 做 embedding, 返回 (结果, 请求次数, 每批耗时列表)"""
    all_embeddings = []
    batch_times = []
    num_requests = 0

    for i in range(0, len(texts), batch_size):
        batch = texts[i:i + batch_size]
        t0 = time.time()
        resp = client.embeddings.create(model=MODEL, input=batch)
        batch_times.append(time.time() - t0)
        all_embeddings.extend([d.embedding for d in resp.data])
        num_requests += 1

    return np.array(all_embeddings), num_requests, batch_times


def main():
    # 加载 + 切分
    with open(BOOK_PATH) as f:
        text = f.read()
    chunks = chunk_recursive(text, max_size=500)
    print(f"文档: {len(text)} 字符, {len(chunks)} chunks")
    print(f"平均 chunk 大小: {np.mean([len(c) for c in chunks]):.0f} 字符")

    batch_sizes = [1, 10, 50, 100, len(chunks)]
    num_runs = 3

    print(f"\n{'=' * 70}")
    print(f"Embedding 批量调用对比 ({len(chunks)} chunks × {num_runs} runs)")
    print(f"{'=' * 70}")

    all_stats = []

    for bs in batch_sizes:
        label = f"batch={bs}" if bs < len(chunks) else f"batch=ALL({bs})"
        num_requests = (len(chunks) + bs - 1) // bs
        print(f"\n--- {label} ({num_requests} 请求) ---")

        run_times = []
        for run in range(num_runs):
            t0 = time.time()
            result, n_req, batch_times = embed_with_batch_size(chunks, bs)
            total = time.time() - t0

            run_times.append(total)
            avg_batch = np.mean(batch_times)
            print(f"  run {run+1}: {total:.1f}s total, "
                  f"{n_req} reqs, {avg_batch*1000:.0f}ms/req, "
                  f"{len(chunks)/total:.0f} chunks/s")

        median_time = np.median(run_times)
        throughput = len(chunks) / median_time

        all_stats.append({
            "batch_size": bs,
            "num_requests": num_requests,
            "median_time": median_time,
            "throughput": throughput,
        })

        print(f"  中位数: {median_time:.1f}s, 吞吐: {throughput:.0f} chunks/s")

    # === 汇总对比 ===
    print(f"\n{'=' * 70}")
    print("汇总对比")
    print(f"{'=' * 70}")

    print(f"\n  {'batch':>8} {'请求数':>6} {'总耗时':>8} {'吞吐':>12} {'vs batch=1':>10}")
    print(f"  {'─' * 48}")
    baseline = all_stats[0]["median_time"]
    for s in all_stats:
        bs_label = str(s["batch_size"]) if s["batch_size"] < len(chunks) else "ALL"
        speedup = baseline / s["median_time"]
        print(f"  {bs_label:>8} {s['num_requests']:>6} {s['median_time']:>7.1f}s "
              f"{s['throughput']:>9.0f} ch/s {speedup:>9.1f}x")

    # 请求开销分析
    print(f"\n  请求开销分析:")
    if len(all_stats) >= 2:
        # batch=1 的每请求时间 ≈ 网络开销 + 计算时间(1 chunk)
        # batch=ALL 的每请求时间 ≈ 网络开销 + 计算时间(all chunks)
        per_req_1 = all_stats[0]["median_time"] / all_stats[0]["num_requests"]
        per_req_all = all_stats[-1]["median_time"] / all_stats[-1]["num_requests"]
        overhead_per_req = per_req_1 - (per_req_all - per_req_1 * 0)  # 近似
        print(f"    batch=1 每请求: {per_req_1*1000:.0f}ms")
        print(f"    batch=ALL 每请求: {per_req_all*1000:.0f}ms")
        print(f"    batch=1 总网络开销: ~{all_stats[0]['median_time'] - all_stats[-1]['median_time']:.1f}s "
              f"({all_stats[0]['num_requests']} 次请求的额外开销)")

    print(f"\n{'=' * 70}")
    print("观察要点:")
    print("  1. batch_size 从 1→ALL, 总耗时降了多少倍? 请求数降了多少倍?")
    print("  2. 耗时的下降和请求数的下降成比例吗? 为什么?")
    print("  3. batch=50 和 batch=100 差距大吗? 有没有边际递减?")
    print("  4. 每请求平均耗时 (ms/req) 随 batch_size 怎么变?")
    print("  5. 生产环境你会选多大的 batch_size? 考虑什么因素?")
    print(f"{'=' * 70}")


if __name__ == "__main__":
    main()
