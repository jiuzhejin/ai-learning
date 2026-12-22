#!/usr/bin/env python3
"""pre_tool_use hook —— 复刻周11 Day1 的 hook 协议。

协议(与周11 Day1 结论对齐)：
- 输入：stdin 收到一段 JSON（本次要执行的工具名 + 参数）。
- 输出：stdout 可回写 JSON（这里用于给出拦截原因）。
- 决策靠 **exit code**，不是靠 stdout 内容：
    exit 0 = 放行
    exit 2 = 拦截（deny）
- fail-open：hook 自身逻辑异常时，主程序按“放行”处理（见 agent.py 的调用侧）。

注意周11 Day1 的正交结论：`exit 0 ≠ 无脑放行`——放行与否由“策略层”决定，
hook 只是其中一条策略通道。这里只演示危险命令拦截这一条。
"""
import sys
import json
import re

# 危险命令黑名单（演示用，命中即拦截）
DANGER = [
    r"rm\s+-rf\s+/",      # 删根
    r"rm\s+-rf\s+~",      # 删家目录
    r":\(\)\s*\{.*\|.*&\s*\}",  # fork bomb
    r"mkfs",              # 格式化
    r"dd\s+if=.*of=/dev", # 覆写块设备
]


def main():
    raw = sys.stdin.read()
    try:
        event = json.loads(raw) if raw.strip() else {}
    except Exception:
        # hook 自身解析失败 → fail-open：交给主程序按放行处理
        # （这里直接 exit 0，把“出错=放行”的语义落在 hook 侧演示一次）
        print(json.dumps({"hook_error": "cannot parse stdin"}))
        sys.exit(0)

    tool = event.get("tool")
    args = event.get("args", {})

    if tool == "run_command":
        cmd = args.get("command", "")
        for pat in DANGER:
            if re.search(pat, cmd):
                # 拦截：stdout 给原因（供人看/日志），真正的“拒绝”靠 exit 2
                print(json.dumps({"decision": "deny", "reason": f"命中危险命令模式: {pat}"}, ensure_ascii=False))
                sys.exit(2)

    # 放行
    print(json.dumps({"decision": "allow"}))
    sys.exit(0)


if __name__ == "__main__":
    main()
