#!/usr/bin/env python3
"""读取 mini-agent 的 session JSONL，输出简单摘要并做基础对账。"""

import json
import math
import sys
from collections import Counter


def load_events(path):
    events = []
    with open(path, "r", encoding="utf-8") as f:
        for line_no, line in enumerate(f, 1):
            if not line.strip():
                continue
            try:
                events.append(json.loads(line))
            except json.JSONDecodeError as exc:
                raise ValueError(f"第 {line_no} 行不是合法 JSON：{exc}") from exc
    return events


def money(value):
    return f"${value:.6f}" if isinstance(value, (int, float)) else "unknown"


def main():
    if len(sys.argv) != 2:
        print(f"用法：python3 {sys.argv[0]} SESSION.jsonl", file=sys.stderr)
        return 2

    path = sys.argv[1]
    try:
        events = load_events(path)
    except (OSError, ValueError) as exc:
        print(f"读取失败：{exc}", file=sys.stderr)
        return 1

    if not events:
        print("文件没有观测事件")
        return 0

    event_counts = Counter(event.get("event", "<missing>") for event in events)
    model_events = [event for event in events if event.get("event") == "model_call"]
    tool_events = [event for event in events if event.get("event") == "tool_call"]
    session_summary = next(
        (event for event in reversed(events) if event.get("event") == "session_summary"),
        None,
    )

    known_cost = sum(
        event["estimated_cost"]
        for event in model_events
        if isinstance(event.get("estimated_cost"), (int, float))
    )
    input_tokens = sum(
        event["input_tokens"]
        for event in model_events
        if isinstance(event.get("input_tokens"), (int, float))
    )
    output_tokens = sum(
        event["output_tokens"]
        for event in model_events
        if isinstance(event.get("output_tokens"), (int, float))
    )

    print(f"文件：{path}")
    print(f"事件：{dict(event_counts)}")
    if session_summary:
        print(f"session：{session_summary.get('session_id', 'unknown')}")
        print(f"状态：{session_summary.get('status', 'unknown')}")
        print(
            "轮次："
            f"完成 {session_summary.get('turns', 'unknown')}，"
            f"尝试 {session_summary.get('attempted_turns', 'unknown')}"
        )
        print(
            "模型："
            f"调用 {session_summary.get('model_calls', 'unknown')}，"
            f"失败 {session_summary.get('failed_model_calls', 'unknown')}，"
            f"未知成本调用 {session_summary.get('unknown_cost_calls', 'unknown')}"
        )
        print(
            "工具："
            f"调用 {session_summary.get('tool_calls', 'unknown')}，"
            f"成功 {session_summary.get('successful_tools', 'unknown')}，"
            f"失败 {session_summary.get('failed_tools', 'unknown')}，"
            f"阻塞 {session_summary.get('blocked_tools', 'unknown')}"
        )
        print(
            "汇总成本："
            f"{money(session_summary.get('known_cost'))}，"
            f"状态 {session_summary.get('billing_status', 'unknown')}"
        )
    else:
        print("session_summary：缺失")

    print(f"重算 token：input={input_tokens}, output={output_tokens}")
    print(f"重算已知成本：{money(known_cost)}")

    if session_summary:
        checks = {
            "model_calls": len(model_events),
            "tool_calls": len(tool_events),
            "known_input_tokens": input_tokens,
            "known_output_tokens": output_tokens,
        }
        for field, actual in checks.items():
            expected = session_summary.get(field)
            print(f"对账 {field}：{'OK' if expected == actual else f'不一致（summary={expected}）'}")

        expected_cost = session_summary.get("known_cost")
        cost_ok = isinstance(expected_cost, (int, float)) and math.isclose(
            expected_cost, known_cost, rel_tol=1e-9, abs_tol=1e-12
        )
        print(f"对账 known_cost：{'OK' if cost_ok else f'不一致（summary={expected_cost}）'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

