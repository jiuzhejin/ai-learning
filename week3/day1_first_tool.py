# Day1 实验1: 跑通第一个 tool 调用
# 目标：理解完整的 agentic loop（请求 → tool_use → 执行 → tool_result → 最终回答）

import anthropic
import requests
import json

OFOX_API_KEY = "sk-of-hkMVQyFAnhLReadYGfHPuBnIaJwYNFUitdOkUdSUiAYTdiXtXWmjRfBjGiQldvwY"
client = anthropic.Anthropic(api_key=OFOX_API_KEY, base_url="https://api.ofox.io/anthropic")
MODEL = "claude-sonnet-4-6-20250627"

# ========== 1. Tool Schema（给 Claude 看的"菜单"） ==========
GET_WEATHER_SCHEMA = {
    "name": "get_weather",
    "description": "获取指定城市的当前天气信息，包括温度、天气状况、湿度和体感温度。返回格式化的天气摘要文本。适用于用户询问某地天气、温度、是否需要带伞等场景。",
    "input_schema": {
        "type": "object",
        "properties": {
            "location": {
                "type": "string",
                "description": "城市名称，支持中文或英文。例如：'Shanghai'、'北京'、'New York'"
            }
        },
        "required": ["location"]
    }
}

# ========== 2. Tool 实现（真正执行的代码，Claude 看不到） ==========
def get_weather(location: str) -> str:
    """调用 wttr.in 获取天气数据"""
    try:
        resp = requests.get(
            f"https://wttr.in/{location}?format=j1",
            timeout=10,
            headers={"Accept-Language": "zh"}
        )
        resp.raise_for_status()
        data = resp.json()

        current = data["current_condition"][0]
        temp_c = current["temp_C"]
        feels_like = current["FeelsLikeC"]
        humidity = current["humidity"]
        desc = current["lang_zh"][0]["value"] if current.get("lang_zh") else current["weatherDesc"][0]["value"]
        wind_speed = current["windspeedKmph"]

        return (
            f"地点: {location}\n"
            f"天气: {desc}\n"
            f"温度: {temp_c}°C（体感 {feels_like}°C）\n"
            f"湿度: {humidity}%\n"
            f"风速: {wind_speed} km/h"
        )
    except Exception as e:
        return f"Error: 获取天气失败 - {e}"

# ========== 3. Tool 路由（根据 name 找到对应的函数） ==========
def execute_tool(name: str, tool_input: dict) -> str:
    """根据 tool name 调用对应的函数"""
    if name == "get_weather":
        return get_weather(tool_input["location"])
    else:
        return f"Error: 未知的 tool '{name}'"

# ========== 4. Agentic Loop（核心循环） ==========
def chat(user_message: str):
    """完整的 tool use 对话循环"""
    print(f"\n{'='*60}")
    print(f"用户: {user_message}")
    print(f"{'='*60}")

    messages = [{"role": "user", "content": user_message}]
    tools = [GET_WEATHER_SCHEMA]

    round_num = 0
    while True:
        round_num += 1
        print(f"\n--- 第 {round_num} 轮请求 ---")

        resp = client.messages.create(
            model=MODEL,
            max_tokens=1024,
            tools=tools,
            messages=messages,
        )

        print(f"stop_reason: {resp.stop_reason}")
        print(f"usage: input={resp.usage.input_tokens}, output={resp.usage.output_tokens}")

        if resp.stop_reason == "end_turn":
            # 最终回答，提取 text block
            for block in resp.content:
                if block.type == "text":
                    print(f"\nClaude: {block.text}")
            break

        if resp.stop_reason == "tool_use":
            # 把 assistant 的完整响应追加到 messages
            messages.append({"role": "assistant", "content": resp.content})

            # 处理所有 tool_use blocks（可能有多个并行调用）
            tool_results = []
            for block in resp.content:
                if block.type == "text":
                    print(f"Claude 说: {block.text}")
                elif block.type == "tool_use":
                    print(f"\n[Tool 调用] name={block.name}, input={json.dumps(block.input, ensure_ascii=False)}")

                    # 执行 tool
                    result = execute_tool(block.name, block.input)
                    is_error = result.startswith("Error:")

                    print(f"[Tool 结果] {'(错误) ' if is_error else ''}{result}")

                    tool_results.append({
                        "type": "tool_result",
                        "tool_use_id": block.id,
                        "content": result,
                        **({"is_error": True} if is_error else {}),
                    })

            # 把 tool_results 作为 user 消息追加
            messages.append({"role": "user", "content": tool_results})

        else:
            # 其他 stop_reason（max_tokens, stop_sequence 等）
            print(f"意外的 stop_reason: {resp.stop_reason}")
            break

    # 打印完整的 messages 结构，方便观察
    print(f"\n--- 完整 messages 结构（共 {len(messages)} 条） ---")
    for i, msg in enumerate(messages):
        role = msg["role"]
        if isinstance(msg["content"], str):
            print(f"  [{i}] {role}: {msg['content'][:80]}...")
        elif isinstance(msg["content"], list):
            types = [b["type"] if isinstance(b, dict) else b.type for b in msg["content"]]
            print(f"  [{i}] {role}: [{', '.join(types)}]")
        else:
            # resp.content 是对象列表
            types = [b.type for b in msg["content"]]
            print(f"  [{i}] {role}: [{', '.join(types)}]")

# ========== 5. 测试用例 ==========
if __name__ == "__main__":
    # 测试1: 基础调用——模型应该调用 get_weather
    chat("上海现在天气怎么样？")

    # 测试2: 不需要 tool 的问题——模型应该直接回答，不调 tool
    chat("你好，你是谁？")

    # 测试3: 模糊问题——观察模型是猜 location 还是反问
    chat("今天适合出门吗？")

# ========== 你要观察的 ==========
# 1. stop_reason 在什么时候是 "tool_use"，什么时候是 "end_turn"？
# 2. Claude 返回的 tool_use block 里，input 是什么格式？（location 用英文还是中文？）
# 3. tool_result 送回后，Claude 的最终回答是直接复读数据还是做了整合？
# 4. 问"你好"时模型会不会调 tool？（tool_choice 默认是 auto）
# 5. 两次请求的 token 用量分别是多少？tool schema 占了多少 input tokens？
