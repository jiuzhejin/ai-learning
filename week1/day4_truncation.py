# Day4 实验2：上下文截断策略
# 问题：对话越长 input token 越多，成本和延迟都线性增长
# 方案：只保留最近 N 轮，砍掉早期历史
# 观察：截断后模型还能"记住"早期内容吗？

import anthropic

OFOX_API_KEY = "sk-of-hkMVQyFAnhLReadYGfHPuBnIaJwYNFUitdOkUdSUiAYTdiXtXWmjRfBjGiQldvwY"

client = anthropic.Anthropic(
    api_key=OFOX_API_KEY,
    base_url="https://api.ofox.io/anthropic",
)

SYSTEM_PROMPT = "你是一个简洁的助手，回答控制在2-3句话。"


def chat_with_truncation(history: list, user_message: str, max_turns: int = 0) -> str:
    """
    发送消息，可选截断历史。
    max_turns=0 表示不截断（保留全部历史）
    max_turns=N 表示只保留最近 N 轮（1轮 = 1问1答 = 2条消息）
    """
    history.append({"role": "user", "content": user_message})

    # 截断：只取最近 N 轮
    if max_turns > 0:
        keep = max_turns * 2 + 1  # N 轮历史 + 当前这条 user 消息
        messages = history[-keep:]
    else:
        messages = history

    response = client.messages.create(
        model="claude-sonnet-4-6-20250627",
        max_tokens=1024,
        system=SYSTEM_PROMPT,
        messages=messages,
    )

    reply = response.content[0].text
    history.append({"role": "assistant", "content": reply})

    actual_sent = len(messages)
    print(f"  [发送 {actual_sent} 条消息] input: {response.usage.input_tokens}, output: {response.usage.output_tokens}")
    return reply


# === 场景：先聊 5 轮建立上下文，然后用不同截断策略提问 ===

# 先用完整历史聊 5 轮，建立知识背景
setup_messages = [
    "我叫张三，是一个后端工程师",
    "我最擅长的语言是 Go，用了 5 年",
    "我现在在学 Python，刚学了 2 周",
    "我的目标是学习 AI 应用开发",
    "我最近在学 LLM API 调用",
]

print("=== 第一部分：建立上下文（无截断）===\n")
full_history = []
for msg in setup_messages:
    print(f"用户: {msg}")
    reply = chat_with_truncation(full_history, msg, max_turns=0)
    print(f"助手: {reply}\n")

# === 测试：不同截断策略下，模型还记得什么？ ===
test_question = "请介绍一下我是谁，我的背景和目标是什么？"

print("\n" + "="*60)
print("=== 第二部分：截断测试 ===")
print(f"测试问题: {test_question}")
print("="*60 + "\n")

# 策略1：保留全部历史
import copy
h1 = copy.deepcopy(full_history)
print("--- 策略1：保留全部历史 ---")
reply1 = chat_with_truncation(h1, test_question, max_turns=0)
print(f"回答: {reply1}\n")

# 策略2：只保留最近 3 轮
h2 = copy.deepcopy(full_history)
print("--- 策略2：只保留最近 3 轮 ---")
reply2 = chat_with_truncation(h2, test_question, max_turns=3)
print(f"回答: {reply2}\n")

# 策略3：只保留最近 1 轮
h3 = copy.deepcopy(full_history)
print("--- 策略3：只保留最近 1 轮 ---")
reply3 = chat_with_truncation(h3, test_question, max_turns=1)
print(f"回答: {reply3}\n")

print("=== 思考题 ===")
print("1. 三种策略的回答质量差异在哪？丢了什么信息？")
print("2. 策略2保留3轮，丢掉了第1-2轮（名字、Go经验），回答里还有吗？")
print("3. 实际产品中（比如 ChatGPT），你觉得它用的是哪种策略？")
print("4. 有没有比'砍掉最早N轮'更聪明的截断方式？")
