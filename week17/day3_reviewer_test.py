#!/usr/bin/env python3
"""Week17 Day3：本地验证 review target 过滤和 finding 证据校验。"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from context_builder import build_review_context  # noqa: E402
from reviewer import review_prompt, validate_findings  # noqa: E402


def context_for(case_name):
    case_root = ROOT / "examples" / case_name
    return build_review_context(case_root / "before", case_root / "after")


def finding(severity, category, file_name, side, line, evidence, title="test finding"):
    return {
        "severity": severity,
        "category": category,
        "title": title,
        "changed_location": {"file": file_name, "side": side, "line": line},
        "impact_evidence": evidence,
        "trigger": "test trigger",
        "impact": "test impact",
        "suggestion": "test suggestion",
    }


def main():
    case_one = context_for("case_01_none_regression")
    accepted = validate_findings({
        "findings": [finding(
            "medium", "correctness", "service.py", "after", 2,
            [{"file": "handler.py", "line": 6, "reason": "direct consumer"}],
        )]
    }, case_one)
    assert len(accepted["findings"]) == 1
    assert accepted["rejected_findings"] == []
    print("PASS case_01: consumer-backed finding is accepted")

    unchanged_anchor = validate_findings({
        "findings": [finding(
            "medium", "correctness", "service.py", "after", 1,
            [{"file": "handler.py", "line": 6, "reason": "direct consumer"}],
        )]
    }, case_one)
    assert unchanged_anchor["findings"] == []
    assert unchanged_anchor["rejected_findings"][0]["reason"] == "changed_location 未指向 review target"
    print("PASS case_01: unchanged line inside target is rejected as change evidence")

    missing_reason = validate_findings({
        "findings": [finding(
            "medium", "correctness", "service.py", "after", 2,
            [{"file": "handler.py", "line": 6}],
        )]
    }, case_one)
    assert missing_reason["findings"] == []
    assert missing_reason["rejected_findings"][0]["reason"] == "impact_evidence 未命中允许的证据范围"
    print("PASS case_01: evidence without a reason is rejected")

    unsupported_high = validate_findings({
        "findings": [finding(
            "high", "correctness", "service.py", "after", 2,
            [{"file": "handler.py", "line": 6, "reason": "direct consumer"}],
        )]
    }, case_one)
    assert unsupported_high["findings"] == []
    assert unsupported_high["rejected_findings"][0]["reason"] == "high finding 缺少外部入口证据"
    print("PASS case_01: high severity without entry evidence is rejected")

    case_two = context_for("case_02_none_handled")
    prompt = review_prompt(case_two)
    assert '"symbol": "find_user"' in prompt
    assert '"symbol": "display_user"' not in prompt
    no_finding = validate_findings({"findings": []}, case_two)
    assert no_finding == {"findings": [], "rejected_findings": []}
    print("PASS case_02: only reviewable target reaches prompt; empty result is valid")

    case_three = context_for("case_03_legacy_issue")
    legacy = validate_findings({
        "findings": [finding(
            "medium", "correctness", "handler.py", "after", 6,
            [{"file": "handler.py", "line": 6, "reason": "legacy code"}],
            title="legacy issue",
        )]
    }, case_three)
    assert legacy["findings"] == []
    assert legacy["rejected_findings"][0]["reason"] == "changed_location 未指向 review target"
    print("PASS case_03: unrelated legacy finding is rejected")

    case_four = context_for("case_04_http_entry")
    entry = validate_findings({
        "findings": [finding(
            "high", "security", "api.py", "before", 6,
            [
                {"file": "api.py", "line": 4, "reason": "HTTP route entry"},
                {"file": "auth.py", "line": 3, "reason": "non-admin requests are rejected"},
            ],
            title="admin check removed",
        )]
    }, case_four)
    assert len(entry["findings"]) == 1
    print("PASS case_04: entry-evidence-backed finding is accepted")

    print("ALL PASS: Week17 Day3 finding validation")


if __name__ == "__main__":
    main()
