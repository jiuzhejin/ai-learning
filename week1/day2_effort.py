# Day2 实验3: output_config.effort 参数效果
# 场景1: 简单分类  场景2: 复杂推理

import anthropic
import time

OFOX_API_KEY = "sk-of-hkMVQyFAnhLReadYGfHPuBnIaJwYNFUitdOkUdSUiAYTdiXtXWmjRfBjGiQldvwY"
client = anthropic.Anthropic(api_key=OFOX_API_KEY, base_url="https://api.ofox.io/anthropic")

# --- 场景1: 简单分类 ---
SIMPLE = "把以下文本分类为 positive/negative/neutral：'这个产品还行吧，没什么特别的'"

print("=" * 60)
print("场景1: 简单分类")
print("=" * 60)
for effort in ["low", "medium", "high"]:
    start = time.time()
    resp = client.messages.create(
        model="claude-sonnet-4-6-20250627",
        max_tokens=500,
        messages=[{"role": "user", "content": SIMPLE}],
        output_config={"effort": effort},
    )
    elapsed = time.time() - start
    text = resp.content[0].text
    print(f"[{effort:6s}] {elapsed:.1f}s | {resp.usage.output_tokens:3d} tokens | {text[:80]}")

print()

# --- 场景2: 复杂推理 ---
COMPLEX = """以下代码有 bug，找出来并解释原因：

def binary_search(arr, target):
    left, right = 0, len(arr)
    while left <= right:
        mid = (left + right) // 2
        if arr[mid] == target:
            return mid
        elif arr[mid] < target:
            left = mid + 1
        else:
            right = mid - 1
    return -1
"""

print("=" * 60)
print("场景2: 找 Bug")
print("=" * 60)
for effort in ["low", "medium", "high"]:
    start = time.time()
    resp = client.messages.create(
        model="claude-sonnet-4-6-20250627",
        max_tokens=2000,
        messages=[{"role": "user", "content": COMPLEX}],
        output_config={"effort": effort},
    )
    elapsed = time.time() - start
    text = resp.content[0].text
    print(f"[{effort:6s}] {elapsed:.1f}s | {resp.usage.output_tokens:3d} tokens")
    print(f"  预览: {text[:150]}")
    print()
