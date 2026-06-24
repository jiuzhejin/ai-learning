"""
周5 Day1: 长上下文 QA 能力测试
把不同长度的文档塞进 context window，测试问答准确率和延迟

实验目标:
- 不同文档大小下，问答质量是否变化？
- TTFT 随文档大小如何增长？
- 每次调用实际花多少钱？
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

# 问题设计: 测试不同位置和难度
QUESTIONS = [
    {
        "id": "beginning",
        "question": "In the opening scene at Anna Pavlovna's soirée, what specific political topic does she raise, and what is her stance on it?",
        "difficulty": "事实查找",
        "target_position": "开头",
    },
    {
        "id": "early_detail",
        "question": "Describe the first time Pierre Bezukhov appears. What is his physical appearance and social situation at that point?",
        "difficulty": "细节提取",
        "target_position": "前段",
    },
    {
        "id": "middle",
        "question": "What exactly happens to Prince Andrei at the Battle of Austerlitz? Describe the sequence of events and what he sees/thinks.",
        "difficulty": "段落级细节",
        "target_position": "中段",
    },
    {
        "id": "reasoning",
        "question": "Based on the text, what are the key differences between how Kutuzov and Napoleon approach military strategy? Give specific examples from the text.",
        "difficulty": "跨段落推理",
        "target_position": "多处",
    },
    {
        "id": "last_chapter",
        "question": "In the final chapter (or epilogue), what is Pierre doing and what is his state of mind? Be specific.",
        "difficulty": "末尾细节",
        "target_position": "末尾",
    },
]


def load_book(size_name):
    """加载指定大小的文档切片"""
    path = os.path.join(DATA_DIR, f"book_{size_name}.txt")
    if not os.path.exists(path):
        # 尝试加载完整正文
        if size_name == "full":
            path = os.path.join(DATA_DIR, "book_clean.txt")
        if not os.path.exists(path):
            return None
    with open(path, "r", encoding="utf-8") as f:
        return f.read()


def ask_with_streaming(book_text, question):
    """用 streaming 测 TTFT + 收集完整回答"""
    start = time.time()
    ttft = None
    chunks = []
    input_tokens = 0
    output_tokens = 0

    with client.messages.stream(
        model=MODEL,
        max_tokens=1024,
        messages=[{
            "role": "user",
            "content": f"""Below is the content of a book:

<book>
{book_text}
</book>

Answer the following question based ONLY on the book content above.
Be specific and cite details from the text. If the content doesn't cover this, say so.

Question: {question}"""
        }],
    ) as stream:
        for event in stream:
            if hasattr(event, "type"):
                if event.type == "content_block_delta" and ttft is None:
                    ttft = time.time() - start
                if event.type == "content_block_delta":
                    chunks.append(event.delta.text)

        # 获取最终 usage
        final = stream.get_final_message()
        input_tokens = final.usage.input_tokens
        output_tokens = final.usage.output_tokens

    elapsed = time.time() - start
    answer = "".join(chunks)

    return {
        "answer": answer,
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "ttft_sec": round(ttft, 3) if ttft else None,
        "total_sec": round(elapsed, 2),
    }


def run_single(size_name, questions):
    """对指定大小的文档跑问题列表"""
    book_text = load_book(size_name)
    if not book_text:
        print(f"文件不存在: book_{size_name}.txt (先运行 day1_prepare.py)")
        return None

    est_tokens = len(book_text) // 4

    # 成本预估
    input_cost = est_tokens / 1_000_000 * 3
    total_est = input_cost * len(questions)

    print(f"\n{'='*60}")
    print(f"文档: {size_name} (~{est_tokens:,} tokens)")
    print(f"问题数: {len(questions)}")
    print(f"预估 input 总成本: ${total_est:.3f}")
    print(f"{'='*60}")

    confirm = input("按 Enter 开始，输入 skip 跳过: ").strip()
    if confirm == "skip":
        return None

    results = []
    for q in questions:
        print(f"\n--- [{q['id']}] {q['difficulty']} / {q['target_position']} ---")
        print(f"Q: {q['question'][:80]}...")

        result = ask_with_streaming(book_text, q["question"])
        results.append({**q, "size": size_name, **result})

        actual_cost = (
            result["input_tokens"] / 1_000_000 * 3
            + result["output_tokens"] / 1_000_000 * 15
        )

        print(f"TTFT: {result['ttft_sec']}s | 总耗时: {result['total_sec']}s")
        print(f"Tokens: in={result['input_tokens']:,} out={result['output_tokens']}")
        print(f"成本: ${actual_cost:.4f}")
        print(f"回答: {result['answer'][:300]}...")

    return results


def main():
    print("=== 长上下文 QA 能力测试 ===\n")

    available = []
    for name in ["10k", "50k", "100k", "200k"]:
        path = os.path.join(DATA_DIR, f"book_{name}.txt")
        if os.path.exists(path):
            available.append(name)

    if not available:
        print("没有找到测试文件，请先运行: .venv/bin/python week5/day1_prepare.py")
        return

    print(f"可用大小: {available}")
    print("建议: 从 10k 开始，确认正常再加大\n")

    choice = input(f"输入大小 ({'/'.join(available)}) 或 all: ").strip()

    sizes = available if choice == "all" else [choice]
    all_results = {}

    for size in sizes:
        if size not in available:
            print(f"跳过 {size} (文件不存在)")
            continue
        results = run_single(size, QUESTIONS)
        if results:
            all_results[size] = results

    if all_results:
        # 保存
        out_path = os.path.join(DATA_DIR, "day1_long_context_results.json")
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump(all_results, f, ensure_ascii=False, indent=2)
        print(f"\n结果已保存: {out_path}")

        # 汇总 TTFT 对比
        print(f"\n=== TTFT 汇总 ===")
        print(f"{'Size':<8} {'Avg TTFT':<12} {'Avg Total':<12} {'Avg Input Tokens'}")
        print("-" * 50)
        for size, results in all_results.items():
            avg_ttft = sum(r["ttft_sec"] for r in results if r["ttft_sec"]) / len(results)
            avg_total = sum(r["total_sec"] for r in results) / len(results)
            avg_input = sum(r["input_tokens"] for r in results) / len(results)
            print(f"{size:<8} {avg_ttft:<12.3f} {avg_total:<12.2f} {avg_input:,.0f}")


if __name__ == "__main__":
    main()
