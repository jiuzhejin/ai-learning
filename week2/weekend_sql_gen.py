"""周2 Weekend: 自然语言 → SQL 生成器（Step 2: Tool Use 强制结构化输出）"""

import json
import os
import gnureadline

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
PRICES = {
    "haiku":  (1.00, 5.00),
    "sonnet": (3.00, 15.00),
    "opus":   (15.00, 75.00),
}
MAX_MESSAGES = 20
current_model = "sonnet"
total_cost = 0.0
messages = []

# 读取 DDL
ddl_path = os.path.join(os.path.dirname(__file__), "ddl.sql")
with open(ddl_path, "r") as f:
    ddl = f.read()

SYSTEM_PROMPT = f"""你是一个 MySQL 专家。用户会用自然语言描述查询需求，你需要根据以下表结构生成正确的 SQL 语句。

<ddl>
{ddl}
</ddl>

要求：
- 只生成 SELECT 语句，不要生成 INSERT/UPDATE/DELETE
- 如果用户描述有歧义或无法生成，sql 填空字符串 ""，用 clarification 说明原因
- query_type 分类规则：有子查询→subquery，有 JOIN→join，有聚合函数或 GROUP BY→aggregation，都没有→simple"""

# Tool 定义：用 tool use 强制结构化输出
SQL_TOOL = {
    "name": "generate_sql",
    "description": "根据用户的自然语言描述生成 MySQL 查询语句",
    "input_schema": {
        "type": "object",
        "properties": {
            "sql": {
                "type": "string",
                "description": "生成的 SQL 语句",
            },
            "tables": {
                "type": "array",
                "items": {"type": "string"},
                "description": "查询涉及的表名",
            },
            "query_type": {
                "type": "string",
                "enum": ["simple", "join", "aggregation", "subquery"],
                "description": "SQL 查询类型",
            },
            "clarification": {
                "type": "string",
                "description": "无法生成 SQL 时的原因说明，正常生成时不填此字段",
            },
        },
        "required": ["sql", "tables", "query_type"],
    },
}

print("SQL 生成器 (输入 exit 退出)")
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
        elif parts[1] in MODELS:
            current_model = parts[1]
            print(f"\n已切换到: {current_model}")
        else:
            print(f"\n未知模型: {parts[1]}，可选: {', '.join(MODELS.keys())}")
        continue

    messages.append({"role": "user", "content": user_input})

    print("\nAI: 思考中...", end="", flush=True)

    response = client.messages.create(
        model=MODELS[current_model],
        max_tokens=1024,
        system=SYSTEM_PROMPT,
        messages=messages,
        tools=[SQL_TOOL],
        tool_choice={"type": "tool", "name": "generate_sql"},
    )

    # 提取 tool use 结果
    usage = response.usage
    in_price, out_price = PRICES[current_model]
    cost = (usage.input_tokens * in_price + usage.output_tokens * out_price) / 1_000_000
    total_cost += cost

    tool_block = next(b for b in response.content if b.type == "tool_use")
    result = tool_block.input

    # 输出结构化 JSON + 可视化
    print(f"\r\n{'=' * 40}")
    print(json.dumps(result, indent=2, ensure_ascii=False))
    print(f"{'=' * 40}")
    if result.get("clarification"):
        print(f"NOTE:   {result['clarification']}")
    else:
        print(f"SQL:    {result['sql']}")
    print(f"Tables: {', '.join(result['tables'])}")
    print(f"Type:   {result['query_type']}")
    print(f"{'=' * 40}")

    # 把 tool 调用结果存入对话历史（保持多轮）
    messages.append({"role": "assistant", "content": response.content})
    messages.append({
        "role": "user",
        "content": [{"type": "tool_result", "tool_use_id": tool_block.id, "content": "OK"}],
    })
    if len(messages) > MAX_MESSAGES:
        messages = messages[-MAX_MESSAGES:]

    print(f"[{current_model} | input: {usage.input_tokens} | output: {usage.output_tokens} | 本轮: ${cost:.4f} | 累计: ${total_cost:.4f}]")
    print("-" * 40)
