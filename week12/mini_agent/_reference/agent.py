#!/usr/bin/env python3
"""最小 agent 骨架 —— 周12 方向A：把周11的结论亲手跑通。

零第三方依赖，只用 stdlib（urllib + json + subprocess）。
这本身就是周11 Day2 核心结论的实证：agent loop 的本质是
「JSON over HTTP + function calling 往返」，决策在云端 LLM，
本地只负责执行工具、把结果回传模型。

后端：DeepSeek 的 OpenAI 兼容端点（/chat/completions）。
用法：
    python3 agent.py "把 /tmp/demo.txt 里的 foo 改成 bar"
可选环境变量：
    DEEPSEEK_API_KEY / LLM_API_KEY   —— 密钥
    DEEPSEEK_BASE_URL                —— 默认 https://api.deepseek.com
"""
import os
import sys
import json
import subprocess
import urllib.request

# ---------------------------------------------------------------------------
# 配置
# ---------------------------------------------------------------------------
KEY = os.environ.get("DEEPSEEK_API_KEY") or os.environ.get("LLM_API_KEY", "")
BASE = os.environ.get("DEEPSEEK_BASE_URL", "https://api.deepseek.com").rstrip("/")
MODEL = os.environ.get("MINI_AGENT_MODEL", "deepseek-chat")
HOOK = os.path.join(os.path.dirname(os.path.abspath(__file__)), "hooks", "pre_tool_use.py")
MAX_TURNS = 10

SYSTEM = (
    "你是一个跑在本地的编码 agent。你只能通过调用提供的工具来观察和修改文件系统，"
    "不要假设文件内容——要先 read_file 再改。完成任务后用普通文字回复用户，不要再调工具。"
)

# ---------------------------------------------------------------------------
# 工具定义（function calling schema）
# ---------------------------------------------------------------------------
TOOLS = [
    {"type": "function", "function": {
        "name": "read_file",
        "description": "读取一个本地文件的完整内容",
        "parameters": {"type": "object",
            "properties": {"path": {"type": "string", "description": "文件绝对路径"}},
            "required": ["path"]}}},
    {"type": "function", "function": {
        "name": "run_command",
        "description": "在 shell 里执行一条命令，返回 stdout/stderr/exit_code",
        "parameters": {"type": "object",
            "properties": {"command": {"type": "string"}},
            "required": ["command"]}}},
    {"type": "function", "function": {
        "name": "edit_file",
        "description": "把文件中的 old_string 替换成 new_string。old_string 必须在文件中唯一存在，否则拒绝修改。",
        "parameters": {"type": "object",
            "properties": {
                "path": {"type": "string"},
                "old_string": {"type": "string"},
                "new_string": {"type": "string"}},
            "required": ["path", "old_string", "new_string"]}}},
]


# ---------------------------------------------------------------------------
# 工具实现
# ---------------------------------------------------------------------------
def tool_read_file(args):
    path = args["path"]
    with open(path, "r", encoding="utf-8") as f:
        return {"ok": True, "content": f.read()}


def tool_run_command(args):
    cmd = args["command"]
    p = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=30)
    # 周11 Day1：工具结果要带 exit code 回传，模型才能判断成败
    return {"ok": p.returncode == 0, "exit_code": p.returncode,
            "stdout": p.stdout, "stderr": p.stderr}


def tool_edit_file(args):
    """复刻周11 Day3 编辑管线：先校验 → 再 apply → 成功才回执；失败不落盘。"""
    path, old, new = args["path"], args["old_string"], args["new_string"]
    # 1) 校验期（失败在这里短路，磁盘不动 —— Day3 结论）
    with open(path, "r", encoding="utf-8") as f:
        content = f.read()
    n = content.count(old)
    if n == 0:
        return {"ok": False, "error": "old_string 未找到，未修改（校验期短路，磁盘未动）"}
    if n > 1:
        return {"ok": False, "error": f"old_string 出现 {n} 次不唯一，未修改（校验期短路，磁盘未动）"}
    # 2) apply（生成 diff 是 apply 时内生的 —— Day3 结论）
    new_content = content.replace(old, new, 1)
    with open(path, "w", encoding="utf-8") as f:
        f.write(new_content)
    # 3) 回执（落盘成功后才有 —— 对应 Day3 的 patch_apply_end 唯一可信标志）
    diff = f"- {old}\n+ {new}"
    return {"ok": True, "applied": True, "unified_diff": diff}


DISPATCH = {
    "read_file": tool_read_file,
    "run_command": tool_run_command,
    "edit_file": tool_edit_file,
}


# ---------------------------------------------------------------------------
# pre_tool_use hook 调用（stdin/stdout + exit code + fail-open）
# ---------------------------------------------------------------------------
def run_hook(tool, args):
    """返回 (allowed: bool, reason: str)。hook 自身出错 → fail-open 放行。"""
    payload = json.dumps({"tool": tool, "args": args})
    try:
        p = subprocess.run([sys.executable, HOOK], input=payload,
                           capture_output=True, text=True, timeout=10)
    except Exception as e:
        # fail-open：hook 进程起不来也放行（周11 Day1 结论）
        return True, f"hook 执行异常，fail-open 放行: {e}"
    # 决策看 exit code：2 = deny，其它（含 0）= allow
    if p.returncode == 2:
        try:
            reason = json.loads(p.stdout).get("reason", "")
        except Exception:
            reason = p.stdout.strip()
        return False, reason
    return True, ""


# ---------------------------------------------------------------------------
# 云端调用
# ---------------------------------------------------------------------------
def call_model(messages):
    body = json.dumps({"model": MODEL, "messages": messages, "tools": TOOLS}).encode()
    req = urllib.request.Request(BASE + "/chat/completions", data=body,
        headers={"Authorization": "Bearer " + KEY, "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=90) as r:
        return json.load(r)["choices"][0]["message"]


# ---------------------------------------------------------------------------
# 主循环
# ---------------------------------------------------------------------------
def log(tag, obj=""):
    if isinstance(obj, (dict, list)):
        obj = json.dumps(obj, ensure_ascii=False)
    print(f"[{tag}] {obj}", flush=True)


def main():
    if not KEY:
        print("缺少 DEEPSEEK_API_KEY / LLM_API_KEY", file=sys.stderr)
        sys.exit(1)
    task = sys.argv[1] if len(sys.argv) > 1 else "介绍一下你能做什么"

    messages = [{"role": "system", "content": SYSTEM},
                {"role": "user", "content": task}]

    for turn in range(1, MAX_TURNS + 1):
        log("TURN", turn)
        msg = call_model(messages)
        messages.append(msg)
        tool_calls = msg.get("tool_calls")

        if not tool_calls:
            # 无工具调用 = 任务收尾（Day2：loop 的终止条件）
            log("FINAL", msg.get("content", ""))
            return

        # 逐个执行模型要求的工具
        for tc in tool_calls:
            name = tc["function"]["name"]
            args = json.loads(tc["function"]["arguments"])
            log("MODEL_WANTS", {"tool": name, "args": args})

            # --- hook 拦截 ---
            allowed, reason = run_hook(name, args)
            if not allowed:
                result = {"ok": False, "blocked_by_hook": True, "reason": reason}
                log("HOOK_DENY", reason)
            else:
                try:
                    result = DISPATCH[name](args)
                except Exception as e:
                    result = {"ok": False, "error": str(e)}
                log("TOOL_RESULT", result)

            # --- 工具结果必须回传模型（周11 Day2 最硬结论）---
            messages.append({
                "role": "tool",
                "tool_call_id": tc["id"],
                "content": json.dumps(result, ensure_ascii=False),
            })

    log("STOP", "达到最大轮数上限")


if __name__ == "__main__":
    main()
