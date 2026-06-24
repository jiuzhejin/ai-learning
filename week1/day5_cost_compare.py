# Day5 实验1：同一任务在不同模型上的 token 消耗和成本
# Sonnet 和 Haiku 实测，Opus 用定价计算
# 目标：建立"什么任务用什么模型"的成本直觉

import anthropic
import time

OFOX_API_KEY = "sk-of-hkMVQyFAnhLReadYGfHPuBnIaJwYNFUitdOkUdSUiAYTdiXtXWmjRfBjGiQldvwY"

client = anthropic.Anthropic(
    api_key=OFOX_API_KEY,
    base_url="https://api.ofox.io/anthropic",
)

# 模型定价（$/MTok）— 2026-04 数据
PRICING = {
    "claude-opus-4-6-20250514": {"input": 15, "output": 75},      # 最强，最贵
    "claude-sonnet-4-6-20250627": {"input": 3, "output": 15},     # 平衡
    "claude-haiku-4-5-20251001": {"input": 0.80, "output": 4},    # 最快，最便宜
}

TESTABLE_MODELS = ["claude-sonnet-4-6-20250627", "claude-haiku-4-5-20251001"]

def calc_cost(model: str, input_tokens: int, output_tokens: int) -> float:
    """计算成本（美元）"""
    p = PRICING[model]
    return (input_tokens * p["input"] + output_tokens * p["output"]) / 1_000_000


# === 三个不同复杂度的任务 ===
tasks = [
    {
        "name": "简单分类",
        "desc": "不需要推理，模式匹配就能做",
        "system": "你是一个情感分类器，只回复：正面、负面、中立。不要其他内容。",
        "user": "这家餐厅的服务态度太差了，再也不会来了。",
    },
    {
        "name": "中等生成",
        "desc": "需要一定知识和组织能力",
        "system": "你是一个技术助手，回答控制在 3-5 句话。",
        "user": "解释一下 Go 的 goroutine 和 Python 的 asyncio 在实现原理上的区别。",
    },
    {
        "name": "复杂推理",
        "desc": "需要多步推理和逻辑分析",
        "system": "你是一个资深架构师，给出详细的分析。",
        "user": "设计一个支持 10 万 QPS 的短链接服务，要考虑：存储选型、缓存策略、ID 生成方案、高可用设计。给出你的架构方案和关键决策理由。",
    },
]

print("=" * 70)
print("实验1：同一任务，不同模型的 token 消耗和成本对比")
print("=" * 70)

for task in tasks:
    print(f"\n### 任务：{task['name']}（{task['desc']}）")
    print(f"    Prompt: {task['user'][:50]}...")
    print()

    results = {}

    for model in TESTABLE_MODELS:
        start = time.time()
        response = client.messages.create(
            model=model,
            max_tokens=1024,
            system=task["system"],
            messages=[{"role": "user", "content": task["user"]}],
        )
        elapsed = time.time() - start

        inp = response.usage.input_tokens
        out = response.usage.output_tokens
        cost = calc_cost(model, inp, out)
        model_short = model.split("-")[1]  # sonnet / haiku

        results[model_short] = {"input": inp, "output": out, "cost": cost, "time": elapsed}

        print(f"  {model_short:8s} | input: {inp:4d} | output: {out:4d} | "
              f"cost: ${cost:.6f} | time: {elapsed:.2f}s")
        print(f"           回答: {response.content[0].text[:80]}...")

    # 用 Sonnet 的 token 数估算 Opus 成本（token 数相近，定价不同）
    sonnet = results["sonnet"]
    opus_cost = (sonnet["input"] * 15 + sonnet["output"] * 75) / 1_000_000
    print(f"  {'opus':8s} | input: {sonnet['input']:4d} | output: ~{sonnet['output']:4d} | "
          f"cost: ${opus_cost:.6f} | (按 Sonnet token 数估算)")

    # 成本倍数
    haiku = results["haiku"]
    print(f"\n  成本比: Opus ${opus_cost:.6f} / Sonnet ${sonnet['cost']:.6f} / Haiku ${haiku['cost']:.6f}")
    print(f"  Opus 是 Haiku 的 {opus_cost/haiku['cost']:.1f} 倍")


# === 第二部分：规模化成本估算 ===
print("\n" + "=" * 70)
print("实验2：规模化成本估算")
print("=" * 70)

print("""
假设一个 AI 客服机器人：
- 日均 10,000 次对话
- 每次对话平均 5 轮
- 每轮平均 input 500 tokens, output 200 tokens
""")

daily_calls = 10000 * 5  # 50,000 次 API 调用
avg_input = 500
avg_output = 200

print(f"{'模型':12s} | {'月 input token':>14s} | {'月 output token':>14s} | {'月成本':>10s} | {'年成本':>10s}")
print("-" * 75)

for model_name, price in PRICING.items():
    short = model_name.split("-")[1]
    monthly_input = daily_calls * avg_input * 30
    monthly_output = daily_calls * avg_output * 30
    monthly_cost = (monthly_input * price["input"] + monthly_output * price["output"]) / 1_000_000
    yearly_cost = monthly_cost * 12

    print(f"{short:12s} | {monthly_input:>14,d} | {monthly_output:>14,d} | "
          f"${monthly_cost:>9,.0f} | ${yearly_cost:>9,.0f}")

print()
print("=== 思考题 ===")
print("1. 简单分类任务，Haiku 和 Sonnet 的回答质量有差异吗？如果没有，用 Sonnet 是不是浪费？")
print("2. 复杂推理任务，Haiku 的回答质量够用吗？什么时候必须用 Sonnet/Opus？")
print("3. 年成本差异这么大，如果你做模型路由（简单任务→Haiku，复杂任务→Sonnet），能省多少？")
print("4. 除了模型选择，还有什么方式降低成本？（提示：回顾 Day2-Day4 学过的内容）")
