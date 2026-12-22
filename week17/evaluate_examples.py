#!/usr/bin/env python3
"""运行 Week17 全部样例，并比较 LLM 审查结果与 expected.json。"""

import argparse
import json
from pathlib import Path

from context_builder import build_review_context
from reviewer import call_reviewer, parse_model_json, review_prompt, validate_findings

ROOT = Path(__file__).resolve().parent
EXAMPLES = ROOT / "examples"


def review_case(case_root, model, temperature):
    context = build_review_context(case_root / "before", case_root / "after")
    content, usage, provider_model = call_reviewer(
        review_prompt(context), model, temperature
    )
    report = validate_findings(parse_model_json(content), context)
    report["meta"] = {
        "requested_model": model,
        "provider_model": provider_model,
        "temperature": temperature,
        "review_target_count": sum(item["reviewable"] for item in context["changed_symbols"]),
        "usage": usage,
    }
    return report


def verdict(expected, report):
    findings = report["findings"]
    if expected["expectation"] == "no_finding":
        return not findings, "expected no findings"
    matching = [
        item for item in findings
        if item["category"] == expected["category"]
        and (not expected.get("severity") or item["severity"] == expected["severity"])
    ]
    return bool(matching), f"expected {expected["category"]} finding"


def main():
    parser = argparse.ArgumentParser(description="评估 Week17 AI Code Review 样例")
    parser.add_argument("--model", default="deepseek-chat", help="审查模型")
    parser.add_argument("--temperature", type=float, default=0, help="审查随机性")
    parser.add_argument("--output", help="可选 JSON 评估报告输出路径")
    args = parser.parse_args()

    case_reports = []
    for case_root in sorted(path for path in EXAMPLES.iterdir() if path.is_dir()):
        expected = json.loads((case_root / "expected.json").read_text(encoding="utf-8"))
        report = review_case(case_root, args.model, args.temperature)
        passed, expectation = verdict(expected, report)
        case_reports.append({
            "case": case_root.name,
            "expected": expected,
            "expectation": expectation,
            "actual_finding_count": len(report["findings"]),
            "rejected_finding_count": len(report["rejected_findings"]),
            "passed": passed,
            "report": report,
        })
        print(f"{'PASS' if passed else 'FAIL'} {case_root.name}: {expectation}, actual={len(report['findings'])}")

    passed_count = sum(item["passed"] for item in case_reports)
    positive_cases = [item for item in case_reports if item["expected"]["expectation"] == "finding"]
    negative_cases = [item for item in case_reports if item["expected"]["expectation"] == "no_finding"]
    summary = {
        "total_cases": len(case_reports),
        "passed_cases": passed_count,
        "failed_cases": len(case_reports) - passed_count,
        "positive_cases": len(positive_cases),
        "negative_cases": len(negative_cases),
        "true_positive_cases": sum(item["passed"] for item in positive_cases),
        "true_negative_cases": sum(item["passed"] for item in negative_cases),
    }
    output = {"summary": summary, "cases": case_reports}
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    if args.output:
        Path(args.output).write_text(json.dumps(output, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"已生成：{args.output}")
    return 0 if passed_count == len(case_reports) else 1


if __name__ == "__main__":
    raise SystemExit(main())
