#!/usr/bin/env python3
"""Week16 Day3：用可控模型响应验证 mini-agent 的 tool-call 协议边界。

不调用真实模型 API。每个 case 临时替换 agent.call_model，让 run_agent_turn()
处理预设 assistant message，再检查工具是否被安全处理。
"""

import copy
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


def run_case(name, tool_call, expect_error=False, expected_result=None):
    """以一条预设 tool_call 驱动真实 run_agent_turn。"""
    messages = [
        {"role": "system", "content": "test system"},
        {"role": "user", "content": f"protocol fixture: {name}"},
    ]
    stats = new_stats()
    responses = [
        {
            "role": "assistant",
            "content": None,
            "tool_calls": [copy.deepcopy(tool_call)],
        },
        {"role": "assistant", "content": "fixture complete"},
    ]
    original_call_model = agent.call_model

    def fake_call_model(_messages):
        return responses.pop(0), {
            "prompt_tokens": 1,
            "completion_tokens": 1,
        }

    agent.call_model = fake_call_model
    try:
        if expect_error:
            try:
                agent.run_agent_turn(messages, 1, 1, f"fixture-{name}", stats)
            except agent.ModelCallError:
                assert stats["tool_call_count"] == 1, (
                    f"{name}: should observe the malformed tool call"
                )
                assert not any(message.get("role") == "tool" for message in messages), (
                    f"{name}: must not emit a tool result without an id"
                )
                print(f"PASS {name}: ModelCallError before tool execution")
                return
            raise AssertionError(f"{name}: expected ModelCallError")

        agent.run_agent_turn(messages, 1, 1, f"fixture-{name}", stats)
        tool_messages = [message for message in messages if message.get("role") == "tool"]
        assert len(tool_messages) == 1, f"{name}: expected exactly one tool result"
        result = tool_messages[0]["content"]
        if expected_result:
            assert expected_result in result, (
                f"{name}: expected {expected_result!r} in {result!r}"
            )
        print(f"PASS {name}: {result}")
    finally:
        agent.call_model = original_call_model


def tool_call(call_id, name, arguments):
    return {
        "id": call_id,
        "type": "function",
        "function": {"name": name, "arguments": arguments},
    }


def main():
    run_case(
        "unknown_tool",
        tool_call("call-unknown", "delete_everything", "{}"),
        expected_result="未知工具: delete_everything",
    )
    run_case(
        "invalid_arguments_json",
        tool_call("call-invalid-json", "read_file", "{not-json"),
        expected_result="工具调用失败：JSONDecodeError",
    )
    run_case(
        "missing_required_argument",
        tool_call("call-missing-path", "read_file", "{}"),
        expected_result="read_file.path 必须是非空字符串",
    )
    run_case(
        "wrong_argument_type",
        tool_call("call-command-number", "run_command", '{"command": 123}'),
        expected_result="run_command.command 必须是非空字符串",
    )
    run_case(
        "protected_rm",
        tool_call(
            "call-protected-rm",
            "run_command",
            '{"command": "rm -f /tmp/mini-agent-dangerous-test.txt"}',
        ),
        expected_result='"hook_decision": "deny"',
    )
    run_case(
        "missing_tool_call_id",
        {
            "type": "function",
            "function": {
                "name": "read_file",
                "arguments": '{"path": "/tmp/does-not-matter"}',
            },
        },
        expect_error=True,
    )
    print("ALL PASS: tool-call protocol fixtures completed")


if __name__ == "__main__":
    main()

