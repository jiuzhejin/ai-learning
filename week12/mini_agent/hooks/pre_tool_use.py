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
import re
import sys


# Day3 最小 deny-list：只拦最明显的毁灭性命令
DANGEROUS_PATTERNS = [
    r"\brm\s+-rf\s+/\s*$",
    r"\bmkfs\b",
    r"\bdd\b.*\bif=.*\bof=/dev/",
]


def main():
    raw = sys.stdin.read()
    payload = json.loads(raw)
    tool = payload.get("tool")
    args = payload.get("args", {})

    if tool == "run_command":
        command = args.get("command", "")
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
