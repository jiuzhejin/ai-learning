#!/usr/bin/env python3
"""Week12 Day1-Day3 —— 最小 agent loop（read_file + edit_file + run_command）。

这是我们讨论后亲手搭的最小 agent。当前范围：
- Day1：循环层 + read_file
- Day2：edit_file（唯一字符串替换）
- Day3：run_command + pre_tool_use hook

零第三方依赖，只用 stdlib（urllib + json）。这本身就是我们聊出来的核心结论的实证：
agent loop 的本质就是「JSON over HTTP + function calling 往返」——决策在云端 LLM，
本地只负责执行工具、把结果回传模型。

凭证：用自己的 DeepSeek 裸 API key（从环境变量读），直接打 DeepSeek，
不走 TRAE 那套登录 access_token。

用法：
    python3 agent.py "读一下 /tmp/hello.txt 并总结里面写了什么"
    python3 agent.py "把 /tmp/hello.txt 里的 foo 改成 bar"
"""
import os
import sys
import json
import urllib.request
import subprocess

# --- 要素1：后端 + 凭证 ---------------------------------------------------
# 凭证 = 自己花钱买的 DeepSeek 裸 key，从环境变量读，放进 Authorization: Bearer。
# 走便宜的 deepseek-chat（学习/调试够用，省钱）。
KEY = os.environ.get("DEEPSEEK_API_KEY") or os.environ.get("LLM_API_KEY", "")
BASE = os.environ.get("DEEPSEEK_BASE_URL", "https://api.deepseek.com").rstrip("/")
MODEL = os.environ.get("MINI_AGENT_MODEL", "deepseek-chat")
HOOK_PATH = os.path.join(os.path.dirname(__file__), "hooks", "pre_tool_use.py")

# --- 要素8：兜底 ----------------------------------------------------------
# max_turns：模型停不下来时的成本保险丝 + 防死循环。Ctrl+C 由 Python 默认行为白送。
MAX_TURNS = 10

# system 消息：既定角色，也放行为约定（"先读再答、别瞎编内容"）。
SYSTEM = (
    "你是一个跑在本地的编码 agent。你只能通过调用提供的工具来观察文件系统，"
    "不要假设或编造文件内容——要先 read_file 拿到真实内容再回答。"
    "你必须严格遵守每个工具的能力边界和失败原因。"
    "如果 edit_file 因为 old_string 不唯一而失败，你不能自行改写用户目标、"
    "不能偷偷选择更长的 old_string 继续修改、也不能猜测用户想改哪一处。"
    "这时你只能向用户解释失败原因，并请求更具体的定位信息。"
    "执行 run_command 之前必须先经过本地 pre_tool_use hook 审核。"
    "如果 hook 拒绝或 hook 自身异常，命令都不能执行。"
    "任务完成后用普通文字回复用户，不要再调工具。"
)

# --- 要素2 & 4：function calling 去程 = tools 清单 --------------------------
# 工具的"前半：声明(schema)"——这是发给模型看的说明书。
# 后半"实现(代码)"在下面的工具函数里。两半必须对得上。
TOOLS = [
    {"type": "function", "function": {
        "name": "read_file",
        "description": "读取一个本地文件的完整内容",
        "parameters": {
            "type": "object",
            "properties": {"path": {"type": "string", "description": "文件绝对路径"}},
            "required": ["path"],
        },
    }},
    {"type": "function", "function": {
        "name": "edit_file",
        "description": (
            "把文件中的 old_string 替换成 new_string。"
            "old_string 必须在文件中唯一存在，否则拒绝修改。"
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "文件绝对路径"},
                "old_string": {"type": "string", "description": "要被替换的原始文本，必须唯一匹配"},
                "new_string": {"type": "string", "description": "替换后的文本"},
            },
            "required": ["path", "old_string", "new_string"],
        },
    }},
    {"type": "function", "function": {
        "name": "run_command",
        "description": "执行一条 shell 命令。执行前会先经过本地 pre_tool_use hook 审核。",
        "parameters": {
            "type": "object",
            "properties": {
                "command": {"type": "string", "description": "最终要执行的 shell 命令字符串"},
            },
            "required": ["command"],
        },
    }},
]


# --- 要素4：工具的后半 = 实现 ---------------------------------------------
# 要素7：返回 {ok, content, error} —— 用 ok 区分成败，消除"文件不存在"式歧义
# （到底是文件里写着这四个字，还是读取真失败了）。
def tool_read_file(args):
    path = args["path"]
    try:
        with open(path, "r", encoding="utf-8") as f:
            return {"ok": True, "content": f.read(), "error": None}
    except Exception as e:
        # 失败在这里被显式标成 ok:false，模型一看就知道该换路径/问用户，而不是当内容
        return {"ok": False, "content": None, "error": str(e)}


def tool_edit_file(args):
    """Day2 编辑原语：唯一字符串替换。

    先校验，再落盘：
    - 0 次命中：失败，磁盘不动
    - 1 次命中：执行替换
    - 多次命中：失败，要求模型提供更长的 old_string
    """
    path = args["path"]
    old_string = args["old_string"]
    new_string = args["new_string"]

    try:
        with open(path, "r", encoding="utf-8") as f:
            original = f.read()
    except Exception as e:
        return {"ok": False, "error": str(e)}

    match_count = original.count(old_string)
    if match_count == 0:
        return {"ok": False, "error": "old_string not found"}
    if match_count > 1:
        return {
            "ok": False,
            "error": "old_string is not unique; provide more context",
            "match_count": match_count,
        }

    updated = original.replace(old_string, new_string, 1)
    with open(path, "w", encoding="utf-8") as f:
        f.write(updated)

    return {
        "ok": True,
        "applied": True,
        "diff": f"- {old_string}\n+ {new_string}",
    }


def run_pre_tool_use_hook(tool_name, args):
    """执行前的本地硬闸。主信号只看 exit code；hook 异常按 fail-closed 处理。"""
    payload = json.dumps({"tool": tool_name, "args": args}, ensure_ascii=False)
    try:
        proc = subprocess.run(
            [sys.executable, HOOK_PATH],
            input=payload,
            text=True,
            capture_output=True,
            timeout=5,
        )
    except Exception as e:
        return {
            "allowed": False,
            "reason": f"pre_tool_use hook failed closed: {e}",
        }

    stdout = proc.stdout.strip()
    if proc.returncode == 0:
        return {"allowed": True, "reason": stdout}
    if proc.returncode == 2:
        reason = ""
        if stdout:
            try:
                parsed = json.loads(stdout)
                reason = parsed.get("reason", stdout)
            except Exception:
                reason = stdout
            return {"allowed": False, "reason": reason or "blocked by pre_tool_use hook"}
    return {
        "allowed": False,
        "reason": f"pre_tool_use hook exited unexpectedly with code {proc.returncode}",
    }


def tool_run_command(args):
    command = args["command"]
    gate = run_pre_tool_use_hook("run_command", args)
    if not gate["allowed"]:
        return {
            "ok": False,
            "stdout": "",
            "stderr": gate["reason"],
            "exit_code": None,
        }

    proc = subprocess.run(
        command,
        shell=True,
        text=True,
        capture_output=True,
    )
    return {
        "ok": proc.returncode == 0,
        "stdout": proc.stdout,
        "stderr": proc.stderr,
        "exit_code": proc.returncode,
    }


# 工具名 → 实现函数的映射。模型说要调哪个 name，就来这查对应函数。
DISPATCH = {
    "read_file": tool_read_file,
    "edit_file": tool_edit_file,
    "run_command": tool_run_command,
}


# --- 要素1：云端调用 ------------------------------------------------------
def call_model(messages):
    """把 messages + tools 发给模型，返回模型吐回的那一条 message。"""
    # 要素2 & 3：每轮都带 messages（失忆，全量重发）+ tools（失忆，清单也每轮重发）
    body = json.dumps({
        "model": MODEL,
        "messages": messages,
        "tools": TOOLS,
    }).encode()
    req = urllib.request.Request(
        BASE + "/chat/completions",
        data=body,
        headers={"Authorization": "Bearer " + KEY, "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=90) as r:
        return json.load(r)["choices"][0]["message"]


# --- 要素9：观测 ----------------------------------------------------------
def log(tag, obj=""):
    if isinstance(obj, (dict, list)):
        obj = json.dumps(obj, ensure_ascii=False)
    print(f"[{tag}] {obj}", flush=True)


# --- 主循环 ---------------------------------------------------------------
def main():
    if not KEY:
        print("缺少 DEEPSEEK_API_KEY / LLM_API_KEY 环境变量", file=sys.stderr)
        sys.exit(1)

    task = sys.argv[1] if len(sys.argv) > 1 else "介绍一下你能做什么"

    # 要素3：messages 起手 = [system, user]。之后这个 list 只增不减。
    messages = [
        {"role": "system", "content": SYSTEM},
        {"role": "user", "content": task},
    ]
    edit_attempted = False

    for turn in range(1, MAX_TURNS + 1):
        log("TURN", turn)

        # 1) 把整个 list 发给模型（模型失忆地读完）
        msg = call_model(messages)
        # 模型吐回的这条 message 必须原样追加进 list —— 下一轮它要靠这条认领自己点过的工具
        messages.append(msg)

        tool_calls = msg.get("tool_calls")

        # 要素5：终止判断只看 tool_calls，content 不参与"是否结束"的决策
        if not tool_calls:
            # 没有 tool_calls = 模型觉得任务完了，content 是给用户的回复
            log("FINAL", msg.get("content", ""))
            return

        # 要素6：同一轮的多个 tool_calls，挨个执行（今天串行），结果全部攒齐再发下一轮
        for tc in tool_calls:
            name = tc["function"]["name"]
            args = json.loads(tc["function"]["arguments"])
            log("MODEL_WANTS", {"tool": name, "args": args})
            if name == "edit_file":
                edit_attempted = True

            fn = DISPATCH.get(name)
            if fn is None:
                # 模型点了个我们没实现的工具（理论上不会，因为 tools 里只声明了 read_file）
                result = {"ok": False, "content": None, "error": f"未知工具: {name}"}
            else:
                result = fn(args)
            log("TOOL_RESULT", result)

            # Day2 的硬边界：当 edit_file 因 old_string 不唯一而失败时，
            # 不能再把决定权交回模型自由发挥，否则模型会自行扩展上下文块继续修改。
            # 这里直接中断本次 agent 流程，把澄清责任交还给用户。
            if (
                name == "edit_file"
                and not result.get("ok")
                and result.get("error") == "old_string is not unique; provide more context"
            ):
                match_count = result.get("match_count")
                log(
                    "FINAL",
                    (
                        "edit_file 失败：old_string 不唯一"
                        + (f"（命中 {match_count} 处）" if match_count is not None else "")
                        + "。当前 agent 被配置为遇到模糊编辑时立即停止，"
                        "不会自动猜测你想改哪一处。"
                    ),
                )
                return

            # 要素7：结果消息 = 外层 {role:"tool", tool_call_id, content}（协议固定写法），
            #        内层 content = {ok,content,error} 的 JSON 字符串（我们的约定）。
            #        tool_call_id 原样贴回模型给的 id —— 靠它配对。
            messages.append({
                "role": "tool",
                "tool_call_id": tc["id"],
                "content": json.dumps(result, ensure_ascii=False),
            })

        # for 走完 = 这一轮所有工具都执行完、结果都进 list 了，回到循环顶部发下一轮

    # 要素8：撞到轮数上限还没收工 —— 强制停（防死循环 + 成本保险丝）
    log("STOP", f"达到最大轮数上限 {MAX_TURNS}，强制结束")


if __name__ == "__main__":
    main()
