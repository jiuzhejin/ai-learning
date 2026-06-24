# Day4 实验1: ReAct Agent
#
# Day1-2 的 loop 已经能跑了，但有几个问题：
# 1. 模型的"思考"过程不可见——你不知道它为什么选了这个 tool
# 2. 工具报错时模型可能盲目重试
# 3. 没有死循环防护（除了 max_rounds）
# 4. 没有 token 预算控制
#
# ReAct 模式（Reasoning + Acting）让每一步都显式化：
#   Thought: 我需要先看看目录结构
#   Action: list_directory(path="/Users/xxx")
#   Observation: [DIR] week1/ [DIR] week2/ ...
#   Thought: 看到了 week1 和 week2，我需要深入看 week1
#   Action: list_directory(path="/Users/xxx/week1")
#   ...
#
# 关键：Thought 不是我们加的，是模型在 text block 里自然产出的
# 我们要做的是：用 system prompt 引导 + 在日志中清晰呈现

import anthropic
import json
import os
import subprocess
import urllib.request
import urllib.error
import time

OFOX_API_KEY = "sk-of-hkMVQyFAnhLReadYGfHPuBnIaJwYNFUitdOkUdSUiAYTdiXtXWmjRfBjGiQldvwY"
client = anthropic.Anthropic(api_key=OFOX_API_KEY, base_url="https://api.ofox.io/anthropic")
MODEL = "claude-sonnet-4-6-20250627"

# ========== Tool Schemas ==========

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
        "description": "在指定目录中递归搜索文件内容，查找包含指定关键词的行。返回文件名、行号和内容，最多 20 条。",
        "input_schema": {
            "type": "object",
            "properties": {
                "pattern": {"type": "string", "description": "搜索关键词或正则表达式"},
                "path": {"type": "string", "description": "搜索目录路径，默认当前目录"}
            },
            "required": ["pattern"]
        }
    },
    {
        "name": "run_command",
        "description": "在本地执行 shell 命令并返回输出。超时 10 秒。只用于安全的只读或低风险命令。",
        "input_schema": {
            "type": "object",
            "properties": {"command": {"type": "string", "description": "shell 命令"}},
            "required": ["command"]
        }
    },
    {
        "name": "http_request",
        "description": "发送 HTTP GET 请求到指定 URL，返回状态码和响应内容（最多 2000 字符）。",
        "input_schema": {
            "type": "object",
            "properties": {"url": {"type": "string", "description": "完整 URL"}},
            "required": ["url"]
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
            ["grep", "-rn", "--include=*.py", "--include=*.md", "--include=*.txt", "--include=*.json", pattern, path],
            capture_output=True, text=True, timeout=10
        )
        lines = result.stdout.strip().split("\n")
        if not result.stdout.strip():
            return f"No matches found for '{pattern}' in {path}"
        if len(lines) > 20:
            return "\n".join(lines[:20]) + f"\n... (共 {len(lines)} 条，只显示前 20 条)"
        return "\n".join(lines)
    except Exception as e:
        return f"Error: {e}"

def run_command(command):
    try:
        result = subprocess.run(command, shell=True, capture_output=True, text=True, timeout=10)
        output = ""
        if result.stdout: output += result.stdout
        if result.stderr: output += f"[stderr] {result.stderr}"
        if not output: output = "(命令执行成功，无输出)"
        return output[:2000] + "..." if len(output) > 2000 else output
    except subprocess.TimeoutExpired:
        return "Error: 命令超时（10秒）"
    except Exception as e:
        return f"Error: {e}"

def http_request(url):
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "AI-Learning-Agent/1.0"})
        with urllib.request.urlopen(req, timeout=10) as resp:
            body = resp.read().decode("utf-8", errors="replace")
            return f"[HTTP {resp.status}]\n{body[:2000]}" + ("..." if len(body) > 2000 else "")
    except urllib.error.HTTPError as e:
        return f"Error: HTTP {e.code} - {e.reason}"
    except Exception as e:
        return f"Error: {e}"

TOOL_DISPATCH = {
    "read_file": lambda inp: read_file(inp["path"]),
    "list_directory": lambda inp: list_directory(inp["path"]),
    "grep_search": lambda inp: grep_search(inp["pattern"], inp.get("path", ".")),
    "run_command": lambda inp: run_command(inp["command"]),
    "http_request": lambda inp: http_request(inp["url"]),
}

def execute_tool(name, tool_input):
    fn = TOOL_DISPATCH.get(name)
    if fn is None:
        return f"Error: 未知工具 '{name}'，可用工具: {', '.join(TOOL_DISPATCH.keys())}"
    try:
        return fn(tool_input)
    except KeyError as e:
        return f"Error: 缺少必要参数 {e}"
    except Exception as e:
        return f"Error: 工具执行异常 - {type(e).__name__}: {e}"


# ========================================================================
# 实验 1A: 基础 ReAct — 用 system prompt 引导显式推理
# ========================================================================
# 对比 Day2 的 loop：Day2 没有 system prompt 引导思考过程
# 今天加上后，观察模型的 text block 是否更结构化

REACT_SYSTEM_PROMPT = """你是一个能使用工具的 AI 助手。在解决问题时，请遵循 ReAct 模式：

1. Thought: 先分析当前状态，思考下一步该做什么、为什么
2. Action: 调用合适的工具
3. Observation: 观察工具返回的结果
4. Thought: 基于观察结果，决定下一步

重要原则：
- 每次调用工具前，先在文本中说明你的推理过程
- 如果工具返回错误，分析原因再决定是重试、换方法、还是告诉用户
- 不要重复执行相同的操作——如果一个方法失败了，换一种方法
- 当你有足够信息回答用户时，直接回答，不要做多余的工具调用
"""

def react_agent(user_message, system_prompt=REACT_SYSTEM_PROMPT,
                max_rounds=10, token_budget=50000, verbose=True):
    """
    ReAct Agent 主循环

    相比 Day2 的改进：
    1. system prompt 引导显式推理
    2. token 预算控制（不只是轮次限制）
    3. 重复动作检测
    4. 结构化日志（Thought / Action / Observation）
    """
    if verbose:
        print(f"\n{'='*60}")
        print(f"用户: {user_message}")
        print(f"配置: max_rounds={max_rounds}, token_budget={token_budget}")
        print(f"{'='*60}")

    messages = [{"role": "user", "content": user_message}]
    total_input = 0
    total_output = 0
    action_history = []   # 记录每次 tool 调用，用于检测重复
    start_time = time.time()

    for round_num in range(1, max_rounds + 1):
        # --- token 预算检查 ---
        if total_input + total_output > token_budget:
            print(f"\n⚠️  Token 预算耗尽 ({total_input + total_output}/{token_budget})")
            print(f"强制终止。已完成 {round_num - 1} 轮。")
            break

        if verbose:
            print(f"\n--- Round {round_num} ---")

        resp = client.messages.create(
            model=MODEL,
            max_tokens=2048,
            system=system_prompt,
            tools=TOOLS,
            messages=messages,
        )

        total_input += resp.usage.input_tokens
        total_output += resp.usage.output_tokens

        if verbose:
            print(f"[tokens] in={resp.usage.input_tokens} out={resp.usage.output_tokens}"
                  f" | total={total_input + total_output}/{token_budget}")

        # --- 处理 end_turn ---
        if resp.stop_reason == "end_turn":
            for block in resp.content:
                if block.type == "text":
                    print(f"\n💬 Answer:\n{block.text}")
            break

        # --- 处理 tool_use ---
        if resp.stop_reason == "tool_use":
            messages.append({"role": "assistant", "content": resp.content})
            tool_results = []

            for block in resp.content:
                if block.type == "text" and block.text.strip():
                    # 这就是 ReAct 的 Thought 部分
                    print(f"\n🧠 Thought: {block.text}")

                elif block.type == "tool_use":
                    # ReAct 的 Action 部分
                    action_key = f"{block.name}({json.dumps(block.input, sort_keys=True)})"

                    # --- 重复动作检测 ---
                    repeat_count = action_history.count(action_key)
                    if repeat_count >= 2:
                        print(f"\n⚠️  重复动作检测: {block.name} 已用相同参数调用 {repeat_count} 次")
                        result = f"Error: 你已经用相同参数调用过 {block.name} {repeat_count} 次了，结果不会改变。请换一种方法或直接回答用户。"
                        is_error = True
                    else:
                        action_history.append(action_key)
                        print(f"\n🔧 Action: {block.name}({json.dumps(block.input, ensure_ascii=False)[:150]})")
                        result = execute_tool(block.name, block.input)
                        is_error = result.startswith("Error:")

                    # ReAct 的 Observation 部分
                    display = result[:300] + "..." if len(result) > 300 else result
                    print(f"👁️  Observation: {'❌ ' if is_error else '✅ '}{display}")

                    tool_results.append({
                        "type": "tool_result",
                        "tool_use_id": block.id,
                        "content": result,
                        **({"is_error": True} if is_error else {}),
                    })

            messages.append({"role": "user", "content": tool_results})

        else:
            print(f"\n⚠️  未预期的 stop_reason: {resp.stop_reason}")
            break

    elapsed = time.time() - start_time
    print(f"\n{'='*60}")
    print(f"统计: {round_num} 轮 | input={total_input} output={total_output}"
          f" total={total_input+total_output} | 耗时={elapsed:.1f}s")
    print(f"动作历史: {len(action_history)} 次工具调用")
    for i, action in enumerate(action_history, 1):
        print(f"  {i}. {action[:80]}")
    print(f"{'='*60}")

    return {
        "rounds": round_num,
        "total_input": total_input,
        "total_output": total_output,
        "actions": action_history,
        "elapsed": elapsed,
    }


# ========================================================================
# 实验 1B: 对比 — 无 ReAct prompt 的基础 loop
# ========================================================================

BASIC_SYSTEM_PROMPT = "你是一个能使用工具的 AI 助手。"


# ========================================================================
# 实验 2: 错误处理场景
# ========================================================================
# 设计几个会触发错误的任务，观察模型如何恢复

ERROR_TEST_CASES = {
    "2a": {
        "name": "文件不存在 — 模型能否换路径或放弃",
        "query": "读取 /Users/bytedance/ai-learning/week3/day99_not_exist.py 的内容，如果不存在就找 day1 的笔记",
    },
    "2b": {
        "name": "命令失败 — 模型能否分析 stderr 并调整",
        "query": "用 python3 执行 /tmp/nonexistent_script.py，告诉我结果",
    },
    "2c": {
        "name": "网络错误 — 模型能否识别并降级",
        "query": "从 http://thisdomaindoesnotexist12345.com/api 获取数据，如果不行就告诉我原因",
    },
    "2d": {
        "name": "多次失败 — 模型会不会陷入重试死循环",
        "query": "在 /nonexistent_path 目录下搜索包含 'hello' 的文件",
    },
}


# ========================================================================
# 实验 3: 死循环防护测试
# ========================================================================
# 给一个可能导致无限循环的任务，测试防护机制

LOOP_TEST_CASES = {
    "3a": {
        "name": "token 预算耗尽",
        "query": f"详细分析 {os.path.expanduser('~/ai-learning')} 下每一个 Python 文件的代码质量，逐个读取并点评",
        "token_budget": 10000,  # 故意给很低的预算
    },
    "3b": {
        "name": "重复动作检测",
        "query": "反复检查 /tmp 目录下有没有新文件出现（检查 3 次）",
    },
}


# ========================================================================
# 主入口
# ========================================================================
if __name__ == "__main__":
    import sys
    PROJECT = os.path.expanduser("~/ai-learning")

    experiments = {
        # 实验 1: ReAct 对比
        "1a": ("ReAct Agent", lambda: react_agent(
            f"在 {PROJECT}/week3 里找到所有实验脚本，告诉我哪个文件行数最多",
            system_prompt=REACT_SYSTEM_PROMPT,
        )),
        "1b": ("基础 Agent（无 ReAct prompt）", lambda: react_agent(
            f"在 {PROJECT}/week3 里找到所有实验脚本，告诉我哪个文件行数最多",
            system_prompt=BASIC_SYSTEM_PROMPT,
        )),
    }

    # 加入错误处理实验
    for key, case in ERROR_TEST_CASES.items():
        experiments[key] = (case["name"], lambda c=case: react_agent(c["query"]))

    # 加入死循环防护实验
    for key, case in LOOP_TEST_CASES.items():
        experiments[key] = (case["name"], lambda c=case: react_agent(
            c["query"], token_budget=c.get("token_budget", 50000)
        ))

    if len(sys.argv) > 1:
        key = sys.argv[1]
        if key in experiments:
            name, func = experiments[key]
            print(f"运行实验: {name}")
            func()
        else:
            print(f"未知: {key}")
            print(f"可选: {', '.join(sorted(experiments.keys()))}")
    else:
        print("用法: python day4_react_agent.py <实验编号>")
        print()
        for k in sorted(experiments.keys()):
            name, _ = experiments[k]
            print(f"  {k}: {name}")
