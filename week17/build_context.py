#!/usr/bin/env python3
"""打印 before/after Python 项目快照的审查上下文，不调用 LLM。"""

import argparse

from context_builder import context_as_json


def main():
    parser = argparse.ArgumentParser(description="构造 Python 快照的 Code Review 上下文")
    parser.add_argument("--before", required=True, help="修改前项目目录")
    parser.add_argument("--after", required=True, help="修改后项目目录")
    parser.add_argument("--output", help="可选 JSON 输出文件")
    args = parser.parse_args()
    try:
        output = context_as_json(args.before, args.after)
    except (OSError, SyntaxError, ValueError) as exc:
        parser.error(str(exc))
    if args.output:
        with open(args.output, "w", encoding="utf-8") as stream:
            stream.write(output + "\n")
        print(f"已生成：{args.output}")
    else:
        print(output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
