"""
周7 Day2 实验1: 短 chunk 碎片修复（min_size 合并）

Day1 发现：递归切分只有上限 max_size、没有下限，签名/小标题等被 \n\n
单独隔开的短行会变成 13 字符的独立 chunk，几乎每次检索都被捞进来挤掉有用结果。

本脚本只跑「切分」这一步（纯文本处理，零 API 调用），对比合并前后的 chunk 分布，
确认碎片真的被并掉了，再进入下一步完整 eval。

合并设计（第二层 / 行号三元组层）：
  - 在 chunk_with_line_mapping 产出的 [(text, start_line, end_line), ...] 上做后处理
  - 往左并：短块并进 result[-1]
  - 三元组合并：text 拼接，start 取 min，end 取 max（行号纯算术，不碰 .find()，ground truth 不会错）
  - 容忍闸：合并后长度 <= max_size * tolerance 才并，冲突时 min 给 max 让步
"""

import os
import numpy as np
from day1_eval import chunk_with_line_mapping, merge_short_chunks, BOOK_PATH


def describe(triples, min_size, label):
    """打印一组 chunk 的分布统计"""
    sizes = [len(t[0]) for t in triples]
    short = [t for t in triples if len(t[0]) < min_size]
    print(f"\n--- {label} ---")
    print(f"  chunk 数:   {len(triples)}")
    print(f"  平均长度:   {np.mean(sizes):.0f} 字符")
    print(f"  最短 / 最长: {min(sizes)} / {max(sizes)} 字符")
    print(f"  < min_size({min_size}) 的碎片: {len(short)} 个")

    # 长度分桶
    buckets = [0, min_size, 100, 200, 350, 500, 600, 10**9]
    labels = [f"<{min_size}", f"{min_size}-100", "100-200", "200-350", "350-500", "500-600", ">600"]
    counts = [0] * (len(buckets) - 1)
    for s in sizes:
        for i in range(len(buckets) - 1):
            if buckets[i] <= s < buckets[i + 1]:
                counts[i] += 1
                break
    print("  长度分布:")
    for lab, c in zip(labels, counts):
        bar = "█" * c
        print(f"    {lab:>10}: {c:>3} {bar}")
    return short


def main(chunk_size=500, min_size=50, max_size=500, tolerance=1.2):
    print("=" * 60)
    print(f"短 chunk 碎片修复 | chunk={chunk_size} min_size={min_size} tol={tolerance}")
    print("=" * 60)

    with open(BOOK_PATH) as f:
        text_lines = f.readlines()
    print(f"\n文档: {len(text_lines)} 行")

    # --- 优化前：第一层切分 + 行号映射 ---
    before = chunk_with_line_mapping(text_lines, max_size=chunk_size)
    short_before = describe(before, min_size, "优化前（仅递归切分）")

    # 把碎片样本打出来看看长什么样
    print(f"\n  碎片样本（前 10 个）:")
    for t, s, e in short_before[:10]:
        preview = t.replace("\n", "\\n")
        print(f"    L{s}-{e} ({len(t):>2}字符): {preview!r}")

    # --- 优化后：第二层合并 ---
    after = merge_short_chunks(before, min_size=min_size, max_size=max_size, tolerance=tolerance)
    short_after = describe(after, min_size, "优化后（min_size 合并）")

    # --- 对比小结 ---
    print(f"\n{'=' * 60}")
    print("对比小结")
    print("=" * 60)
    print(f"  chunk 数:   {len(before)} → {len(after)}  ({len(after) - len(before):+d})")
    print(f"  碎片数:     {len(short_before)} → {len(short_after)}  ({len(short_after) - len(short_before):+d})")
    over_max = [t for t in after if len(t[0]) > max_size]
    print(f"  合并后超过 max_size({max_size}) 的块: {len(over_max)} 个"
          + (f"（最长 {max(len(t[0]) for t in over_max)}）" if over_max else ""))

    if short_after:
        print(f"\n  仍残留的碎片（容忍闸拦下、并不动的）:")
        for t, s, e in short_after[:10]:
            preview = t.replace("\n", "\\n")
            print(f"    L{s}-{e} ({len(t):>2}字符): {preview!r}")


if __name__ == "__main__":
    main(chunk_size=500, min_size=50, max_size=500, tolerance=1.2)
