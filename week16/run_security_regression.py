#!/usr/bin/env python3
"""Week16 本地安全回归总入口：只编排已有 Day3 / Day4 夹具。"""

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
TESTS = (
    "day3_tool_call_protocol_test.py",
    "day4_command_recovery_test.py",
)


def main():
    for test_name in TESTS:
        print(f"\\n=== RUN {test_name} ===", flush=True)
        completed = subprocess.run([sys.executable, str(ROOT / test_name)])
        if completed.returncode != 0:
            print(f"FAIL {test_name}: exit={completed.returncode}", file=sys.stderr)
            return completed.returncode
        print(f"PASS {test_name}", flush=True)
    print("\\nALL PASS: Week16 local security regression", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

