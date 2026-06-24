# Day1 实验4: Thinking 能力对比
# 变量: 无 thinking / 手动 CoT / adaptive thinking (low/high effort)
# 观察: 推理深度、正确率、token 消耗

import anthropic
import time

OFOX_API_KEY = "sk-of-hkMVQyFAnhLReadYGfHPuBnIaJwYNFUitdOkUdSUiAYTdiXtXWmjRfBjGiQldvwY"
client = anthropic.Anthropic(api_key=OFOX_API_KEY, base_url="https://api.ofox.io/anthropic")
MODEL = "claude-sonnet-4-6-20250627"

# --- 测试题: 需要多步推理的逻辑题 ---
# 正确答案: 小明 25 岁（M-5=2(H-5), M=H+10 → H=15, M=25。验证: 5年前小明20=2×小红10 ✓）
LOGIC_PROBLEM = """
5年前，小明的年龄是小红的2倍。现在小明比小红大10岁。请问小明现在多少岁？

请只给出最终答案数字，格式: "小明现在 X 岁"
"""

# 需要推理但容易犯错的数学题
# 正确答案: 蜗牛第8天爬出（每天净爬1米，第7天末到7米，第8天白天爬3米到10米就出去了）
SNAIL_PROBLEM = """
一只蜗牛在10米深的井底。白天往上爬3米，晚上滑下2米。请问蜗牛第几天能爬出井？

请只给出最终答案数字，格式: "第 X 天"
"""

# 更复杂的推理题
# 正确答案: 100层（至少需要2个鸡蛋、最多14次 → 14+13+12+...+1=105 ≥ 100）
EGGS_PROBLEM = """
经典双蛋问题：你有2个完全相同的鸡蛋，一栋100层的楼。存在一个临界楼层F，
从F层及以上扔鸡蛋会碎，F层以下不会碎。你需要找到F。

问：最坏情况下，最少需要扔几次鸡蛋才能确定F？

请只给出最终答案数字，格式: "最少 X 次"
"""

PROBLEMS = [
    ("逻辑题（年龄）", LOGIC_PROBLEM, "25"),
    ("蜗牛爬井", SNAIL_PROBLEM, "8"),
    ("双蛋问题", EGGS_PROBLEM, "14"),
]

# ========== 实验配置 ==========
CONFIGS = {
    "A: 无 thinking（直接回答）": {
        # 不开 thinking，不做 CoT 引导
        "prompt_prefix": "",
        "thinking": None,
        "effort": None,
    },
    "B: 手动 CoT（prompt 引导思考）": {
        # 不开 thinking API，但在 prompt 里要求分步推理
        "prompt_prefix": "请一步步推理，把思考过程写在 <thinking> 标签里，最终答案写在 <answer> 标签里。\n\n",
        "thinking": None,
        "effort": None,
    },
    "C: Adaptive thinking + low effort": {
        "prompt_prefix": "",
        "thinking": {"type": "adaptive"},
        "effort": "low",
    },
    "D: Adaptive thinking + high effort": {
        "prompt_prefix": "",
        "thinking": {"type": "adaptive"},
        "effort": "high",
    },
}

# ========== 跑实验 ==========
for config_name, config in CONFIGS.items():
    print("=" * 70)
    print(f"配置: {config_name}")
    print("=" * 70)

    for problem_name, problem, expected in PROBLEMS:
        prompt = config["prompt_prefix"] + problem

        kwargs = {
            "model": MODEL,
            "max_tokens": 2000,
            "messages": [{"role": "user", "content": prompt}],
        }
        if config["thinking"]:
            kwargs["thinking"] = config["thinking"]
        if config["effort"]:
            kwargs["output_config"] = {"effort": config["effort"]}

        start = time.time()
        try:
            resp = client.messages.create(**kwargs)
            elapsed = time.time() - start

            # 提取回答和 thinking
            answer_text = ""
            thinking_text = ""
            for block in resp.content:
                if block.type == "thinking":
                    thinking_text = block.thinking[:200] + "..." if len(block.thinking) > 200 else block.thinking
                elif block.type == "text":
                    answer_text = block.text

            # 检查是否包含正确答案
            is_correct = expected in answer_text

            status = "✅" if is_correct else "❌"
            print(f"\n  {status} {problem_name} (期望含 '{expected}')")
            print(f"     回答: {answer_text.strip()}")
            if thinking_text:
                print(f"     思考: {thinking_text}")
            print(f"     ⏱ {elapsed:.2f}s | in={resp.usage.input_tokens} out={resp.usage.output_tokens}", end="")
            # 如果有 thinking tokens，也打印
            if hasattr(resp.usage, 'cache_creation_input_tokens'):
                pass  # 暂时不管缓存
            print()

        except Exception as e:
            print(f"\n  ⚠️ {problem_name}: {e}")

    print()

# ========== 你要观察的 ==========
# 1. A（无thinking）在三道题上答对了几个？特别是蜗牛和双蛋
# 2. B（手动CoT）vs A: 分步推理是否提高了正确率？
# 3. C（adaptive+low）vs D（adaptive+high）: effort 对推理深度的影响？
# 4. token 消耗对比: thinking 开启后 output tokens 增加了多少？
# 5. 关键认知: "让 Claude 自己决定怎么想" vs "你告诉它怎么想"，哪个更好？
# 6. 如果 OFOX 代理不支持 thinking API，C 和 D 会报错——这也是一个认知点
