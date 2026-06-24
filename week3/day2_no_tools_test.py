# Day2 对比实验: 没有工具时，模型能回答需要"获取外部数据"的问题吗？
# 目的：验证模型是否从训练数据中"记住"了 jsonplaceholder 的内容

import anthropic

OFOX_API_KEY = "sk-of-hkMVQyFAnhLReadYGfHPuBnIaJwYNFUitdOkUdSUiAYTdiXtXWmjRfBjGiQldvwY"
client = anthropic.Anthropic(api_key=OFOX_API_KEY, base_url="https://api.ofox.io/anthropic")
MODEL = "claude-sonnet-4-6-20250627"

def chat_no_tools(user_message):
    print(f"\n{'='*60}")
    print(f"用户: {user_message}")
    print(f"(无任何工具)")
    print(f"{'='*60}")

    resp = client.messages.create(
        model=MODEL,
        max_tokens=2048,
        messages=[{"role": "user", "content": user_message}],
        # 注意：没有传 tools 参数
    )

    print(f"stop_reason: {resp.stop_reason}")
    print(f"usage: input={resp.usage.input_tokens}, output={resp.usage.output_tokens}")
    for block in resp.content:
        if block.type == "text":
            print(f"\nClaude: {block.text}")

if __name__ == "__main__":
    # 和 D2 完全相同的问题
    chat_no_tools("从 https://jsonplaceholder.typicode.com/posts 获取前 5 篇文章的标题，帮我生成一个 markdown 表格保存到 /tmp/posts.md")
