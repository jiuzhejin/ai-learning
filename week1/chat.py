"""周1 Weekend: 交互式聊天骨架 — 最简版"""

import gnureadline  # 修复 macOS 中文退格问题

import anthropic

client = anthropic.Anthropic(
    api_key="sk-of-hkMVQyFAnhLReadYGfHPuBnIaJwYNFUitdOkUdSUiAYTdiXtXWmjRfBjGiQldvwY",
    base_url="https://api.ofox.io/anthropic",
)

MODELS = {
    "haiku": "claude-haiku-4-5-20241022",
    "sonnet": "claude-sonnet-4-6-20250627",
    "opus": "claude-opus-4-6-20250514",
}
# 价格: $/百万token (input, output)
PRICES = {
    "haiku":  (1.00, 5.00),
    "sonnet": (3.00, 15.00),
    "opus":   (15.00, 75.00),
}
MAX_MESSAGES = 20
current_model = "haiku"
total_cost = 0.0
messages = []

print("简易聊天 (输入 exit 退出)")
print(f"当前模型: {current_model} | 输入 /model 切换模型")
print("-" * 40)

while True:
    user_input = input("\n你: ")
    if user_input.strip().lower() in ("exit", "quit"):
        print("再见!")
        break

    if user_input.strip().startswith("/model"):
        parts = user_input.strip().split()
        if len(parts) == 1:
            print(f"\n可选模型: {', '.join(MODELS.keys())}")
            print(f"当前模型: {current_model}")
            print("示例: /model sonnet")
        elif parts[1] in MODELS:
            current_model = parts[1]
            print(f"\n已切换到: {current_model}")
        else:
            print(f"\n未知模型: {parts[1]}，可选: {', '.join(MODELS.keys())}")
        continue

    messages.append({"role": "user", "content": user_input})

    print("\nAI: 思考中...", end="", flush=True)
    reply = ""
    first = True
    with client.messages.stream(
        model=MODELS[current_model],
        max_tokens=1024,
        messages=messages,
    ) as stream:
        for text in stream.text_stream:
            if first:
                print("\rAI: " + " " * 7, end="", flush=True)  # \r回行首，空格覆盖"思考中..."
                print("\rAI: ", end="", flush=True)
                first = False
            print(text, end="", flush=True)
            reply += text
    print()  # 换行
    final = stream.get_final_message()
    usage = final.usage
    in_price, out_price = PRICES[current_model]
    cost = (usage.input_tokens * in_price + usage.output_tokens * out_price) / 1_000_000
    total_cost += cost
    messages.append({"role": "assistant", "content": reply})
    if len(messages) > MAX_MESSAGES:
        messages = messages[-MAX_MESSAGES:]
    print(f"[{current_model} | input: {usage.input_tokens} | output: {usage.output_tokens} | 本轮: ${cost:.4f} | 累计: ${total_cost:.4f}]")
    print("-" * 40)
