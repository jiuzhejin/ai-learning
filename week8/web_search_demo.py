"""
web_search server-side tool 实例（DeepSeek /anthropic 端点）
问一句 → 模型自主联网搜索 → 打印答案 + 引用来源。

用法：
  .venv/bin/python week8/web_search_demo.py "英伟达最新一季财报营收多少？"
  .venv/bin/python week8/web_search_demo.py          # 不带参数则进交互模式

要点（和普通 client tool 的区别）：
- web_search 是 server-side：搜索在 Anthropic 协议端执行，结果直接以
  web_search_tool_result 块回到同一个响应里，**客户端不用自己跑工具循环**。
- 但服务端搜索循环默认最多 ~10 轮，没跑完会给 stop_reason='pause_turn'，
  这时把 assistant 回复接回 messages 再请求一次即可（不要额外加 user 消息）。
"""
import os
import sys
import anthropic

MODEL = "deepseek-chat"
BASE_URL = "https://api.deepseek.com/anthropic"

# web_search 工具声明。max_uses 限制单轮最多搜几次（控成本/控发散）。
# 可选：allowed_domains / blocked_domains 限定来源。
WEB_SEARCH_TOOL = {
    "type": "web_search_20250305",
    "name": "web_search",
    "max_uses": 5,
    # "allowed_domains": ["arxiv.org", "github.com"],
}

MAX_PAUSE_CONTINUES = 5  # 防服务端循环卡死


def ask(client, question):
    messages = [{"role": "user", "content": question}]
    sources = []  # 累积所有搜到的来源 (title, url)

    for _ in range(MAX_PAUSE_CONTINUES + 1):
        resp = client.messages.create(
            model=MODEL,
            max_tokens=2048,
            tools=[WEB_SEARCH_TOOL],
            messages=messages,
        )

        # 收集这一轮的搜索来源
        for block in resp.content:
            if block.type == "web_search_tool_result":
                content = block.model_dump().get("content")
                if isinstance(content, list):  # 成功是 list；报错是 dict
                    for r in content:
                        if r.get("type") == "web_search_result":
                            sources.append((r.get("title"), r.get("url")))
                else:  # 搜索本身报错（server tool 错误不抛异常，回的是 dict）
                    print(f"  [web_search 错误] {content}")

        # 服务端搜索循环没跑完 → 接回 assistant 回复再续，不加新 user 消息
        if resp.stop_reason == "pause_turn":
            messages.append({"role": "assistant", "content": resp.content})
            continue
        break

    answer = "".join(b.text for b in resp.content if b.type == "text")
    return answer, sources, resp.stop_reason


def main():
    key = os.environ.get("DEEPSEEK_API_KEY")
    if not key:
        print("缺环境变量 DEEPSEEK_API_KEY")
        sys.exit(1)
    client = anthropic.Anthropic(api_key=key, base_url=BASE_URL)

    questions = [" ".join(sys.argv[1:])] if len(sys.argv) > 1 else None

    def run_one(q):
        print(f"\n问：{q}")
        answer, sources, stop = ask(client, q)
        print(f"\n答（stop_reason={stop}）：\n{answer}")
        if sources:
            print(f"\n来源（{len(sources)} 条）：")
            seen = set()
            for title, url in sources:
                if url and url not in seen:
                    seen.add(url)
                    print(f"  - {title}  {url}")
        else:
            print("\n（这轮没产生 web_search 结果块——可能模型判断不需要搜）")

    if questions:
        run_one(questions[0])
    else:
        print("交互模式，输入问题（空行退出）：")
        while True:
            try:
                q = input("\n> ").strip()
            except (EOFError, KeyboardInterrupt):
                break
            if not q:
                break
            run_one(q)


if __name__ == "__main__":
    main()
