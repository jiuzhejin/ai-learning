# Day5 实验1: 对话记忆 — 多轮 Agent 对话中避免重复操作
#
# 问题回顾：
# - 周1 Day4 学过：API 是无状态的，每次请求带完整历史
# - Day2 的 Agent 每次 chat() 调用是独立的，不记得上一轮做过什么
# - 如果用户问"week3 有哪些文件？"→ Agent 调 list_directory
#   然后用户问"其中哪个最大？"→ Agent 又调一次 list_directory（浪费！）
#
# 解决思路：
# 方案 A: 保持 messages 跨轮 — 上一轮的 tool 结果还在历史里，模型自然不会重复调用
# 方案 B: 维护一个"已知信息"摘要 — 放 system prompt 里，告诉模型已经知道了什么
#
# 今天对比两种方案的效果和成本

import anthropic
import json
import os
import subprocess
import time

OFOX_API_KEY = "sk-of-hkMVQyFAnhLReadYGfHPuBnIaJwYNFUitdOkUdSUiAYTdiXtXWmjRfBjGiQldvwY"
client = anthropic.Anthropic(api_key=OFOX_API_KEY, base_url="https://api.ofox.io/anthropic")
MODEL = "claude-sonnet-4-6-20250627"

# ========== Tool 定义（复用 Day4）==========

TOOLS = [
    {
        "name": "read_file",
        "description": "读取指定路径文件的完整文本内容。大文件只返回前 200 行。",
        "input_schema": {
            "type": "object",
            "properties": {"path": {"type": "string", "description": "文件路径"}},
            "required": ["path"]
        }
    },
    {
        "name": "list_directory",
        "description": "列出指定目录下的所有文件和子目录，标注类型和大小。",
        "input_schema": {
            "type": "object",
            "properties": {"path": {"type": "string", "description": "目录路径"}},
            "required": ["path"]
        }
    },
    {
        "name": "grep_search",
        "description": "在指定目录中递归搜索文件内容，查找包含指定关键词的行。最多 20 条。",
        "input_schema": {
            "type": "object",
            "properties": {
                "pattern": {"type": "string", "description": "搜索关键词"},
                "path": {"type": "string", "description": "搜索目录路径"}
            },
            "required": ["pattern"]
        }
    },
    {
        "name": "run_command",
        "description": "执行 shell 命令并返回输出。超时 10 秒。只用于安全的只读命令。",
        "input_schema": {
            "type": "object",
            "properties": {"command": {"type": "string", "description": "shell 命令"}},
            "required": ["command"]
        }
    },
]

# ========== Tool 实现 ==========

def read_file(path):
    try:
        with open(path, "r", encoding="utf-8") as f:
            lines = f.readlines()
        if len(lines) > 200:
            return f"(文件共 {len(lines)} 行，只显示前 200 行)\n" + "".join(lines[:200])
        return "".join(lines)
    except FileNotFoundError:
        return f"Error: 文件不存在 - {path}"
    except Exception as e:
        return f"Error: {e}"

def list_directory(path):
    try:
        entries = sorted(os.listdir(path))
        result = []
        for name in entries:
            full = os.path.join(path, name)
            if os.path.isdir(full):
                result.append(f"  [DIR]  {name}/")
            else:
                result.append(f"  [FILE] {name}  ({os.path.getsize(full)} bytes)")
        return f"目录: {path}\n" + "\n".join(result) if result else f"目录为空: {path}"
    except FileNotFoundError:
        return f"Error: 目录不存在 - {path}"
    except Exception as e:
        return f"Error: {e}"

def grep_search(pattern, path="."):
    try:
        result = subprocess.run(
            ["grep", "-rn", "--include=*.py", "--include=*.md", pattern, path],
            capture_output=True, text=True, timeout=10
        )
        if not result.stdout.strip():
            return f"No matches for '{pattern}' in {path}"
        lines = result.stdout.strip().split("\n")
        if len(lines) > 20:
            return "\n".join(lines[:20]) + f"\n... (共 {len(lines)} 条)"
        return "\n".join(lines)
    except Exception as e:
        return f"Error: {e}"

def run_command(command):
    try:
        result = subprocess.run(command, shell=True, capture_output=True, text=True, timeout=10)
        output = result.stdout + (f"[stderr] {result.stderr}" if result.stderr else "")
        if not output: output = "(成功，无输出)"
        return output[:2000]
    except subprocess.TimeoutExpired:
        return "Error: 超时（10秒）"
    except Exception as e:
        return f"Error: {e}"

TOOL_DISPATCH = {
    "read_file": lambda inp: read_file(inp["path"]),
    "list_directory": lambda inp: list_directory(inp["path"]),
    "grep_search": lambda inp: grep_search(inp["pattern"], inp.get("path", ".")),
    "run_command": lambda inp: run_command(inp["command"]),
}

def execute_tool(name, tool_input):
    fn = TOOL_DISPATCH.get(name)
    if fn is None:
        return f"Error: 未知工具 '{name}'"
    try:
        return fn(tool_input)
    except Exception as e:
        return f"Error: {type(e).__name__}: {e}"


# ========================================================================
# 方案 A: 保持 messages 跨轮（完整历史）
# ========================================================================
# 优点：模型看到之前的 tool 结果，自然不会重复调用
# 缺点：历史越长，input tokens 越多，成本线性增长（周1 Day4 的结论）

def agent_loop(messages, system_prompt, max_rounds=10):
    """单轮 agent 处理（内部可能多轮 tool 调用）"""
    total_input = 0
    total_output = 0
    tool_calls = []

    for round_num in range(1, max_rounds + 1):
        resp = client.messages.create(
            model=MODEL,
            max_tokens=2048,
            system=system_prompt,
            tools=TOOLS,
            messages=messages,
        )
        total_input += resp.usage.input_tokens
        total_output += resp.usage.output_tokens

        if resp.stop_reason == "end_turn":
            for block in resp.content:
                if block.type == "text":
                    print(f"\n💬 Answer: {block.text[:500]}")
            # 把 assistant 回复加入历史
            messages.append({"role": "assistant", "content": resp.content})
            break

        if resp.stop_reason == "tool_use":
            messages.append({"role": "assistant", "content": resp.content})
            tool_results = []

            for block in resp.content:
                if block.type == "text" and block.text.strip():
                    print(f"  🧠 {block.text[:150]}")
                elif block.type == "tool_use":
                    print(f"  🔧 {block.name}({json.dumps(block.input, ensure_ascii=False)[:100]})")
                    result = execute_tool(block.name, block.input)
                    is_error = result.startswith("Error:")
                    print(f"  👁️ {'❌' if is_error else '✅'} {result[:200]}{'...' if len(result)>200 else ''}")
                    tool_calls.append(block.name)
                    tool_results.append({
                        "type": "tool_result",
                        "tool_use_id": block.id,
                        "content": result,
                        **({"is_error": True} if is_error else {}),
                    })

            messages.append({"role": "user", "content": tool_results})

    return {"input": total_input, "output": total_output, "tool_calls": tool_calls}


def experiment_1a_full_history():
    """方案 A: 完整历史跨轮保持"""
    print("=" * 60)
    print("方案 A: 完整历史 — messages 跨轮保持")
    print("=" * 60)

    system = "你是一个文件分析助手。使用工具回答用户的问题。如果之前的对话中已经获取过某些信息，直接使用，不要重复调用工具。"
    messages = []  # 跨轮保持
    total_stats = {"input": 0, "output": 0, "tool_calls": []}

    # 模拟 3 轮对话
    queries = [
        f"列出 {os.path.expanduser('~/ai-learning/week3')} 下的所有文件",
        "这些文件中哪个最大？",           # 信息已经在历史里了
        "读一下最大的那个文件的前几行",    # 模型需要从历史推断文件名
    ]

    for i, query in enumerate(queries, 1):
        print(f"\n--- 对话轮次 {i} ---")
        print(f"👤 用户: {query}")
        messages.append({"role": "user", "content": query})

        stats = agent_loop(messages, system)
        total_stats["input"] += stats["input"]
        total_stats["output"] += stats["output"]
        total_stats["tool_calls"].extend(stats["tool_calls"])

        print(f"  [tokens] in={stats['input']} out={stats['output']} tools={stats['tool_calls']}")

    print(f"\n{'='*60}")
    print(f"方案 A 总计:")
    print(f"  input={total_stats['input']} output={total_stats['output']}")
    print(f"  total={total_stats['input']+total_stats['output']} tokens")
    print(f"  工具调用: {total_stats['tool_calls']}")
    print(f"  messages 长度: {len(messages)} 条")
    print(f"{'='*60}")
    return total_stats


# ========================================================================
# 方案 B: 无记忆基线（每轮独立）
# ========================================================================
# 每轮 messages 从空开始，模型没有之前的上下文

def experiment_1b_no_memory():
    """方案 B: 无记忆 — 每轮独立"""
    print("\n" + "=" * 60)
    print("方案 B: 无记忆 — 每轮独立 messages")
    print("=" * 60)

    system = "你是一个文件分析助手。使用工具回答用户的问题。"
    total_stats = {"input": 0, "output": 0, "tool_calls": []}

    # 同样的 3 轮，但每轮独立
    # 注意：第 2、3 轮需要自带上下文，否则模型不知道在问什么
    queries = [
        f"列出 {os.path.expanduser('~/ai-learning/week3')} 下的所有文件",
        f"在 {os.path.expanduser('~/ai-learning/week3')} 下找到最大的文件是哪个",
        f"读一下 {os.path.expanduser('~/ai-learning/week3')} 下最大的文件的前几行",
    ]

    for i, query in enumerate(queries, 1):
        print(f"\n--- 对话轮次 {i} ---")
        print(f"👤 用户: {query}")
        messages = [{"role": "user", "content": query}]  # 每轮重新开始

        stats = agent_loop(messages, system)
        total_stats["input"] += stats["input"]
        total_stats["output"] += stats["output"]
        total_stats["tool_calls"].extend(stats["tool_calls"])

        print(f"  [tokens] in={stats['input']} out={stats['output']} tools={stats['tool_calls']}")

    print(f"\n{'='*60}")
    print(f"方案 B 总计:")
    print(f"  input={total_stats['input']} output={total_stats['output']}")
    print(f"  total={total_stats['input']+total_stats['output']} tokens")
    print(f"  工具调用: {total_stats['tool_calls']}")
    print(f"{'='*60}")
    return total_stats


# ========================================================================
# 方案 C: 摘要记忆（周1 Day4 的思路用在 Agent 上）
# ========================================================================
# 每轮结束后，把关键信息压缩成摘要放 system prompt
# 不保留完整历史，但模型知道之前做过什么

def experiment_1c_summary_memory():
    """方案 C: 摘要记忆 — 压缩历史到 system prompt"""
    print("\n" + "=" * 60)
    print("方案 C: 摘要记忆 — 压缩历史到 system prompt")
    print("=" * 60)

    base_system = "你是一个文件分析助手。使用工具回答用户的问题。如果已知信息中有相关数据，直接使用，不要重复调用工具。"
    known_info = []  # 累积已知信息
    total_stats = {"input": 0, "output": 0, "tool_calls": []}

    queries = [
        f"列出 {os.path.expanduser('~/ai-learning/week3')} 下的所有文件",
        "这些文件中哪个最大？",
        "读一下最大的那个文件的前几行",
    ]

    # 每轮结束后手动提取摘要
    summaries = [
        # 第 1 轮结束后会填充
        # 第 2 轮结束后会填充
    ]

    for i, query in enumerate(queries, 1):
        # 构建带摘要的 system prompt
        if known_info:
            system = base_system + "\n\n已知信息（之前对话获取的，不需要重复查询）:\n" + "\n".join(f"- {info}" for info in known_info)
        else:
            system = base_system

        print(f"\n--- 对话轮次 {i} ---")
        print(f"👤 用户: {query}")
        if known_info:
            print(f"  📝 已知信息: {len(known_info)} 条")

        messages = [{"role": "user", "content": query}]  # 每轮新 messages

        stats = agent_loop(messages, system)
        total_stats["input"] += stats["input"]
        total_stats["output"] += stats["output"]
        total_stats["tool_calls"].extend(stats["tool_calls"])

        print(f"  [tokens] in={stats['input']} out={stats['output']} tools={stats['tool_calls']}")

        # 手动提取摘要（生产环境可以让模型自动总结）
        if i == 1:
            known_info.append("~/ai-learning/week3 目录包含: day1_first_tool.py(6379B), day1_multi_tools.py(8537B), day2_combined_agent.py(10199B), day2_http2_push.py(10679B), day2_new_tools.py(7797B), day2_no_tools_test.py(1227B), day3_server_tools.py, day3_keepalive.py, day4_react_agent.py, day4_timeout_retry.py, day5_memory_agent.py 等")
        elif i == 2:
            known_info.append("最大的文件是 day2_http2_push.py(10679 bytes) 或 day2_combined_agent.py(10199 bytes)")

    print(f"\n{'='*60}")
    print(f"方案 C 总计:")
    print(f"  input={total_stats['input']} output={total_stats['output']}")
    print(f"  total={total_stats['input']+total_stats['output']} tokens")
    print(f"  工具调用: {total_stats['tool_calls']}")
    print(f"{'='*60}")
    return total_stats


# ========================================================================
# 主入口
# ========================================================================
if __name__ == "__main__":
    import sys

    experiments = {
        "a": ("方案 A: 完整历史", experiment_1a_full_history),
        "b": ("方案 B: 无记忆基线", experiment_1b_no_memory),
        "c": ("方案 C: 摘要记忆", experiment_1c_summary_memory),
        "all": ("全部对比", lambda: None),  # 特殊处理
    }

    if len(sys.argv) > 1:
        key = sys.argv[1]
        if key == "all":
            results = {}
            for k in ["a", "b", "c"]:
                name, func = experiments[k]
                results[k] = func()

            print("\n" + "=" * 60)
            print("三方案对比")
            print("=" * 60)
            print(f"{'方案':>10} | {'input':>8} | {'output':>8} | {'total':>8} | 工具调用")
            print("-" * 70)
            labels = {"a": "完整历史", "b": "无记忆", "c": "摘要记忆"}
            for k in ["a", "b", "c"]:
                r = results[k]
                print(f"{labels[k]:>10} | {r['input']:>8} | {r['output']:>8} | {r['input']+r['output']:>8} | {r['tool_calls']}")
        elif key in experiments:
            name, func = experiments[key]
            print(f"运行: {name}")
            func()
        else:
            print(f"未知: {key}")
    else:
        print("用法: python day5_memory_agent.py <a|b|c|all>")
        print("  a: 方案A 完整历史")
        print("  b: 方案B 无记忆基线")
        print("  c: 方案C 摘要记忆")
        print("  all: 三方案对比")
