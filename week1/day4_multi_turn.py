# Day4 实验1：基础多轮对话
# 目标：理解多轮对话的本质——每次请求带完整历史
# 观察：input token 如何随轮次线性增长

import anthropic

OFOX_API_KEY = "sk-of-hkMVQyFAnhLReadYGfHPuBnIaJwYNFUitdOkUdSUiAYTdiXtXWmjRfBjGiQldvwY"

client = anthropic.Anthropic(
    api_key=OFOX_API_KEY,
    base_url="https://api.ofox.io/anthropic",
)

# 维护对话历史
conversation_history = []

def chat(user_message: str) -> str:
    """发送消息并维护对话历史"""
    # 追加用户消息
    conversation_history.append({"role": "user", "content": user_message})

    response = client.messages.create(
        model="claude-sonnet-4-6-20250627",
        max_tokens=1024,
        system="你是一个简洁的助手，回答控制在2-3句话。",
        messages=conversation_history,  # 每次带完整历史
    )

    assistant_message = response.content[0].text

    # 追加助手回复到历史
    conversation_history.append({"role": "assistant", "content": assistant_message})

    # 打印 token 用量
    print(f"  [第{len(conversation_history)//2}轮] input: {response.usage.input_tokens}, output: {response.usage.output_tokens}")
    return assistant_message


# === 跑 5 轮对话，观察 input token 增长 ===
questions = [
    "Python 和 Go 的并发模型有什么区别？",
    "你刚才说的 GIL 具体是怎么工作的？",        # 依赖第1轮上下文
    "那 Go 的 goroutine 调度器是怎么实现的？",    # 依赖第1轮上下文
    "对比一下两者在 Web 服务场景的性能差异",       # 需要综合前几轮
    "总结一下我们这次讨论的要点",                  # 需要全部上下文
]

print("=== 多轮对话 + Token 增长观察 ===\n")
for q in questions:
    print(f"用户: {q}")
    reply = chat(q)
    print(f"助手: {reply}\n")

# === 打印增长趋势 ===
print("\n=== 思考题 ===")
print("1. input token 每轮增长了多少？增长是线性的吗？")
print("2. 如果对话持续 50 轮，input token 大约是多少？成本呢？")
print("3. 第5轮的回答质量如何？它真的'记住'了前面的内容吗？")
