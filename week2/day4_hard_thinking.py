# Day4 补充实验: 用模型真正会犯错的任务测 thinking 价值
# 上一轮三个任务全答对了 — 说明不够难
# 这次用: 变种约瑟夫(防背答案) + 代码执行模拟(递归+副作用)

import anthropic
import time

OFOX_API_KEY = "sk-of-hkMVQyFAnhLReadYGfHPuBnIaJwYNFUitdOkUdSUiAYTdiXtXWmjRfBjGiQldvwY"
client = anthropic.Anthropic(api_key=OFOX_API_KEY, base_url="https://api.ofox.io/anthropic")
MODEL = "claude-sonnet-4-6-20250627"

# ========== 任务 A: 变种约瑟夫环 ==========
# 17人，每3个淘汰，从5号开始。标准参数变了，不能背答案
# 正确答案需要手动模拟:
# 圈: 1..17, 从5号开始数，数到3淘汰
# 5(1) 6(2) 7(3)→淘汰7, 8(1) 9(2) 10(3)→淘汰10, 11(1) 12(2) 13(3)→淘汰13,
# 14(1) 15(2) 16(3)→淘汰16, 17(1) 1(2) 2(3)→淘汰2, 3(1) 4(2) 5(3)→淘汰5,
# 6(1) 8(2) 9(3)→淘汰9, 11(1) 12(2) 14(3)→淘汰14, 15(1) 17(2) 1(3)→淘汰1,
# 3(1) 4(2) 6(3)→淘汰6, 8(1) 11(2) 12(3)→淘汰12, 15(1) 17(2) 3(3)→淘汰3,
# 4(1) 8(2) 11(3)→淘汰11, 15(1) 17(2) 4(3)→淘汰4, 8(1) 15(2) 17(3)→淘汰17,
# 8(1) 15(2) 8(3)→淘汰8
# 存活者: 15
JOSEPHUS_HARD = """17 个人围成一圈，编号 1-17。从 5 号开始报数，报到 3 的人淘汰。
淘汰后从下一个存活的人继续报数。重复直到剩最后一个人。

请写出完整的淘汰顺序和最终存活者编号。

格式：
淘汰顺序: 7, 10, ...
存活者: X 号"""

# ========== 任务 B: 代码执行模拟（递归 + 可变默认参数 + 副作用）==========
# 关键陷阱: memo 是可变默认参数(跨调用共享) + 每层 return memo[n] + 1
# 但 memo 里存的是 memo[n] = f(n-1) + f(n-2)，而 f 返回的是 memo[x] + 1
# 所以 memo 存的值和 f 返回的值不一样！
#
# f(0) → return 0
# f(1) → return 1
# f(2): memo[2] = f(1)+f(0) = 1+0 = 1, return 1+1 = 2
# f(3): memo[3] = f(2)+f(1) = 2+1 = 3, return 3+1 = 4
# f(4): memo[4] = f(3)+f(2) = 4+2 = 6, return 6+1 = 7
# f(5): memo[5] = f(4)+f(3) = 7+4 = 11, return 11+1 = 12
# 答案: 12
CODE_EXEC = """请模拟执行以下代码，给出 print 的输出值。不要写代码验证，用人脑模拟。

```python
def f(n, memo={}):
    if n in memo:
        return memo[n]
    if n <= 1:
        return n
    memo[n] = f(n-1, memo) + f(n-2, memo)
    return memo[n] + 1

print(f(5))
```

请逐步写出 f(0) 到 f(5) 的调用过程和返回值，最终给出答案。
格式: 答案: X"""

# ========== 任务 C: 多步字符串变换（精确操作，不能模糊）==========
# 正确答案:
# 步骤1: "HELLO WORLD" → 反转 → "DLROW OLLEH"
# 步骤2: 元音(O,O,E)替换为* → "DLR*W *LL*H"
# 步骤3: 删除连续重复 → "DLR*W *L*H"  (LL→L)
# 步骤4: 每3个字符插入- → "DLR-*W -*L*-H"
# 答案: "DLR-*W -*L*-H"
STRING_OPS = """对字符串 "HELLO WORLD" 依次执行以下操作：

1. 反转整个字符串
2. 将所有元音字母(A/E/I/O/U)替换为 *
3. 删除所有连续重复的字符（如 "LL" → "L"，"AA" → "A"）
4. 每隔 3 个字符插入一个 "-"（从左到右数，第3个字符后面插入）

请写出每步的中间结果，最终给出答案。
格式: 最终结果: "XXX" """

# ========== 任务 D: 陷阱题（看着像规律题，实际考等号对称性）==========
# 1=5 → 等号对称 → 5=1，但模型大概率 pattern match 成 ×5 回答 25
TRAP = """如果 1=5, 2=10, 3=15, 4=20, 那么 5=?

请给出答案。
格式: 答案: X"""

TASKS = [
    ("变种约瑟夫环(17人/每3淘汰/从5开始)", JOSEPHUS_HARD, "15"),
    ("代码执行模拟(递归+副作用)", CODE_EXEC, "12"),
    ("多步字符串变换", STRING_OPS, None),  # 人工核对中间步骤
    ("陷阱题(等号对称性)", TRAP, "1"),      # 答案是1，不是25
]

# ========== 只跑 A(off) 和 D(enabled+8192) 对比 ==========
CONFIGS = [
    {"name": "A: 关闭 thinking", "thinking": None, "max_tokens": 4096},
    {"name": "D: enabled + budget 8192", "thinking": {"type": "enabled", "budget_tokens": 8192}, "max_tokens": 16000},
]

for config in CONFIGS:
    print("=" * 70)
    print(f"配置: {config['name']}")
    print("=" * 70)

    for task_name, task_prompt, expected in TASKS:
        kwargs = {
            "model": MODEL,
            "max_tokens": config["max_tokens"],
            "messages": [{"role": "user", "content": task_prompt}],
        }
        if config["thinking"]:
            kwargs["thinking"] = config["thinking"]

        start = time.time()
        try:
            resp = client.messages.create(**kwargs)
            elapsed = time.time() - start

            thinking_text = ""
            answer_text = ""
            for block in resp.content:
                if block.type == "thinking":
                    thinking_text = block.thinking
                elif block.type == "text":
                    answer_text = block.text

            if expected:
                quality = "✅" if expected in answer_text else "❌"
            else:
                quality = "📝 人工核对"

            print(f"\n  {quality} {task_name}")
            print(f"     回答(前400字): {answer_text[:400]}")
            if thinking_text:
                print(f"     思考(前200字): {thinking_text[:200]}")
                print(f"     思考总长: {len(thinking_text)} 字符")
            print(f"     ⏱ {elapsed:.2f}s | usage: {resp.usage}")

        except Exception as e:
            print(f"\n  ⚠️ {task_name}: {e}")

    print()

# ========== 你要观察的 ==========
# 1. 变种约瑟夫: 不能背答案了，off 还能对吗？thinking 能救吗？
# 2. 代码模拟: 关键陷阱是 return memo[n]+1，memo里存的和返回值不一样
#    模型能分清 memo[n] vs f(n) 的区别吗？
# 3. 字符串变换: 每步都简单，但串起来容易在某步出错。核对每步中间结果
# 4. 核心问题: 这次 off vs thinking 有质量差距吗？
