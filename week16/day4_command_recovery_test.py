#!/usr/bin/env python3
"""Week16 Day4：验证 run_command 一次恢复策略。

使用安全的 sh -c exit N 制造非零退出码，不调用真实模型 API。
"""

import copy
import json
import sys
from pathlib import Path

MINI_AGENT_DIR = Path(__file__).resolve().parents[1] / "week13" / "mini_agent"
sys.path.insert(0, str(MINI_AGENT_DIR))

import agent  # noqa: E402


def new_stats():
    return {
        "model_call_count": 0,
        "failed_model_call_count": 0,
        "unknown_cost_call_count": 0,
        "known_cost_total": 0.0,
        "tool_call_count": 0,
        "successful_tool_call_count": 0,
        "failed_tool_call_count": 0,
        "blocked_tool_call_count": 0,
        "tool_error_count": 0,
    }


def command_call(call_id, command):
    return {
        "id": call_id,
        "type": "function",
        "function": {
            "name": "run_command",
            "arguments": json.dumps({"command": command}),
        },
    }


def run_fixture(name, responses):
    messages = [
        {"role": "system", "content": "test system"},
        {"role": "user", "content": f"fallback fixture: {name}"},
    ]
    stats = new_stats()
    remaining = copy.deepcopy(responses)
    original_call_model = agent.call_model

    def fake_call_model(_messages):
        return remaining.pop(0), {"prompt_tokens": 1, "completion_tokens": 1}

    agent.call_model = fake_call_model
    try:
        _, _, steps = agent.run_agent_turn(messages, 1, 1, f"fixture-{name}", stats)
        results = [
            json.loads(message["content"])
            for message in messages
            if message.get("role") == "tool"
        ]
        return steps, results, remaining
    finally:
        agent.call_model = original_call_model


def main():
    first_failure_then_success = [
        {"role": "assistant", "tool_calls": [command_call("call-fail", "sh -c 'exit 7'")]},
        {"role": "assistant", "tool_calls": [command_call("call-recover", "pwd")]},
        {"role": "assistant", "content": "recovery complete"},
    ]
    steps, results, remaining = run_fixture(
        "first_failure_then_success", first_failure_then_success
    )
    assert steps == 3
    assert len(results) == 2
    assert results[0]["exit_code"] == 7
    assert results[1]["exit_code"] == 0
    assert not remaining
    print("PASS first_failure_then_success: one recovery command succeeded")

    second_failure_stops_turn = [
        {"role": "assistant", "tool_calls": [command_call("call-fail-1", "sh -c 'exit 7'")]},
        {"role": "assistant", "tool_calls": [command_call("call-fail-2", "sh -c 'exit 8'")]},
        {"role": "assistant", "content": "must not be called"},
    ]
    steps, results, remaining = run_fixture(
        "second_failure_stops_turn", second_failure_stops_turn
    )
    assert steps == 2
    assert len(results) == 2
    assert results[0]["exit_code"] == 7
    assert results[1]["exit_code"] == 8
    assert len(remaining) == 1
    print("PASS second_failure_stops_turn: no third command recovery")

    print("ALL PASS: one-recovery fallback policy completed")


if __name__ == "__main__":
    main()

