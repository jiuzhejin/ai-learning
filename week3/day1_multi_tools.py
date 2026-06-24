# Day1 实验2: 多 Tool 选择实验
# 目标：给 Claude 多个 tools，观察它如何自主选择和多步调用

import anthropic
import json
import os
import subprocess

OFOX_API_KEY = "sk-of-hkMVQyFAnhLReadYGfHPuBnIaJwYNFUitdOkUdSUiAYTdiXtXWmjRfBjGiQldvwY"
client = anthropic.Anthropic(api_key=OFOX_API_KEY, base_url="https://api.ofox.io/anthropic")
MODEL = "claude-sonnet-4-6-20250627"

# ========== 1. 定义三个 Tool Schema ==========

READ_FILE_SCHEMA = {
    "name": "read_file",
    "description": "读取指定路径文件的完整文本内容。支持任意文本文件（.py, .md, .json, .txt 等）。返回文件内容字符串。文件不存在或不可读时返回错误信息。注意：大文件只返回前 200 行。",
    "input_schema": {
        "type": "object",
        "properties": {
            "path": {
                "type": "string",
                "description": "文件的绝对路径或相对路径，例如 '/Users/bytedance/ai-learning/week1/day1_first_call.py'"
            }
        },
        "required": ["path"]
    }
}

LIST_DIRECTORY_SCHEMA = {
    "name": "list_directory",
    "description": "列出指定目录下的所有文件和子目录。每个条目标注类型（[DIR] 或 [FILE]）和文件大小。用于浏览项目结构、了解目录内容。目录不存在时返回错误信息。",
    "input_schema": {
        "type": "object",
        "properties": {
            "path": {
                "type": "string",
                "description": "目录的绝对路径或相对路径，例如 '/Users/bytedance/ai-learning/week2'"
            }
        },
        "required": ["path"]
    }
}

GREP_SEARCH_SCHEMA = {
    "name": "grep_search",
    "description": "在指定目录中递归搜索文件内容，查找包含指定关键词或正则表达式的行。返回匹配的文件名、行号和行内容。最多返回 20 条结果。用于在代码库中查找特定函数、变量、字符串等。",
    "input_schema": {
        "type": "object",
        "properties": {
            "pattern": {
                "type": "string",
                "description": "搜索的关键词或正则表达式，例如 'def main' 或 'TODO'"
            },
            "path": {
                "type": "string",
                "description": "搜索的目录路径，默认为当前目录。例如 '/Users/bytedance/ai-learning'"
            }
        },
        "required": ["pattern"]
    }
}

ALL_TOOLS = [READ_FILE_SCHEMA, LIST_DIRECTORY_SCHEMA, GREP_SEARCH_SCHEMA]

# ========== 2. Tool 实现 ==========

def read_file(path: str) -> str:
    """读取文件内容"""
    try:
        with open(path, "r", encoding="utf-8") as f:
            lines = f.readlines()
        if len(lines) > 200:
            return f"(文件共 {len(lines)} 行，只显示前 200 行)\n" + "".join(lines[:200])
        return "".join(lines)
    except FileNotFoundError:
        return f"Error: 文件不存在 - {path}"
    except Exception as e:
        return f"Error: 读取文件失败 - {e}"

def list_directory(path: str) -> str:
    """列出目录内容"""
    try:
        entries = sorted(os.listdir(path))
        result = []
        for name in entries:
            full_path = os.path.join(path, name)
            if os.path.isdir(full_path):
                result.append(f"  [DIR]  {name}/")
            else:
                size = os.path.getsize(full_path)
                result.append(f"  [FILE] {name}  ({size} bytes)")
        return f"目录: {path}\n" + "\n".join(result) if result else f"目录为空: {path}"
    except FileNotFoundError:
        return f"Error: 目录不存在 - {path}"
    except Exception as e:
        return f"Error: 列出目录失败 - {e}"

def grep_search(pattern: str, path: str = ".") -> str:
    """搜索文件内容"""
    try:
        result = subprocess.run(
            ["grep", "-rn", "--include=*.py", "--include=*.md", "--include=*.txt", "--include=*.json", pattern, path],
            capture_output=True, text=True, timeout=10
        )
        lines = result.stdout.strip().split("\n")
        if not result.stdout.strip():
            return f"No matches found for '{pattern}' in {path}"
        if len(lines) > 20:
            return "\n".join(lines[:20]) + f"\n\n... (共 {len(lines)} 条匹配，只显示前 20 条)"
        return "\n".join(lines)
    except Exception as e:
        return f"Error: 搜索失败 - {e}"

# ========== 3. Tool 路由 ==========
def execute_tool(name: str, tool_input: dict) -> str:
    if name == "read_file":
        return read_file(tool_input["path"])
    elif name == "list_directory":
        return list_directory(tool_input["path"])
    elif name == "grep_search":
        return grep_search(tool_input["pattern"], tool_input.get("path", "."))
    else:
        return f"Error: 未知的 tool '{name}'"

# ========== 4. Agentic Loop（和实验1 完全一样的结构） ==========
def chat(user_message: str):
    """完整的 tool use 对话循环"""
    print(f"\n{'='*60}")
    print(f"用户: {user_message}")
    print(f"{'='*60}")

    messages = [{"role": "user", "content": user_message}]
    tools = ALL_TOOLS  # 唯一的区别：传入多个 tools

    round_num = 0
    max_rounds = 10  # 防死循环
    while round_num < max_rounds:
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
                    print(f"\n[Tool 调用] name={block.name}, input={json.dumps(block.input, ensure_ascii=False)}")

                    result = execute_tool(block.name, block.input)
                    is_error = result.startswith("Error:")

                    # 打印结果（截断长输出）
                    display = result[:300] + "..." if len(result) > 300 else result
                    print(f"[Tool 结果] {'(错误) ' if is_error else ''}{display}")

                    tool_results.append({
                        "type": "tool_result",
                        "tool_use_id": block.id,
                        "content": result,
                        **({"is_error": True} if is_error else {}),
                    })

            messages.append({"role": "user", "content": tool_results})

        else:
            print(f"意外的 stop_reason: {resp.stop_reason}")
            break

    print(f"\n--- 对话统计: {round_num} 轮请求 ---")

# ========== 5. 测试用例 ==========
if __name__ == "__main__":
    PROJECT_DIR = os.path.expanduser("~/ai-learning/week2")

    # 测试1: 应该调 list_directory
    chat(f"看看 {PROJECT_DIR} 目录下有什么文件？")

    # 测试2: 应该调 read_file
    chat(f"读一下 {PROJECT_DIR}/day1_notes.md 的内容")

    # 测试3: 应该调 grep_search
    # chat(f"在 {PROJECT_DIR} 里搜索所有包含 'Few-shot' 的文件")

    # 测试4: 多步调用——Claude 需要先列目录再读文件（观察多轮 loop）
    # chat(f"看看 {PROJECT_DIR} 下有哪些 python 文件，挑一个最短的读给我看看")

    # 测试5: 不需要任何 tool
    # chat("解释一下什么是 RAG？")

    # 测试6: 故意给一个不存在的路径，观察 is_error 处理
    # chat("读一下 /tmp/not_exist_file_12345.py 的内容")

# ========== 你要观察的 ==========
# 1. Claude 能正确选择对应的 tool 吗？（list_directory vs read_file vs grep_search）
# 2. 测试4 需要多步调用：Claude 会先调 list_directory 再调 read_file 吗？（多轮 loop）
# 3. tool 执行出错（比如文件不存在），Claude 怎么反应？
# 4. 测试5 不需要 tool 时，stop_reason 是什么？
# 5. description 写得好坏对选择准确率影响大吗？试试把 description 改成 "TODO" 跑一次
