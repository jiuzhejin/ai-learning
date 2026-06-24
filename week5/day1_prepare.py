"""
周5 Day1: 准备长上下文测试材料
1. 下载 War and Peace (Project Gutenberg, 公版)
2. 去掉版权头尾，保留正文
3. 用 API count_tokens 精确计算 token 数
4. 按 token 数切片保存，供后续实验使用
"""
import urllib.request
import os
import anthropic

OFOX_API_KEY = os.environ.get("OFOX_API_KEY", "")
OFOX_BASE_URL = os.environ.get("OFOX_BASE_URL", "https://api.ofox.io/anthropic")

DATA_DIR = os.path.dirname(os.path.abspath(__file__))
BOOK_URL = "https://www.gutenberg.org/cache/epub/2600/pg2600.txt"
BOOK_RAW = os.path.join(DATA_DIR, "war_and_peace_raw.txt")
BOOK_CLEAN = os.path.join(DATA_DIR, "book_clean.txt")
MODEL = "claude-sonnet-4-6-20250627"


def download_book():
    """下载 War and Peace 原始文件"""
    if os.path.exists(BOOK_RAW):
        print(f"[跳过] 已存在: {BOOK_RAW}")
    else:
        print("下载 War and Peace...")
        urllib.request.urlretrieve(BOOK_URL, BOOK_RAW)
        print(f"已保存: {BOOK_RAW}")

    with open(BOOK_RAW, "r", encoding="utf-8") as f:
        return f.read()


def clean_text(raw):
    """去掉 Project Gutenberg 版权头尾"""
    start = raw.find("CHAPTER I")
    end = raw.find("*** END OF THE PROJECT GUTENBERG EBOOK")
    if end == -1:
        end = raw.find("End of the Project Gutenberg EBook")
    if start == -1:
        print("警告: 找不到 CHAPTER I，使用原始文本")
        return raw
    if end == -1:
        end = len(raw)
    return raw[start:end].strip()


def count_tokens(client, text):
    """用 API 精确计算 token 数"""
    try:
        result = client.messages.count_tokens(
            model=MODEL,
            messages=[{"role": "user", "content": text}],
        )
        return result.input_tokens
    except Exception as e:
        # 代理可能不支持 count_tokens，降级为估算
        print(f"  count_tokens API 不可用 ({e})，使用估算")
        return None


def estimate_tokens(text):
    """粗略估算: 英文约 4 字符 ≈ 1 token"""
    return len(text) // 4


def find_char_limit_for_tokens(client, text, target_tokens):
    """二分查找：找到大约 target_tokens 对应的字符数"""
    # 先用估算值做初始猜测
    guess = target_tokens * 4
    if guess >= len(text):
        return len(text)

    # 二分搜索，精度到 ±2%
    lo, hi = int(guess * 0.7), min(int(guess * 1.5), len(text))
    best = guess

    for _ in range(8):  # 最多 8 轮
        mid = (lo + hi) // 2
        actual = count_tokens(client, text[:mid])
        if actual is None:
            return guess  # API 不可用，回退估算
        print(f"    二分: {mid:,} chars → {actual:,} tokens (目标 {target_tokens:,})")
        if abs(actual - target_tokens) / target_tokens < 0.02:
            return mid
        if actual < target_tokens:
            lo = mid
        else:
            hi = mid
        best = mid

    return best


def main():
    client = anthropic.Anthropic(api_key=OFOX_API_KEY, base_url=OFOX_BASE_URL)

    raw = download_book()
    text = clean_text(raw)

    chars = len(text)
    words = len(text.split())
    est_tokens = estimate_tokens(text)

    print(f"\n=== War and Peace (正文) ===")
    print(f"字符数: {chars:,}")
    print(f"词数:   {words:,}")
    print(f"估算 tokens (4字符/token): ~{est_tokens:,}")

    # 用 API 精确计算全文 token 数
    print(f"\n正在计算精确 token 数...")
    real_tokens = count_tokens(client, text)
    if real_tokens:
        ratio = chars / real_tokens
        print(f"精确 tokens: {real_tokens:,}")
        print(f"实际比例: {ratio:.2f} 字符/token (vs 估算的 4.0)")
    else:
        real_tokens = est_tokens
        ratio = 4.0

    # 保存清洁正文
    with open(BOOK_CLEAN, "w", encoding="utf-8") as f:
        f.write(text)
    print(f"\n完整正文 → {BOOK_CLEAN}")

    # 按 token 数切片（用二分查找精确定位）
    targets = {"10k": 10_000, "50k": 50_000, "100k": 100_000, "200k": 200_000}

    print(f"\n=== 按 token 数切片 ===")
    use_precise = real_tokens != est_tokens  # API 可用时用二分

    for name, target in targets.items():
        if target > real_tokens:
            print(f"[{name}] 跳过 (需要 {target:,} tokens，全文只有 {real_tokens:,})")
            continue

        if use_precise:
            print(f"[{name}] 精确查找 {target:,} tokens 对应的字符数...")
            char_limit = find_char_limit_for_tokens(client, text, target)
        else:
            char_limit = int(target * ratio)

        slice_text = text[:char_limit]
        path = os.path.join(DATA_DIR, f"book_{name}.txt")
        with open(path, "w", encoding="utf-8") as f:
            f.write(slice_text)

        # 验证
        verify = count_tokens(client, slice_text) if use_precise else estimate_tokens(slice_text)
        print(f"  → {path} ({char_limit:,} chars, {verify:,} tokens)")

    # 成本预估
    print(f"\n=== 成本预估 (Sonnet: $3/MTok input, $15/MTok output) ===")
    for name, target in targets.items():
        if target > real_tokens:
            continue
        input_cost = target / 1_000_000 * 3
        print(f"[{name}] 每次调用 input: ${input_cost:.3f}")

    print(f"\n准备完毕。接下来运行:")
    print(f"  .venv/bin/python week5/day1_long_context.py    # 真实文档问答")
    print(f"  .venv/bin/python week5/day1_needle_haystack.py # 针刺实验")


if __name__ == "__main__":
    main()
