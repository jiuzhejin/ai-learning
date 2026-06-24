"""
周5 Day1: Needle in a Haystack 实验
在长文档的不同位置插入已知事实（needle），测试模型能否精确检索

实验设计:
- haystack: War and Peace 正文（真实文本作为干扰）
- needle: 3 个与小说完全无关的合成事实（答案已知，可自动判正误）
- 变量1: 文档大小 (10k / 50k / 100k / 200k tokens)
- 变量2: needle 位置 (5% / 25% / 50% / 75% / 95%)
- 指标: 准确率、TTFT、总耗时、成本

预期发现:
- 位置是否影响检索准确率？（传统 LLM 中间位置容易丢失 — "Lost in the Middle"）
- 文档越长，检索越不稳定吗？
- 1M context 的 Claude 是否已解决这个问题？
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

# ===== Needles: 与小说完全无关的合成事实 =====
NEEDLES = [
    {
        "id": "code",
        "text": "The secret activation code for Operation Crimson Dawn is 8847-ZULU-21. This code must be provided to Commander Zhang Wei at the northern outpost before midnight.",
        "question": "What is the secret activation code for Operation Crimson Dawn?",
        "expected": "8847-ZULU-21",
    },
    {
        "id": "science",
        "text": "Dr. Elena Vasquez discovered that the high-temperature superconductor compound requires exactly 73.2% yttrium-barium-copper oxide mixed with 26.8% bismuth strontium calcium copper oxide at a pressure of 4.7 GPa to achieve zero resistance at 195 Kelvin.",
        "question": "In Dr. Vasquez's superconductor research, what exact percentage of yttrium-barium-copper oxide is required, and at what pressure?",
        "expected": "73.2%",
        "expected_alt": "4.7 GPa",  # 辅助验证
    },
    {
        "id": "finance",
        "text": "The quarterly revenue report for Nexus Dynamics Corporation showed that in Q3 2024 the company earned $847.3 million in revenue, with a net profit margin of 12.4%, and maintained a workforce of exactly 23,847 employees across 14 countries.",
        "question": "What was the Q3 2024 revenue for Nexus Dynamics Corporation, and how many employees did they have?",
        "expected": "847.3",
        "expected_alt": "23,847",
    },
]

POSITIONS = [0.05, 0.25, 0.50, 0.75, 0.95]
POSITION_LABELS = {0.05: "5%", 0.25: "25%", 0.50: "50%", 0.75: "75%", 0.95: "95%"}

SIZES = {
    "10k": 40_000,
    "50k": 200_000,
    "100k": 400_000,
    "200k": 800_000,
}


def load_haystack():
    """加载 War and Peace 正文作为干扰文本"""
    path = os.path.join(DATA_DIR, "book_clean.txt")
    if not os.path.exists(path):
        print("请先运行: .venv/bin/python week5/day1_prepare.py")
        return None
    with open(path, "r", encoding="utf-8") as f:
        return f.read()


def insert_needle(haystack, needle_text, position_pct, target_chars):
    """在 haystack 的指定比例位置插入 needle（在段落边界插入）"""
    text = haystack[:target_chars]
    insert_at = int(len(text) * position_pct)

    # 找最近的段落边界，插入更自然
    boundary = text.find("\n\n", insert_at)
    if boundary == -1 or boundary > insert_at + 1000:
        boundary = text.rfind("\n\n", 0, insert_at)
    if boundary == -1:
        boundary = insert_at

    return text[:boundary] + f"\n\n{needle_text}\n\n" + text[boundary:]


def test_needle(document, question, expected, expected_alt=None):
    """streaming 调用，测 TTFT + 判断答案"""
    start = time.time()
    ttft = None
    chunks = []
    input_tokens = 0
    output_tokens = 0

    with client.messages.stream(
        model=MODEL,
        max_tokens=256,
        messages=[{
            "role": "user",
            "content": f"""<document>
{document}
</document>

Answer the following question based ONLY on the document above.
Be precise and concise. If the information is not in the document, say "NOT FOUND".

Question: {question}"""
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

    elapsed = time.time() - start
    answer = "".join(chunks)

    # 判断是否找到 needle
    answer_lower = answer.lower()
    found = expected.lower() in answer_lower
    if expected_alt:
        found = found and expected_alt.lower() in answer_lower

    return {
        "answer": answer,
        "found": found,
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "ttft_sec": round(ttft, 3) if ttft else None,
        "total_sec": round(elapsed, 2),
    }


def cost_estimate(size_name, n_calls):
    """预估成本"""
    chars = SIZES[size_name]
    tokens = chars // 4
    input_cost = n_calls * tokens / 1_000_000 * 3
    output_cost = n_calls * 256 / 1_000_000 * 15
    return input_cost + output_cost


def run_single_size(haystack, size_name):
    """对一个文档大小跑所有 needle × position 组合"""
    target_chars = SIZES[size_name]
    if target_chars > len(haystack):
        print(f"[{size_name}] haystack 不够长 ({len(haystack):,} < {target_chars:,})，跳过")
        return None

    n_calls = len(NEEDLES) * len(POSITIONS)
    est = cost_estimate(size_name, n_calls)

    print(f"\n{'='*60}")
    print(f"Size: {size_name} (~{target_chars//4:,} tokens)")
    print(f"调用次数: {n_calls} (3 needles × 5 positions)")
    print(f"预估成本: ${est:.3f}")
    print(f"{'='*60}")

    confirm = input("按 Enter 开始，输入 skip 跳过: ").strip()
    if confirm == "skip":
        return None

    results = []
    for needle in NEEDLES:
        for pos in POSITIONS:
            label = POSITION_LABELS[pos]
            print(f"\n[{needle['id']}] @ {label} in {size_name}...", end=" ", flush=True)

            doc = insert_needle(haystack, needle["text"], pos, target_chars)
            result = test_needle(
                doc, needle["question"], needle["expected"],
                needle.get("expected_alt"),
            )

            results.append({
                "size": size_name,
                "needle_id": needle["id"],
                "position": label,
                "expected": needle["expected"],
                **result,
            })

            status = "✅" if result["found"] else "❌"
            print(f"{status} TTFT={result['ttft_sec']}s total={result['total_sec']}s")

    return results


def print_summary(all_results):
    """打印结果矩阵"""
    # 按 size 分组
    by_size = {}
    for r in all_results:
        by_size.setdefault(r["size"], []).append(r)

    for size, results in by_size.items():
        print(f"\n=== {size} ===")
        # 矩阵: needle × position
        needle_ids = list(dict.fromkeys(r["needle_id"] for r in results))
        positions = list(dict.fromkeys(r["position"] for r in results))

        header = f"{'Needle':<10}" + "".join(f"{p:<8}" for p in positions)
        print(header)
        print("-" * len(header))

        for nid in needle_ids:
            row = f"{nid:<10}"
            for pos in positions:
                match = [r for r in results if r["needle_id"] == nid and r["position"] == pos]
                if match:
                    row += ("✅" if match[0]["found"] else "❌").ljust(8)
                else:
                    row += "-".ljust(8)
            print(row)

        found = sum(1 for r in results if r["found"])
        total = len(results)
        print(f"准确率: {found}/{total} ({found/total*100:.0f}%)")

        avg_ttft = sum(r["ttft_sec"] for r in results if r["ttft_sec"]) / total
        avg_total = sum(r["total_sec"] for r in results) / total
        total_cost = sum(
            r["input_tokens"] / 1e6 * 3 + r["output_tokens"] / 1e6 * 15
            for r in results
        )
        print(f"平均 TTFT: {avg_ttft:.3f}s | 平均总耗时: {avg_total:.2f}s | 总成本: ${total_cost:.3f}")


def main():
    print("=== Needle in a Haystack 实验 ===")
    print("在长文档不同位置插入已知事实，测试模型检索准确率\n")
    print("经典问题: Lost in the Middle — 传统 LLM 在文档中间位置容易丢失信息")
    print("本实验验证 Claude (1M context) 是否仍有此问题\n")

    haystack = load_haystack()
    if not haystack:
        return

    print(f"Haystack: {len(haystack):,} 字符 (~{len(haystack)//4:,} tokens)")
    print(f"Needles: {len(NEEDLES)} 个")
    print(f"Positions: {[POSITION_LABELS[p] for p in POSITIONS]}")
    print(f"Sizes: {list(SIZES.keys())}\n")

    available_sizes = [s for s, c in SIZES.items() if c <= len(haystack)]
    print(f"可测试大小: {available_sizes}")
    print("建议: 先从 10k 开始快速验证，再逐步加大\n")

    choice = input(f"输入大小 ({'/'.join(available_sizes)}) 或 all: ").strip()
    sizes = available_sizes if choice == "all" else [choice]

    all_results = []
    for size in sizes:
        if size not in SIZES:
            print(f"跳过 {size}")
            continue
        results = run_single_size(haystack, size)
        if results:
            all_results.extend(results)

    if all_results:
        print(f"\n{'='*60}")
        print("=== 总结 ===")
        print_summary(all_results)

        # 保存
        out_path = os.path.join(DATA_DIR, "day1_needle_results.json")
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump(all_results, f, ensure_ascii=False, indent=2)
        print(f"\n详细结果: {out_path}")

    print("\n=== 思考题 ===")
    print("1. 准确率和 needle 位置有关系吗？中间位置是否更差？")
    print("2. 文档越大，TTFT 增长是线性的还是超线性的？")
    print("3. 如果 10k 和 200k 准确率一样，长上下文的唯一代价是什么？")
    print("4. 哪些场景下这个代价不可接受，必须用 RAG？")


if __name__ == "__main__":
    main()
