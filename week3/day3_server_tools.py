# Day3 实验: Server-side Tools vs Client Tools 对比分析
#
# 由于 OFOX 代理不支持 server-side tools，本实验通过模拟响应结构来理解差异
# 后续拿到直连 API 后可补充实际调用实验

import json

# ========================================================================
# Part 1: 响应结构对比——同一个问题，两种 tool 方案
# ========================================================================

# 问题："杭州今天天气怎么样？"

# ---------- 方案 A: Client Tool ----------
# 需要 agentic loop：请求1(问题) → 响应1(tool_use) → 请求2(tool_result) → 响应2(最终回答)

# 第一轮响应：模型说"我要调工具"
CLIENT_RESPONSE_1 = {
    "id": "msg_01ABC",
    "role": "assistant",
    "stop_reason": "tool_use",          # <-- 关键：停在 tool_use，等你执行
    "content": [
        {
            "type": "text",
            "text": "我来查一下杭州的天气。"
        },
        {
            "type": "tool_use",          # <-- client tool 标记
            "id": "toolu_01XYZ",         # <-- 注意前缀: toolu_
            "name": "get_weather",
            "input": {"city": "杭州"}    # <-- 模型构造的参数
        }
    ],
    "usage": {"input_tokens": 150, "output_tokens": 45}
}

# 你需要：
# 1. 解析 tool_use block
# 2. 本地执行 get_weather(city="杭州")
# 3. 把结果拼进 messages 发第二轮请求

# 第二轮响应：模型拿到结果，给最终回答
CLIENT_RESPONSE_2 = {
    "id": "msg_01DEF",
    "role": "assistant",
    "stop_reason": "end_turn",
    "content": [
        {
            "type": "text",
            "text": "杭州今天多云，气温 22-28°C，建议带把伞。"
        }
    ],
    "usage": {"input_tokens": 280, "output_tokens": 30}
}

# Client Tool 总计: 2 次 API 请求，input 150+280=430, output 45+30=75


# ---------- 方案 B: Server-side Tool ----------
# 只需 1 次请求，Anthropic 服务端执行搜索，结果直接拼在响应里

SERVER_RESPONSE = {
    "id": "msg_01GHI",
    "role": "assistant",
    "stop_reason": "end_turn",           # <-- 关键：直接 end_turn，不是 tool_use
    "content": [
        {
            "type": "text",
            "text": "我来搜索一下杭州的天气信息。"
        },
        {
            "type": "server_tool_use",   # <-- server-side 标记（不是 tool_use）
            "id": "srvtoolu_01ABC",      # <-- 注意前缀: srvtoolu_（不是 toolu_）
            "name": "web_search",
            "input": {"query": "杭州今天天气"}
        },
        {
            "type": "web_search_tool_result",  # <-- 结果也在同一响应里
            "tool_use_id": "srvtoolu_01ABC",
            "content": [
                {
                    "type": "web_search_result",
                    "url": "https://weather.com/hangzhou",
                    "title": "杭州天气预报",
                    "encrypted_content": "<encrypted>..."  # 内容是加密的，你看不到原文
                },
                {
                    "type": "web_search_result",
                    "url": "https://tianqi.com/hangzhou",
                    "title": "杭州实时天气",
                    "encrypted_content": "<encrypted>..."
                }
            ]
        },
        {
            "type": "text",
            "text": "杭州今天多云转阴，气温 22-28°C，午后可能有阵雨，建议携带雨具。"
        }
    ],
    "usage": {
        "input_tokens": 200,
        "output_tokens": 85,
        "server_tool_use": {             # <-- 新增字段：记录 server tool 使用情况
            "web_search_requests": 1
        }
    }
}

# Server-side Tool 总计: 1 次 API 请求，input 200, output 85
# 额外费用: web_search $10/1000次 = $0.01/次


def compare_structures():
    """对比两种响应结构的关键差异"""
    print("=" * 70)
    print("Part 1: Client Tool vs Server-side Tool 响应结构对比")
    print("=" * 70)

    print("\n【Client Tool — 方案 A】")
    print(f"  API 请求次数: 2 轮")
    print(f"  第1轮 stop_reason: {CLIENT_RESPONSE_1['stop_reason']}")
    print(f"  第1轮 tool block type: {CLIENT_RESPONSE_1['content'][1]['type']}")
    print(f"  第1轮 tool ID 前缀: {CLIENT_RESPONSE_1['content'][1]['id'][:6]}...")
    print(f"  第2轮 stop_reason: {CLIENT_RESPONSE_2['stop_reason']}")
    print(f"  总 input tokens: {CLIENT_RESPONSE_1['usage']['input_tokens'] + CLIENT_RESPONSE_2['usage']['input_tokens']}")
    print(f"  总 output tokens: {CLIENT_RESPONSE_1['usage']['output_tokens'] + CLIENT_RESPONSE_2['usage']['output_tokens']}")
    print(f"  你需要做: 解析 tool_use → 本地执行 → 发结果回去")

    print("\n【Server-side Tool — 方案 B】")
    print(f"  API 请求次数: 1 轮")
    print(f"  stop_reason: {SERVER_RESPONSE['stop_reason']}")
    tool_block = SERVER_RESPONSE['content'][1]
    result_block = SERVER_RESPONSE['content'][2]
    print(f"  tool block type: {tool_block['type']}")
    print(f"  tool ID 前缀: {tool_block['id'][:9]}...")
    print(f"  result block type: {result_block['type']}")
    print(f"  搜索结果条数: {len(result_block['content'])}")
    print(f"  总 input tokens: {SERVER_RESPONSE['usage']['input_tokens']}")
    print(f"  总 output tokens: {SERVER_RESPONSE['usage']['output_tokens']}")
    print(f"  server_tool_use: {SERVER_RESPONSE['usage']['server_tool_use']}")
    print(f"  你需要做: 什么都不用做，结果已经在响应里了")

    print("\n" + "-" * 70)
    print("关键差异总结:")
    print("-" * 70)
    diffs = [
        ("block type",      "tool_use",              "server_tool_use"),
        ("ID 前缀",         "toolu_",                "srvtoolu_"),
        ("stop_reason",     "tool_use（等你执行）",   "end_turn（已完成）"),
        ("结果位置",         "你本地执行后发回去",     "同一响应的下一个 block"),
        ("API 轮次",        "至少 2 轮",              "1 轮"),
        ("你能看到原文吗",   "能（你自己执行的）",     "不能（encrypted_content）"),
        ("你能过滤结果吗",   "能（执行前后都可以）",   "不能（服务端已执行）"),
    ]
    for label, client, server in diffs:
        print(f"  {label:20s} | Client: {client:25s} | Server: {server}")


# ========================================================================
# Part 2: Agentic Loop 怎么改？——混合 client + server tools
# ========================================================================
# 实际场景：你可能同时声明 client tools 和 server-side tools
# 比如：web_search(server) + read_file(client) + run_command(client)
#
# 问题：你的 while loop 需要改吗？
#
# 答案：需要微调。核心逻辑：
# - 如果 stop_reason == "end_turn" → 结束（server-side 已处理完）
# - 如果 stop_reason == "tool_use" → 只有 client tool 需要你执行
# - 如果 stop_reason == "pause_turn" → server-side 执行太久，需要你继续发请求
#
# 关键：即使响应里有 server_tool_use block，你也不需要处理它
#       你只需要处理 type=="tool_use" 的 block

def demo_mixed_loop():
    """演示混合 tool 场景的 agentic loop"""
    print("\n" + "=" * 70)
    print("Part 2: 混合场景的 Agentic Loop 伪代码")
    print("=" * 70)

    pseudocode = """
# 混合 tools 声明
tools = [
    # server-side tools（Anthropic 执行）
    {"type": "web_search_20250305", "name": "web_search", "max_uses": 3},
    {"type": "code_execution_20250825", "name": "code_execution"},
    # client tools（你执行）
    {"name": "read_file", "description": "...", "input_schema": {...}},
    {"name": "run_command", "description": "...", "input_schema": {...}},
]

messages = [{"role": "user", "content": "..."}]

for round in range(MAX_ROUNDS):
    response = client.messages.create(model=MODEL, tools=tools, messages=messages)

    # 收集所有内容块（包括 server_tool_use 和 web_search_tool_result）
    # 这些需要原样放进 messages 保持上下文完整性
    messages.append({"role": "assistant", "content": response.content})

    # 判断是否结束
    if response.stop_reason == "end_turn":
        break  # 完成（server-side 工具结果已在响应中）

    if response.stop_reason == "pause_turn":
        # server-side 工具执行中途暂停，需要继续发请求让它跑完
        # 不需要加任何 tool_result，直接续发
        continue

    if response.stop_reason == "tool_use":
        # 只处理 client tool（type=="tool_use"），跳过 server_tool_use
        tool_results = []
        for block in response.content:
            if block.type == "tool_use":  # 注意：不是 server_tool_use
                result = execute_tool(block.name, block.input)
                tool_results.append({
                    "type": "tool_result",
                    "tool_use_id": block.id,
                    "content": result
                })
        messages.append({"role": "user", "content": tool_results})
"""
    print(pseudocode)

    print("-" * 70)
    print("和你 Day1-2 的 loop 相比，改动很小:")
    print("  1. tools 数组里多了 server-side 声明（格式不同，有 type 字段）")
    print("  2. 多了 pause_turn 的处理分支")
    print("  3. 处理 tool_use 时要跳过 server_tool_use（按 block.type 区分）")
    print("  4. assistant content 要原样保存（包含 server 结果，供后续轮次上下文）")


# ========================================================================
# Part 3: 什么时候用哪个？决策框架
# ========================================================================

def show_decision_framework():
    """Server-side vs Client tool 选型决策"""
    print("\n" + "=" * 70)
    print("Part 3: 选型决策框架")
    print("=" * 70)

    print("""
┌─────────────────────────────────────────────────────────────────┐
│                    需要工具能力                                  │
│                        │                                        │
│            ┌───────────┴───────────┐                            │
│            ▼                       ▼                            │
│    能力是通用的吗？          能力是你特有的吗？                    │
│   (搜网页、跑代码)         (读你的文件、调你的API)                │
│            │                       │                            │
│            ▼                       ▼                            │
│    用 Server-side            用 Client Tool                     │
│                                                                 │
│    优势:                     优势:                               │
│    · 零实现成本               · 完全控制执行过程                  │
│    · 不需要 loop              · 可以过滤/修改结果                 │
│    · Anthropic 维护           · 可以访问本地资源                  │
│    · 搜索质量有保障           · 可以加安全检查                    │
│                                                                 │
│    劣势:                     劣势:                               │
│    · 结果不透明(加密)         · 需要写执行代码                    │
│    · 无法过滤/定制            · 需要维护 agentic loop             │
│    · 额外按次计费             · 错误处理是你的事                  │
│    · 不支持 ZDR(部分)         · tool schema 占 token              │
│                                                                 │
│    适合:                     适合:                               │
│    · 回答实时问题             · 操作本地文件系统                  │
│    · 验证计算结果             · 调用内部 API                      │
│    · 快速原型                 · 需要安全审计的场景                │
│    · 不想自建搜索的产品       · 需要定制执行逻辑                  │
└─────────────────────────────────────────────────────────────────┘
""")

    print("混合使用场景:")
    print("  一个 Agent 同时需要搜网页(server) + 读本地代码(client)")
    print("  → web_search 用 server-side，read_file 用 client tool")
    print("  → agentic loop 只需处理 client tool 的 tool_use，server 部分自动完成")


# ========================================================================
# Part 4: code_execution 的独特价值
# ========================================================================

def show_code_execution_value():
    """code_execution 的场景和响应结构"""
    print("\n" + "=" * 70)
    print("Part 4: code_execution 的独特价值")
    print("=" * 70)

    # 模拟 code_execution 响应
    code_exec_response = {
        "content": [
            {
                "type": "text",
                "text": "让我来计算一下。"
            },
            {
                "type": "server_tool_use",
                "id": "srvtoolu_02DEF",
                "name": "code_execution",
                "input": {
                    "code": "# 模型自己写的代码\nimport math\n\nresult = sum(1/math.factorial(n) for n in range(20))\nprint(f'e ≈ {result}')\nprint(f'math.e = {math.e}')\nprint(f'误差: {abs(result - math.e):.2e}')"
                }
            },
            {
                "type": "code_execution_tool_result",
                "tool_use_id": "srvtoolu_02DEF",
                "content": [
                    {
                        "type": "code_execution_output",
                        "text": "e ≈ 2.7182818284590455\nmath.e = 2.718281828459045\n误差: 4.44e-16"
                    }
                ]
            },
            {
                "type": "text",
                "text": "通过计算前20项泰勒级数，e ≈ 2.7182818284590455，与精确值的误差仅 4.44e-16。"
            }
        ]
    }

    print("\n模拟 code_execution 响应:")
    for i, block in enumerate(code_exec_response["content"]):
        print(f"\n--- Block {i} (type={block['type']}) ---")
        if block["type"] == "text":
            print(f"  {block['text']}")
        elif block["type"] == "server_tool_use":
            print(f"  name: {block['name']}")
            print(f"  code:\n{block['input']['code']}")
        elif block["type"] == "code_execution_tool_result":
            for item in block["content"]:
                print(f"  output: {item['text']}")

    print("\n" + "-" * 70)
    print("code_execution 的杀手场景（回忆周2 Day4 的结论）:")
    print("  · 精确计算——模型心算会错，跑代码不会")
    print("  · 数据分析——给 CSV 数据让模型写代码分析")
    print("  · 验证推理——模型先推理，再写代码验证自己对不对")
    print()
    print("和 client tool run_command 的区别:")
    print("  · server: 沙箱隔离(5GB RAM, 无网络), 你不需要维护环境")
    print("  · client: 跑在你机器上, 能访问本地资源, 但安全风险是你的")
    print("  · server: Python 3.11 + 常用库(numpy/pandas/matplotlib)")
    print("  · client: 什么都能跑, 但要自己装依赖")


# ========================================================================
# Part 5: pause_turn — 一个新的 stop_reason
# ========================================================================

def show_pause_turn():
    """pause_turn: server-side tool 的特殊中断"""
    print("\n" + "=" * 70)
    print("Part 5: pause_turn — 你没见过的 stop_reason")
    print("=" * 70)

    print("""
你目前见过的 stop_reason:
  · end_turn    — 模型说完了
  · tool_use    — 模型要调 client tool，等你执行
  · max_tokens  — 输出被截断

新增:
  · pause_turn  — server-side tool 执行过程中暂停了

什么时候出现？
  模型在一次响应中调了多次 server-side tool（比如搜了 3 次网页），
  服务端觉得处理太久了，中途暂停返回部分结果。

你需要做什么？
  把当前响应原样放进 messages，再发一次请求，让它继续。
  不需要加任何 tool_result（因为不是 client tool）。

代码:
  if response.stop_reason == "pause_turn":
      messages.append({"role": "assistant", "content": response.content})
      # 直接继续下一轮请求，不需要加 tool_result
      continue
""")


# ========================================================================
# 主入口
# ========================================================================
if __name__ == "__main__":
    import sys

    parts = {
        "1": ("响应结构对比", compare_structures),
        "2": ("混合 Agentic Loop", demo_mixed_loop),
        "3": ("选型决策框架", show_decision_framework),
        "4": ("code_execution 价值", show_code_execution_value),
        "5": ("pause_turn 解析", show_pause_turn),
    }

    if len(sys.argv) > 1:
        key = sys.argv[1]
        if key in parts:
            name, func = parts[key]
            func()
        elif key == "all":
            for k, (name, func) in parts.items():
                func()
        else:
            print(f"未知: {key}. 可选: {', '.join(parts.keys())}, all")
    else:
        print("用法: python day3_server_tools.py <part>")
        print("可选: 1, 2, 3, 4, 5, all")
        print()
        for k, (name, _) in parts.items():
            print(f"  {k}: {name}")
