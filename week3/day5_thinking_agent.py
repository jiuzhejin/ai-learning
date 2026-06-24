# Day5 实验2: Extended Thinking + Agent
#
# 周2 Day4 的结论：
# - 简单问题 thinking 没用，复杂推理才体现价值
# - Thinking 的杀手场景是精确模拟类任务（递归执行跟踪等）
#
# 今天的问题：Agent 场景下开 thinking 有什么不同？
# - 模型的工具选择会更好吗？
# - 多步规划会更合理吗？
# - 成本划算吗？（thinking tokens 额外收费）
#
# 注意：thinking 模式下不能用 system prompt（API 限制）
# 所以 ReAct prompt 的引导方式需要调整

import anthropic
import json
import os
import subprocess
import time

OFOX_API_KEY = "sk-of-hkMVQyFAnhLReadYGfHPuBnIaJwYNFUitdOkUdSUiAYTdiXtXWmjRfBjGiQldvwY"
client = anthropic.Anthropic(api_key=OFOX_API_KEY, base_url="https://api.ofox.io/anthropic")
MODEL = "claude-sonnet-4-6-20250627"

# ========== Tool 定义 ==========

TOOLS = [
    {
        "name": "read_file",
        "description": "读取指定路径文件的完整文本内容。大文件只返回前 200 行。",
        "input_schema": {
            "type": "object",
            "properties": {"path": {"type": "string"}},
            "required": ["path"]
        }
    },
    {
        "name": "list_directory",
        "description": "列出指定目录下的所有文件和子目录，标注类型和大小。",
        "input_schema": {
            "type": "object",
            "properties": {"path": {"type": "string"}},
            "required": ["path"]
        }
    },
    {
        "name": "grep_search",
        "description": "在指定目录中递归搜索文件内容，查找包含指定关键词的行。最多 20 条。",
        "input_schema": {
            "type": "object",
            "properties": {
                "pattern": {"type": "string"},
                "path": {"type": "string"}
            },
            "required": ["pattern"]
        }
    },
    {
        "name": "run_command",
        "description": "执行 shell 命令并返回输出。超时 10 秒。只用于安全的只读命令。",
        "input_schema": {
            "type": "object",
            "properties": {"command": {"type": "string"}},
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
# Agent 循环 — 支持 thinking 和非 thinking 两种模式
# ========================================================================

def agent_run(query, use_thinking=False, thinking_budget=4096, max_rounds=10):
    """
    运行 Agent

    use_thinking=True 时：
    - 开启 extended thinking
    - 不能用 system prompt（API 限制）
    - thinking block 会出现在 content 里
    """
    mode = "thinking" if use_thinking else "normal"
    print(f"\n{'='*60}")
    print(f"模式: {mode} | query: {query[:80]}")
    print(f"{'='*60}")

    messages = [{"role": "user", "content": query}]
    total_input = 0
    total_output = 0
    thinking_tokens = 0
    tool_calls = []
    start_time = time.time()

    # 构建请求参数
    base_params = {
        "model": MODEL,
        "max_tokens": 4096,
        "tools": TOOLS,
        "messages": messages,
    }

    if use_thinking:
        base_params["thinking"] = {
            "type": "enabled",
            "budget_tokens": thinking_budget,
        }
    else:
        base_params["system"] = "你是一个文件分析助手。每次调用工具前先说明推理过程。信息足够时直接回答，不做多余调用。"

    for round_num in range(1, max_rounds + 1):
        print(f"\n--- Round {round_num} ---")

        resp = client.messages.create(**base_params)
        # 更新 messages（后续轮次需要）
        base_params["messages"] = messages

        total_input += resp.usage.input_tokens
        total_output += resp.usage.output_tokens

        # 统计 thinking tokens
        round_thinking = 0
        if hasattr(resp.usage, 'cache_creation_input_tokens'):
            pass  # 不是 thinking tokens
        # thinking tokens 在某些代理可能不返回，用 block 内容估算
        for block in resp.content:
            if block.type == "thinking":
                round_thinking = len(block.thinking) // 4  # 粗略估算

        thinking_tokens += round_thinking
        print(f"  [tokens] in={resp.usage.input_tokens} out={resp.usage.output_tokens}"
              + (f" thinking≈{round_thinking}" if round_thinking else ""))

        if resp.stop_reason == "end_turn":
            for block in resp.content:
                if block.type == "thinking":
                    print(f"  💭 Thinking: {block.thinking[:200]}...")
                elif block.type == "text":
                    print(f"\n💬 Answer: {block.text[:500]}")
            break

        if resp.stop_reason == "tool_use":
            messages.append({"role": "assistant", "content": resp.content})
            tool_results = []

            for block in resp.content:
                if block.type == "thinking":
                    print(f"  💭 Thinking: {block.thinking[:200]}...")
                elif block.type == "text" and block.text.strip():
                    print(f"  🧠 Thought: {block.text[:150]}")
                elif block.type == "tool_use":
                    print(f"  🔧 Action: {block.name}({json.dumps(block.input, ensure_ascii=False)[:100]})")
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

    elapsed = time.time() - start_time
    stats = {
        "mode": mode,
        "rounds": round_num,
        "input": total_input,
        "output": total_output,
        "thinking_tokens": thinking_tokens,
        "total": total_input + total_output,
        "tool_calls": tool_calls,
        "elapsed": elapsed,
    }

    print(f"\n{'='*60}")
    print(f"统计: {round_num} 轮 | in={total_input} out={total_output}"
          + (f" thinking≈{thinking_tokens}" if thinking_tokens else "")
          + f" | total={total_input+total_output} | {elapsed:.1f}s")
    print(f"工具: {tool_calls}")
    print(f"{'='*60}")
    return stats


# ========================================================================
# 测试用例：需要多步推理的复杂任务
# ========================================================================

PROJECT = os.path.expanduser("~/ai-learning")

# 简单任务：预期 thinking 不会带来差异
SIMPLE_TASK = f"列出 {PROJECT}/week3 下最大的 3 个 Python 文件"

# 复杂任务：需要跨文件分析、推理、综合判断
COMPLEX_TASK = f"""分析 {PROJECT}/week3 目录下的代码，回答以下问题：
1. 哪些文件之间有代码复用（相同的函数定义）？
2. 如果要重构，最应该提取成公共模块的是哪些函数？
3. 给出具体的重构建议（函数名、应该放在哪个文件）。
只看 .py 文件，不需要看 .md 文件。"""


# ========================================================================
# 主入口
# ========================================================================
if __name__ == "__main__":
    import sys

    experiments = {
        # 简单任务对比
        "1a": ("简单任务 - 普通模式", lambda: agent_run(SIMPLE_TASK, use_thinking=False)),
        "1b": ("简单任务 - thinking 模式", lambda: agent_run(SIMPLE_TASK, use_thinking=True)),
        # 复杂任务对比
        "2a": ("复杂任务 - 普通模式", lambda: agent_run(COMPLEX_TASK, use_thinking=False)),
        "2b": ("复杂任务 - thinking 模式", lambda: agent_run(COMPLEX_TASK, use_thinking=True)),
    }

    if len(sys.argv) > 1:
        key = sys.argv[1]
        if key in experiments:
            name, func = experiments[key]
            print(f"运行: {name}")
            func()
        elif key == "compare_simple":
            print("对比简单任务: 普通 vs thinking")
            r1 = agent_run(SIMPLE_TASK, use_thinking=False)
            r2 = agent_run(SIMPLE_TASK, use_thinking=True)
            print(f"\n--- 简单任务对比 ---")
            print(f"  普通:    {r1['rounds']}轮 {r1['total']}tokens {r1['elapsed']:.1f}s tools={r1['tool_calls']}")
            print(f"  thinking: {r2['rounds']}轮 {r2['total']}tokens {r2['elapsed']:.1f}s tools={r2['tool_calls']}")
        elif key == "compare_complex":
            print("对比复杂任务: 普通 vs thinking")
            r1 = agent_run(COMPLEX_TASK, use_thinking=False)
            r2 = agent_run(COMPLEX_TASK, use_thinking=True)
            print(f"\n--- 复杂任务对比 ---")
            print(f"  普通:    {r1['rounds']}轮 {r1['total']}tokens {r1['elapsed']:.1f}s tools={r1['tool_calls']}")
            print(f"  thinking: {r2['rounds']}轮 {r2['total']}tokens {r2['elapsed']:.1f}s tools={r2['tool_calls']}")
        else:
            print(f"未知: {key}")
    else:
        print("用法: python day5_thinking_agent.py <实验>")
        print("  1a: 简单任务 普通模式")
        print("  1b: 简单任务 thinking 模式")
        print("  2a: 复杂任务 普通模式")
        print("  2b: 复杂任务 thinking 模式")
        print("  compare_simple: 简单任务对比")
        print("  compare_complex: 复杂任务对比")
