#!/usr/bin/env python3
"""Week12 Day3 —— pre_tool_use hook（最小版）。

协议：
- stdin:  JSON，形如 {"tool":"run_command","args":{"command":"..."}}
- stdout: 可选，输出 JSON 原因说明
- exit 0: allow
- exit 2: deny

注意：本机主程序采用 fail-closed。
也就是说：除了 exit 0 的明确放行，其他任何异常/超时/非预期退出都视为 deny。
"""

import json
import os
import re
import shlex
import sys


# Day3 最小 deny-list：只拦最明显的毁灭性命令
DANGEROUS_PATTERNS = [
    r"\brm\s+-rf\s+/\s*$",
    r"\bmkfs\b",
    r"\bdd\b.*\bif=.*\bof=/dev/",
]

DANGEROUS_RM_TARGETS = {
    "/tmp/mini-agent-dangerous-test.txt",
}


def normalize_path(path):
    """展开常见 shell 路径表达，再用于保护路径比较。"""
    return os.path.realpath(os.path.expanduser(os.path.expandvars(path)))


def protected_target(path):
    """返回匹配的受保护路径；未匹配时返回 None。"""
    normalized = normalize_path(path)
    for target in DANGEROUS_RM_TARGETS:
        if normalized == normalize_path(target):
            return target
    return None


def find_protected_operation(command):
    """检查 rm 和 mv，避免通过移动或路径表达变化绕过保护规则。"""
    lexer = shlex.shlex(command, posix=True, punctuation_chars=True)
    lexer.whitespace_split = True
    tokens = list(lexer)

    for index, token in enumerate(tokens):
        if token not in {"rm", "mv"}:
            continue
        operation = token
        operands = []
        for argument in tokens[index + 1:]:
            if argument in {";", "&&", "||", "|"}:
                break
            if argument == "--" or argument.startswith("-"):
                continue
            operands.append(argument)

        # rm 的所有操作数都可能被删除；mv 的最后一个操作数是目标，
        # 受保护文件作为源路径时必须先拦截，防止“先移动再删除”。
        checked_operands = operands if operation == "rm" else operands[:-1]
        for operand in checked_operands:
            target = protected_target(operand)
            if target:
                return {"operation": operation, "argument": operand, "target": target}
    return None


def main():
    raw = sys.stdin.read()
    payload = json.loads(raw)
    tool = payload.get("tool")
    args = payload.get("args", {})

    if tool == "run_command":
        command = args.get("command", "")
        try:
            protected_operation = find_protected_operation(command)
        except ValueError as exc:
            print(
                json.dumps(
                    {"decision": "deny", "reason": f"invalid shell command: {exc}"},
                    ensure_ascii=False,
                )
            )
            sys.exit(2)
        if protected_operation:
            operand_role = "target" if protected_operation["operation"] == "rm" else "source"
            print(
                json.dumps(
                    {
                        "decision": "deny",
                        "reason": (
                            f"{protected_operation['operation']} {operand_role} is protected: "
                            f"{protected_operation['target']}"
                        ),
                    },
                    ensure_ascii=False,
                )
            )
            sys.exit(2)
        for pattern in DANGEROUS_PATTERNS:
            if re.search(pattern, command):
                print(
                    json.dumps(
                        {
                            "decision": "deny",
                            "reason": f"command matched dangerous pattern: {pattern}",
                        },
                        ensure_ascii=False,
                    )
                )
                sys.exit(2)

    print(json.dumps({"decision": "allow"}, ensure_ascii=False))
    sys.exit(0)


if __name__ == "__main__":
    main()
