#!/usr/bin/env python3
"""审查两个 Python 项目快照，输出经过本地证据校验的 JSON 报告。"""

import argparse
import json
from pathlib import Path

from context_builder import build_review_context
from reviewer import call_reviewer, parse_model_json, review_prompt, validate_findings


def main():
    parser = argparse.ArgumentParser(description="Evidence-grounded AI Code Review")
    parser.add_argument("--before", required=True, help="修改前项目目录")
    parser.add_argument("--after", required=True, help="修改后项目目录")
    parser.add_argument("--model", default="deepseek-chat", help="审查模型")
    parser.add_argument("--temperature", type=float, default=0, help="审查随机性")
    parser.add_argument("--output", help="JSON 报告输出路径")
    args = parser.parse_args()
    try:
        context = build_review_context(args.before, args.after)
        prompt = review_prompt(context)
        content, usage, provider_model = call_reviewer(
            prompt, args.model, args.temperature
        )
        raw_result = parse_model_json(content)
        report = validate_findings(raw_result, context)
        report["meta"] = {
            "requested_model": args.model,
            "provider_model": provider_model,
            "temperature": args.temperature,
            "review_target_count": sum(
                item["reviewable"] for item in context["changed_symbols"]
            ),
            "usage": usage,
        }
    except (OSError, SyntaxError, ValueError) as exc:
        parser.error(str(exc))
    output = json.dumps(report, ensure_ascii=False, indent=2)
    if args.output:
        Path(args.output).write_text(output + "\n", encoding="utf-8")
        print(f"已生成：{args.output}")
    else:
        print(output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
