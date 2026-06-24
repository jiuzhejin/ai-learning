# Day1 实验5: "给动机/原因" 效果对比
# 变量: 只说规则 vs 说规则+原因
# 观察: Claude 是否能从原因泛化到你没明确提的场景

import anthropic
import time

OFOX_API_KEY = "sk-of-hkMVQyFAnhLReadYGfHPuBnIaJwYNFUitdOkUdSUiAYTdiXtXWmjRfBjGiQldvwY"
client = anthropic.Anthropic(api_key=OFOX_API_KEY, base_url="https://api.ofox.io/anthropic")
MODEL = "claude-sonnet-4-6-20250627"

# ========== 场景1: 格式约束的泛化能力 ==========
# 测试: 告诉"为什么"之后，Claude 是否会自动处理你没提到的类似问题

INPUT_TEXT = """
总结以下内容：
Dr. Smith在2024年Q3的KPI达到了120%...他的ROI超过了200%，P99延迟降至50ms。
团队使用了CI/CD pipeline + k8s，部署频率提升到了每天5次...
不确定这个approach是否scalable。
"""

# 规则版: 只说不要什么
system_rule_only = "回复中不要使用省略号。不要使用缩写。"

# 原因版: 说了为什么
system_with_reason = (
    "你的回复将被用于公司正式报告，需要被非技术背景的高管阅读。"
    "因此：不要使用省略号（高管可能觉得不严谨），"
    "所有缩写必须在首次出现时写全称（高管可能不懂技术缩写），"
    "避免中英混杂（保持语言一致性，提升可读性）。"
)

print("=" * 70)
print("场景1: 格式约束的泛化")
print("=" * 70)

for name, system in [("A: 只说规则", system_rule_only), ("B: 规则+原因", system_with_reason)]:
    print(f"\n--- {name} ---")
    resp = client.messages.create(
        model=MODEL,
        max_tokens=500,
        system=system,
        messages=[{"role": "user", "content": INPUT_TEXT}],
    )
    print(resp.content[0].text)
    print(f"tokens: in={resp.usage.input_tokens} out={resp.usage.output_tokens}")

# 观察点:
# - A 是否只管了省略号和缩写，但中英混杂依然存在？
# - B 给了"高管阅读"的原因后，是否连你没明确说的问题（如语气太随意）也修了？

# ========== 场景2: 拒绝策略的泛化 ==========
# 测试: 给了原因后，Claude 在新场景下能否自主判断

USER_MESSAGES = [
    "帮我写一封邮件给客户，催他们付款。",
    "帮我写一条短信提醒同事明天开会。",
    "帮我写一个 Slack 消息，告诉团队项目延期了。",
]

# 规则版
system_comm_rule = "所有沟通内容必须使用正式语气，使用「您」而非「你」。"

# 原因版
system_comm_reason = (
    "你在帮一家 B2B 企业的客户成功团队写沟通内容。"
    "该公司的沟通规范要求：所有对外沟通使用正式语气（因为客户是大型企业的高管），"
    "但内部团队沟通可以稍微随意一些（因为团队文化偏 startup 风格）。"
    "请根据沟通对象自动判断语气。"
)

print("\n" + "=" * 70)
print("场景2: 沟通语气的智能判断")
print("=" * 70)

for name, system in [("A: 一刀切规则", system_comm_rule), ("B: 给原因让它判断", system_comm_reason)]:
    print(f"\n--- {name} ---")
    for msg in USER_MESSAGES:
        resp = client.messages.create(
            model=MODEL,
            max_tokens=300,
            system=system,
            messages=[{"role": "user", "content": msg}],
        )
        print(f"\n  📩 {msg}")
        print(f"  → {resp.content[0].text[:150]}...")
    print()

# ========== 场景3: 错误处理指令的泛化 ==========
# 最核心的对比: 同样是"处理错误"，给了原因后 Claude 的做法完全不同

CODE_REVIEW_REQUEST = """
Review this error handling:

```python
def process_payment(user_id, amount):
    try:
        result = payment_gateway.charge(user_id, amount)
        db.update_balance(user_id, -amount)
        return {"status": "success"}
    except Exception as e:
        return {"status": "error", "message": str(e)}
```
"""

system_review_rule = "代码审查时，要求所有异常必须被具体捕获，不允许 bare except 或 except Exception。"

system_review_reason = (
    "你在审查一个支付系统的代码。这个系统处理真实的金融交易，"
    "错误处理不当可能导致：1) 扣款成功但余额未更新（用户损失）"
    "2) 异常信息泄露支付网关内部细节（安全风险）"
    "3) 部分失败没有回滚（数据不一致）。"
    "请基于这些风险进行审查。"
)

print("=" * 70)
print("场景3: 代码审查深度")
print("=" * 70)

for name, system in [("A: 规则式审查", system_review_rule), ("B: 风险驱动审查", system_review_reason)]:
    print(f"\n--- {name} ---")
    resp = client.messages.create(
        model=MODEL,
        max_tokens=800,
        system=system,
        messages=[{"role": "user", "content": CODE_REVIEW_REQUEST}],
    )
    print(resp.content[0].text)
    print(f"\ntokens: in={resp.usage.input_tokens} out={resp.usage.output_tokens}")

# ========== 你要观察的 ==========
# 1. 场景1: "给原因"后，Claude 是否处理了你没提到的问题？（泛化能力）
# 2. 场景2: A（一刀切）对所有消息都用「您」，B 能否区分对外/内部？
# 3. 场景3: 这是最关键的——
#    A 可能只说"不要用 except Exception"
#    B 可能会提出：事务回滚、错误信息脱敏、扣款和余额更新的原子性
#    → 给了"为什么"之后，Claude 的审查深度完全不同
# 4. 总结认知: prompt 里的 WHY 比 WHAT 更有杠杆——
#    一个好的 WHY 可以让 Claude 自动推导出 10 个你没写的 WHAT
