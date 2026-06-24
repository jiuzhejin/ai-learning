"""
Week2 Day2: System Prompt 设计 — 翻译助手对比实验
基础版 vs 角色+约束版，观察输出质量、语气、用词差异
"""

import anthropic

OFOX_API_KEY = "sk-of-hkMVQyFAnhLReadYGfHPuBnIaJwYNFUitdOkUdSUiAYTdiXtXWmjRfBjGiQldvwY"

client = anthropic.Anthropic(
    api_key=OFOX_API_KEY,
    base_url="https://api.ofox.io/anthropic",
)
MODEL = "claude-sonnet-4-6-20250627"

# ========== 两版 System Prompt ==========

SYSTEM_BASIC = "你是一个专业的英语翻译人员。用户输入中文，你翻译成英文；用户输入英文，你翻译成中文。"

SYSTEM_PRO = """你是一位资深职场英语翻译，专注于工作场景中的沟通翻译（邮件、会议、Slack 消息、文档等）。

## 你的用户
非英语母语的职场人士，英文水平中等，能看懂但写不地道。

## 翻译原则
- 用词优先选择常见、易懂的词汇，避免生僻词和过度正式的书面表达
- 保留原文的语气：正式邮件翻译成正式英文，随意的 Slack 消息翻译成自然口语
- 职场专业术语保持准确（如 OKR、stakeholder、blocker），不做简化
- 如果原文有歧义，先给出最可能的翻译，然后用括号简要说明其他理解方式

## 输出格式
- 只输出翻译结果，不加解释
- 如有歧义说明，放在翻译结果之后，用「💡」标记"""

# ========== 测试用例：覆盖不同职场场景 ==========

test_cases = [
    {
        "label": "1. 正式邮件",
        "text": "王总，关于上次会议讨论的Q3预算方案，我们已经完成了初步评估。有几个关键点需要您过目确认，方便的话我们约个时间当面沟通一下。"
    },
    {
        "label": "2. Slack 随意消息",
        "text": "哥们儿，那个接口的bug我修了，你帮我看看代码review一下呗，不急，明天之前搞定就行"
    },
    {
        "label": "3. 含歧义的句子",
        "text": "这个方案还可以，就是落地的时候可能会有点问题"
    },
    {
        "label": "4. 技术+职场混合",
        "text": "这个季度的OKR里有一项是把API的P99延迟从200ms降到100ms，目前的blocker是下游服务的响应时间不稳定，需要拉上infra团队一起对齐一下"
    },
    {
        "label": "5. 英翻中（正式）",
        "text": "I'd like to circle back on the action items from our last sync. Could you provide an ETA for the deliverables? We need to keep our stakeholders in the loop."
    },
]


def translate(system_prompt: str, text: str) -> dict:
    """调用 API 翻译，返回翻译结果和 token 用量"""
    response = client.messages.create(
        model=MODEL,
        max_tokens=1024,
        system=system_prompt,
        messages=[{"role": "user", "content": text}],
    )
    return {
        "text": response.content[0].text,
        "input_tokens": response.usage.input_tokens,
        "output_tokens": response.usage.output_tokens,
    }


def main():
    print("=" * 80)
    print("翻译助手对比实验：基础版 vs 角色+约束版")
    print("=" * 80)

    total_basic = {"input": 0, "output": 0}
    total_pro = {"input": 0, "output": 0}

    for case in test_cases:
        print(f"\n{'─' * 70}")
        print(f"📝 {case['label']}")
        print(f"原文: {case['text']}")

        basic = translate(SYSTEM_BASIC, case["text"])
        pro = translate(SYSTEM_PRO, case["text"])

        total_basic["input"] += basic["input_tokens"]
        total_basic["output"] += basic["output_tokens"]
        total_pro["input"] += pro["input_tokens"]
        total_pro["output"] += pro["output_tokens"]

        print(f"\n  [基础版] ({basic['output_tokens']} tokens)")
        print(f"  {basic['text']}")
        print(f"\n  [角色+约束版] ({pro['output_tokens']} tokens)")
        print(f"  {pro['text']}")

    # 汇总对比
    print(f"\n{'=' * 80}")
    print("Token 用量汇总")
    print(f"{'=' * 80}")
    print(f"  基础版    — input: {total_basic['input']:>5}, output: {total_basic['output']:>5}")
    print(f"  角色+约束 — input: {total_pro['input']:>5}, output: {total_pro['output']:>5}")

    # 成本估算 (Sonnet: input $3/M, output $15/M)
    cost_basic = total_basic["input"] * 3 / 1e6 + total_basic["output"] * 15 / 1e6
    cost_pro = total_pro["input"] * 3 / 1e6 + total_pro["output"] * 15 / 1e6
    print(f"\n  基础版成本: ${cost_basic:.6f}")
    print(f"  角色+约束成本: ${cost_pro:.6f}")
    print(f"  差异: {((cost_pro - cost_basic) / cost_basic * 100):+.1f}%")


if __name__ == "__main__":
    main()
