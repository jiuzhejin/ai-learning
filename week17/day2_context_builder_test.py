#!/usr/bin/env python3
"""Week17 Day2：验证本地上下文收集只包含变更函数的直接调用方。"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from context_builder import build_review_context  # noqa: E402


def context_for(case_name):
    case_root = ROOT / "examples" / case_name
    return build_review_context(case_root / "before", case_root / "after")


def symbol(context, name):
    matches = [item for item in context["changed_symbols"] if item["symbol"] == name]
    assert len(matches) == 1, f"expected exactly one changed {name}, got {matches}"
    return matches[0]


def main():
    case_one = symbol(context_for("case_01_none_regression"), "find_user")
    assert [item["function"] for item in case_one["consumers"]] == ["display_user"]
    assert case_one["consumers"][0]["file"] == "handler.py"
    assert case_one["consumers"][0]["call_lines"] == [6]
    assert case_one["reviewable"]
    print("PASS case_01: changed find_user maps to current display_user consumer")

    case_two = symbol(context_for("case_02_none_handled"), "find_user")
    consumer_source = case_two["consumers"][0]["source"]
    assert "if user is None:" in consumer_source
    display_user = symbol(context_for("case_02_none_handled"), "display_user")
    assert not display_user["reviewable"]
    print("PASS case_02: collector preserves full consumer context for LLM judgment")

    case_three = symbol(context_for("case_03_legacy_issue"), "normalize_name")
    assert [item["function"] for item in case_three["consumers"]] == ["format_name"]
    assert "display_user" not in case_three["consumers"][0]["source"]
    print("PASS case_03: unrelated legacy display_user is excluded from context")

    case_four = symbol(context_for("case_04_http_entry"), "list_reports")
    assert case_four["consumers"] == []
    assert case_four["reviewable"]
    assert case_four["entry_evidence"] == [{
        "kind": "http_route",
        "file": "api.py",
        "line": 4,
        "reason": "@router.get(\"/reports\") 注册该函数为 HTTP 入口",
    }]
    assert case_four["removed_dependency_evidence"] == [{
        "call_name": "require_admin",
        "call_file": "api.py",
        "call_lines": [6],
        "definition_file": "auth.py",
        "definition_symbol": "require_admin",
        "definition_start_line": 1,
        "definition_end_line": 3,
        "definition_source": (
            "def require_admin(request):\n"
            "    if not request.is_admin:\n"
            "        raise PermissionError(\"admin required\")\n"
        ),
    }]
    print("PASS case_04: HTTP route registration is external reachability evidence")

    print("ALL PASS: Week17 Day2 context collection")


if __name__ == "__main__":
    main()
