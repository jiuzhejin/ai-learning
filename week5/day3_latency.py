"""
周5 Day3 实验1: 长上下文 TTFT 随文档大小的变化
同一个问题，不同文档大小，观察 TTFT 和总耗时的关系

预估成本: ~$0.50 (10k + 50k + 100k 各 1 次, Sonnet)
"""
import anthropic
import os
import time
import json

OFOX_API_KEY = os.environ.get("OFOX_API_KEY", "")
OFOX_BASE_URL = os.environ.get("OFOX_BASE_URL", "https://api.ofox.io/anthropic")

client = anthropic.Anthropic(api_key=OFOX_API_KEY, base_url=OFOX_BASE_URL)
MODEL = "claude-sonnet-4-6-20250627"

DATA_DIR = os.path.dirname(os.path.abspath(__file__))

# 控制变量: 同一个问题，所有切片都能回答（开头内容）
QUESTION = "In the opening scene at Anna Pavlovna's soirée, what specific political topic does she raise, and what is her stance on it?"


def load_book(size_name):
    path = os.path.join(DATA_DIR, f"book_{size_name}.txt")
    with open(path, "r", encoding="utf-8") as f:
        return f.read()


def measure_once(book_text, size_name):
    """单次测量: TTFT + 总耗时 + token 数"""
    start = time.time()
    ttft = None
    chunks = []

    with client.messages.stream(
        model=MODEL,
        max_tokens=512,
        messages=[{
            "role": "user",
            "content": f"""Below is the content of a book:

<book>
{book_text}
</book>

Answer the following question based ONLY on the book content above.
Be concise (3-5 sentences).

Question: {QUESTION}"""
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

    # 成本
    cost = input_tokens / 1_000_000 * 3 + output_tokens / 1_000_000 * 15

    return {
        "size": size_name,
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "ttft_sec": round(ttft, 3) if ttft else None,
        "total_sec": round(total, 2),
        "cost": round(cost, 4),
        "answer_preview": answer[:200],
    }


def main():
    print("=== 实验1: 长上下文 TTFT vs 文档大小 ===\n")
    print(f"问题: {QUESTION[:60]}...")
    print(f"模型: {MODEL}")
    print()

    sizes = ["10k", "50k", "100k"]
    results = []
    total_cost = 0

    for size in sizes:
        print(f"--- {size} ---")
        book = load_book(size)
        est_tokens = len(book) // 4
        print(f"  文档字符数: {len(book):,}  预估 tokens: ~{est_tokens:,}")

        result = measure_once(book, size)
        results.append(result)
        total_cost += result["cost"]

        print(f"  TTFT:     {result['ttft_sec']}s")
        print(f"  总耗时:   {result['total_sec']}s")
        print(f"  tokens:   in={result['input_tokens']:,}  out={result['output_tokens']}")
        print(f"  成本:     ${result['cost']}")
        print(f"  回答:     {result['answer_preview'][:100]}...")
        print()

    # 汇总
    print("=" * 60)
    print("汇总")
    print("=" * 60)
    print(f"{'大小':<8} {'Input Tokens':>14} {'TTFT(s)':>10} {'总耗时(s)':>10} {'成本':>10}")
    print("-" * 55)
    for r in results:
        print(f"{r['size']:<8} {r['input_tokens']:>14,} {r['ttft_sec']:>10} {r['total_sec']:>10} ${r['cost']:>8}")

    # 倍数分析
    if len(results) >= 2:
        base = results[0]
        print(f"\n以 {base['size']} 为基准:")
        for r in results[1:]:
            tok_ratio = r["input_tokens"] / base["input_tokens"]
            ttft_ratio = r["ttft_sec"] / base["ttft_sec"] if base["ttft_sec"] else 0
            total_ratio = r["total_sec"] / base["total_sec"] if base["total_sec"] else 0
            print(f"  {r['size']}: tokens {tok_ratio:.1f}x → TTFT {ttft_ratio:.1f}x, 总耗时 {total_ratio:.1f}x")

    print(f"\n总成本: ${total_cost:.4f}")

    # 保存
    out_path = os.path.join(DATA_DIR, "day3_latency_results.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2)
    print(f"结果已保存: {out_path}")


if __name__ == "__main__":
    main()
