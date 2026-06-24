# Day4 实验3：摘要压缩策略
# 思路：把早期对话压缩成一段摘要放 system prompt，只保留最近几轮原文
# 对比：纯截断 vs 摘要+截断，看信息保留和 token 成本

import anthropic
import copy

OFOX_API_KEY = "sk-of-hkMVQyFAnhLReadYGfHPuBnIaJwYNFUitdOkUdSUiAYTdiXtXWmjRfBjGiQldvwY"

client = anthropic.Anthropic(
    api_key=OFOX_API_KEY,
    base_url="https://api.ofox.io/anthropic",
)

BASE_SYSTEM = "你是一个简洁的助手，回答控制在2-3句话。"


def summarize_history(messages: list) -> str:
    """让 LLM 把对话历史压缩成一段摘要"""
    response = client.messages.create(
        model="claude-sonnet-4-6-20250627",
        max_tokens=256,
        system="你是一个对话摘要工具。把以下对话历史压缩成一段简短摘要，保留关键信息（用户身份、背景、目标、重要结论），去掉寒暄和重复。只输出摘要，不要其他内容。",
        messages=[{
            "role": "user",
            "content": "请摘要以下对话：\n\n" + "\n".join(
                f"{'用户' if m['role']=='user' else '助手'}: {m['content']}"
                for m in messages
            )
        }],
    )
    summary = response.content[0].text
    print(f"  [摘要生成] input: {response.usage.input_tokens}, output: {response.usage.output_tokens}")
    print(f"  摘要内容: {summary}\n")
    return summary


def chat(system: str, history: list, user_message: str) -> str:
    """发送消息"""
    history.append({"role": "user", "content": user_message})

    response = client.messages.create(
        model="claude-sonnet-4-6-20250627",
        max_tokens=1024,
        system=system,
        messages=history,
    )

    reply = response.content[0].text
    history.append({"role": "assistant", "content": reply})

    print(f"  [发送 {len(history)} 条消息] input: {response.usage.input_tokens}, output: {response.usage.output_tokens}")
    return reply


# === 第一步：建立一段较长的对话历史 ===
print("=== 建立对话历史（7轮）===\n")

setup_messages = [
    "我叫张三，是一个后端工程师，在字节跳动工作",
    "我最擅长的语言是 Go，用了 5 年，主要做微服务",
    "我现在在学 Python，刚学了 2 周",
    "我的目标是学习 AI 应用开发",
    "我最近在学 LLM API 调用，已经学了 streaming 和 token 计算",
    "我发现 output token 比 input 贵 5 倍，所以要控制输出长度",
    "下一步我打算学多轮对话管理和上下文截断",
]

full_history = []
for msg in setup_messages:
    print(f"用户: {msg}")
    reply = chat(BASE_SYSTEM, full_history, msg)
    print(f"助手: {reply}\n")

print(f"\n历史总消息数: {len(full_history)} 条")


# === 第二步：三种策略对比 ===
test_question = "根据我们之前的对话，介绍一下我是谁、我的技术背景、学习进展和下一步计划"

print("\n" + "="*60)
print("=== 策略对比 ===")
print(f"测试问题: {test_question}")
print("="*60)


# --- 策略A：纯截断（只保留最近2轮）---
print("\n--- 策略A：纯截断，只保留最近 2 轮 ---")
h_a = full_history[-4:]  # 最近2轮 = 4条消息
h_a_copy = copy.deepcopy(h_a)
reply_a = chat(BASE_SYSTEM, h_a_copy, test_question)
print(f"回答: {reply_a}\n")


# --- 策略B：摘要 + 最近2轮 ---
print("\n--- 策略B：摘要压缩 + 最近 2 轮 ---")

# 把早期历史（前5轮）压缩成摘要
early_history = full_history[:-4]  # 除了最近2轮之外的历史
print("正在压缩前5轮历史...")
summary = summarize_history(early_history)

# 摘要放进 system prompt
system_with_summary = f"""{BASE_SYSTEM}

以下是之前对话的摘要：
{summary}"""

h_b = copy.deepcopy(full_history[-4:])  # 最近2轮原文
reply_b = chat(system_with_summary, h_b, test_question)
print(f"回答: {reply_b}\n")


# --- 策略C：保留全部历史（基线）---
print("\n--- 策略C：保留全部历史（基线）---")
h_c = copy.deepcopy(full_history)
reply_c = chat(BASE_SYSTEM, h_c, test_question)
print(f"回答: {reply_c}\n")


print("=== 思考题 ===")
print("1. 策略B（摘要+截断）的回答质量比策略A（纯截断）好多少？接近策略C（全量）吗？")
print("2. 摘要本身花了多少 token？这笔'压缩成本'值不值？")
print("3. 如果对话持续 100 轮，三种策略的总 token 消耗分别是什么量级？")
print("4. 摘要会丢信息吗？什么样的信息最容易被摘要丢掉？")
