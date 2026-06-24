# Day4 实验2: budget_tokens 精细控制
# 同一个难题，budget 从 512 到 16384
# 观察: 质量随 budget 线性提升？有没有拐点？会不会过度思考？

import anthropic
import time

OFOX_API_KEY = "sk-of-hkMVQyFAnhLReadYGfHPuBnIaJwYNFUitdOkUdSUiAYTdiXtXWmjRfBjGiQldvwY"
client = anthropic.Anthropic(api_key=OFOX_API_KEY, base_url="https://api.ofox.io/anthropic")
MODEL = "claude-sonnet-4-6-20250627"

# 用约瑟夫环 — 有标准答案(9号)，能客观判断质量
PROBLEM = """12 个人围成一圈，编号 1-12。从 1 号开始报数，报到 2 的人淘汰。
淘汰后从下一个人继续报数。重复直到剩最后一个人。

请写出完整的淘汰顺序，并给出最终存活者的编号。"""

BUDGETS = [512, 1024, 2048, 4096, 8192, 16384]

print(f"{'budget':>8} | 正确? | thinking字符 | output_tokens | 耗时")
print("-" * 65)

for budget in BUDGETS:
    start = time.time()
    try:
        resp = client.messages.create(
            model=MODEL,
            max_tokens=budget + 4096,
            thinking={"type": "enabled", "budget_tokens": budget},
            messages=[{"role": "user", "content": PROBLEM}],
        )
        elapsed = time.time() - start

        thinking_len = 0
        answer = ""
        for block in resp.content:
            if block.type == "thinking":
                thinking_len = len(block.thinking)
            elif block.type == "text":
                answer = block.text

        # 检查答案是否包含 "9"（正确答案）
        correct = "✅" if "9" in answer and "9 号" in answer else "❌"
        print(f"  {budget:>6} | {correct}   | {thinking_len:>10} | {resp.usage.output_tokens:>13} | {elapsed:.1f}s")

    except Exception as e:
        print(f"  {budget:>6} | ⚠️ {e}")

# ========== 你要观察的 ==========
# 1. 最小多少 budget 能算对？
# 2. budget 翻倍，thinking 字符数也翻倍吗？（模型会不会主动少用）
# 3. budget 给到 16384 会不会"过度思考"反而出错？
# 4. 耗时和 budget 的关系 — 线性还是有平台期？
# 5. 如果所有 budget 都算对了，换一个更难的问题重新跑
