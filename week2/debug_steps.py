"""调试 strict tool use 的 steps 字段问题"""

import anthropic
import json

client = anthropic.Anthropic(
    api_key="sk-of-hkMVQyFAnhLReadYGfHPuBnIaJwYNFUitdOkUdSUiAYTdiXtXWmjRfBjGiQldvwY",
    base_url="https://api.ofox.io/anthropic",
)

TOOL_SCHEMA = {
    "type": "object",
    "properties": {
        "severity": {"type": "string", "enum": ["low", "medium", "high", "critical"]},
        "status": {"type": "string", "enum": ["open", "investigating", "fixed", "wontfix"]},
        "priority": {"type": "string", "enum": ["P0", "P1", "P2", "P3"]},
        "component": {"type": "string"},
        "summary": {"type": "string"},
        "environment": {
            "type": "object",
            "properties": {
                "os": {"type": "string"},
                "browser": {"type": ["string", "null"]},
                "device": {"type": ["string", "null"]},
                "app_version": {"type": ["string", "null"]},
            },
            "required": ["os", "browser", "device", "app_version"],
        },
        "steps": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "action": {"type": "string"},
                    "expected": {"type": "string"},
                    "actual": {"type": "string"},
                },
                "required": ["action", "expected", "actual"],
            },
        },
        "affected_users": {"type": "integer"},
        "workaround": {"type": ["string", "null"]},
        "tags": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["severity", "status", "priority", "component", "summary",
                 "environment", "steps", "affected_users", "workaround", "tags"],
}

bug = """Windows 11，Chrome 120。在报表页面选择"自定义日期范围"，
选了2024-01-01到2024-12-31，点导出，弹出loading，等了3分钟后
页面显示"导出失败：内存不足"。换成最近30天就能成功。"""

resp = client.messages.create(
    model="claude-sonnet-4-6-20250627",
    max_tokens=1024,
    system="从 Bug 报告中提取结构化信息。",
    messages=[{"role": "user", "content": bug}],
    tools=[{
        "name": "bug_report",
        "description": "提取结构化 Bug 报告",
        "strict": True,
        "input_schema": TOOL_SCHEMA,
    }],
    tool_choice={"type": "tool", "name": "bug_report"},
)

result = resp.content[0].input
print("完整返回:")
print(json.dumps(result, ensure_ascii=False, indent=2))
print(f"\nsteps 类型: {type(result['steps'])}")
print(f"steps 值: {result['steps']}")
