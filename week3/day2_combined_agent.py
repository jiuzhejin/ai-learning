# Day2 实验2: 5 Tool 联合 Agent
# 目标：观察模型在工具丰富时如何规划多步调用、跨工具组合
# 工具集：Day1 的 read_file/list_directory/grep_search + 今天的 run_command/http_request

import anthropic
import json
import os
import subprocess
import urllib.request
import urllib.error

OFOX_API_KEY = "sk-of-hkMVQyFAnhLReadYGfHPuBnIaJwYNFUitdOkUdSUiAYTdiXtXWmjRfBjGiQldvwY"
client = anthropic.Anthropic(api_key=OFOX_API_KEY, base_url="https://api.ofox.io/anthropic")
MODEL = "claude-sonnet-4-6-20250627"

# ========== 1. 全部 5 个 Tool Schema ==========

READ_FILE_SCHEMA = {
    "name": "read_file",
    "description": "读取指定路径文件的完整文本内容。支持任意文本文件。返回文件内容字符串，大文件只返回前 200 行。",
    "input_schema": {
        "type": "object",
        "properties": {
            "path": {"type": "string", "description": "文件路径"}
        },
        "required": ["path"]
    }
}

LIST_DIRECTORY_SCHEMA = {
    "name": "list_directory",
    "description": "列出指定目录下的所有文件和子目录，标注类型和大小。",
    "input_schema": {
        "type": "object",
        "properties": {
            "path": {"type": "string", "description": "目录路径"}
        },
        "required": ["path"]
    }
}

GREP_SEARCH_SCHEMA = {
    "name": "grep_search",
    "description": "在指定目录中递归搜索文件内容，查找包含指定关键词的行。返回文件名、行号和内容，最多 20 条。",
    "input_schema": {
        "type": "object",
        "properties": {
            "pattern": {"type": "string", "description": "搜索关键词或正则表达式"},
            "path": {"type": "string", "description": "搜索目录路径"}
        },
        "required": ["pattern"]
    }
}

RUN_COMMAND_SCHEMA = {
    "name": "run_command",
    "description": "在本地执行 shell 命令并返回输出。超时 10 秒。注意：只用于安全的只读或低风险命令。",
    "input_schema": {
        "type": "object",
        "properties": {
            "command": {"type": "string", "description": "shell 命令"}
        },
        "required": ["command"]
    }
}

HTTP_REQUEST_SCHEMA = {
    "name": "http_request",
    "description": "发送 HTTP GET 请求到指定 URL，返回状态码和响应内容（最多 2000 字符）。",
    "input_schema": {
        "type": "object",
        "properties": {
            "url": {"type": "string", "description": "完整 URL"}
        },
        "required": ["url"]
    }
}

ALL_TOOLS = [READ_FILE_SCHEMA, LIST_DIRECTORY_SCHEMA, GREP_SEARCH_SCHEMA, RUN_COMMAND_SCHEMA, HTTP_REQUEST_SCHEMA]

# ========== 2. Tool 实现（和之前一样） ==========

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
        if result.stdout: output += f"[stdout]\n{result.stdout}"
        if result.stderr: output += f"[stderr]\n{result.stderr}"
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
            status = resp.status
            return f"[HTTP {status}]\n{body[:2000]}" + ("..." if len(body) > 2000 else "")
    except urllib.error.HTTPError as e:
        return f"Error: HTTP {e.code} - {e.reason}"
    except Exception as e:
        return f"Error: {e}"

def execute_tool(name, tool_input):
    dispatch = {
        "read_file": lambda: read_file(tool_input["path"]),
        "list_directory": lambda: list_directory(tool_input["path"]),
        "grep_search": lambda: grep_search(tool_input["pattern"], tool_input.get("path", ".")),
        "run_command": lambda: run_command(tool_input["command"]),
        "http_request": lambda: http_request(tool_input["url"]),
    }
    fn = dispatch.get(name)
    return fn() if fn else f"Error: 未知 tool '{name}'"

# ========== 3. Agentic Loop ==========
def chat(user_message):
    print(f"\n{'='*60}")
    print(f"用户: {user_message}")
    print(f"{'='*60}")

    messages = [{"role": "user", "content": user_message}]
    round_num = 0
    max_rounds = 10
    total_input = 0
    total_output = 0

    while round_num < max_rounds:
        round_num += 1
        print(f"\n--- 第 {round_num} 轮 ---")

        resp = client.messages.create(
            model=MODEL,
            max_tokens=2048,
            tools=ALL_TOOLS,
            messages=messages,
        )

        total_input += resp.usage.input_tokens
        total_output += resp.usage.output_tokens
        print(f"stop_reason: {resp.stop_reason} | usage: in={resp.usage.input_tokens} out={resp.usage.output_tokens}")

        if resp.stop_reason == "end_turn":
            for block in resp.content:
                if block.type == "text":
                    print(f"\nClaude: {block.text}")
            break

        if resp.stop_reason == "tool_use":
            messages.append({"role": "assistant", "content": resp.content})
            tool_results = []

            for block in resp.content:
                if block.type == "text":
                    print(f"Claude 说: {block.text}")
                elif block.type == "tool_use":
                    print(f"  [调用] {block.name}({json.dumps(block.input, ensure_ascii=False)[:200]})")
                    result = execute_tool(block.name, block.input)
                    is_error = result.startswith("Error:")
                    print(f"  [结果] {'❌ ' if is_error else '✅ '}{result[:300]}{'...' if len(result) > 300 else ''}")
                    tool_results.append({
                        "type": "tool_result",
                        "tool_use_id": block.id,
                        "content": result,
                        **({"is_error": True} if is_error else {}),
                    })

            messages.append({"role": "user", "content": tool_results})
        else:
            print(f"意外: {resp.stop_reason}")
            break

    print(f"\n{'='*60}")
    print(f"统计: {round_num} 轮 | 总 input={total_input} | 总 output={total_output}")
    print(f"{'='*60}")

# ========== 4. 测试用例 ==========
if __name__ == "__main__":
    PROJECT = os.path.expanduser("~/ai-learning")

    # --- D 组: 跨工具组合任务 ---

    # D1: list_directory + read_file + run_command
    # 需要多步：列目录 → 找文件 → 读内容 → 用命令分析
    # chat(f"看看 {PROJECT}/week1 有哪些 py 文件，找到其中导入了 anthropic 的文件，统计它们的平均行数")

    # D2: http_request + run_command
    # 获取外部数据 → 本地处理
    # chat("从 https://jsonplaceholder.typicode.com/posts 获取前 5 篇文章的标题，帮我生成一个 markdown 表格保存到 /tmp/posts.md")

    # D3: grep_search + read_file
    # 搜索 → 定位 → 深入阅读
    # chat(f"在 {PROJECT} 里搜索所有包含 'streaming' 的代码，挑一个最有代表性的文件，解释它的核心逻辑")

    # --- E 组: 工具选择判断 ---

    # E1: 功能重叠 — list_directory vs run_command(ls)，模型选哪个？
    # chat(f"看看 {PROJECT}/week2 下有什么文件")

    # E2: 不需要工具的问题
    # chat("解释一下 RESTful API 的设计原则")

    # E3: 模糊需求 — 模型怎么拆解？
    chat(f"帮我分析一下 {PROJECT} 这个项目的整体结构和学习进度")

    # 先跑 D1
    # chat(f"看看 {PROJECT}/week1 有哪些 py 文件，找到其中导入了 anthropic 的文件，统计它们的平均行数")

# ========== 你要观察的 ==========
# 1. D 组: 模型用了几轮？工具调用顺序合理吗？有没有冗余调用？
# 2. D2: 模型会用 run_command 写文件吗？还是用其他方式？
# 3. E1: 有 list_directory 也有 run_command(ls)，模型选哪个？为什么？
# 4. E2: 5 个工具都可用时，模型会不会"手里有锤子看什么都像钉子"？
# 5. E3: 模糊任务怎么拆解？调用顺序反映了什么思考过程？
# 6. 对比实验1 的 2 个工具 vs 现在 5 个工具，token 成本差多少？（tool schema 本身占 token）
