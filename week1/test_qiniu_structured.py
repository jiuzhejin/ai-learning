# 测试七牛云代理是否支持 Claude 原生 Structured Output
# 原生模式使用 output_config.format，不是 tool use workaround

import os
import json
import requests
import anthropic
from pydantic import BaseModel

QINIU_API_KEY = os.environ.get("QINIU_API_KEY", "YOUR_API_KEY_HERE")
QINIU_BASE_URL = "https://api.qnaigc.com"

MODEL = "claude-sonnet-4-20250514"

BUG_REPORT = "登录页面点击提交按钮后白屏，控制台报 TypeError: Cannot read property 'token' of undefined"

SYSTEM_PROMPT = """你是一个 Bug 分类助手。从用户描述中提取结构化信息。
severity 只能是 low/medium/high/critical 之一。"""

PROMPT = f"请从以下 Bug 报告中提取结构化信息：\n\n{BUG_REPORT}"

BUG_SCHEMA = {
    "type": "object",
    "properties": {
        "severity": {"type": "string", "enum": ["low", "medium", "high", "critical"]},
        "component": {"type": "string"},
        "summary": {"type": "string"},
        "steps_to_reproduce": {"type": "array", "items": {"type": "string"}},
        "is_reproducible": {"type": "boolean"},
    },
    "required": ["severity", "component", "summary", "steps_to_reproduce", "is_reproducible"],
    "additionalProperties": False,
}


class BugReport(BaseModel):
    severity: str
    component: str
    summary: str
    steps_to_reproduce: list[str]
    is_reproducible: bool


# ========== 测试 1: 原始 HTTP 请求 + output_config ==========
print("=" * 55)
print("测试1: 原始 HTTP + output_config.format")
print("=" * 55)
try:
    resp = requests.post(
        f"{QINIU_BASE_URL}/v1/messages",
        headers={
            "x-api-key": QINIU_API_KEY,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        },
        json={
            "model": MODEL,
            "max_tokens": 512,
            "system": SYSTEM_PROMPT,
            "messages": [{"role": "user", "content": PROMPT}],
            "output_config": {
                "format": {
                    "type": "json_schema",
                    "schema": BUG_SCHEMA,
                }
            },
        },
    )
    data = resp.json()
    if "error" in data:
        print(f"❌ API 错误: {json.dumps(data['error'], ensure_ascii=False)}")
    else:
        obj = json.loads(data["content"][0]["text"])
        print(f"回复: {json.dumps(obj, ensure_ascii=False, indent=2)}")
        print(f"Token: {data['usage']['output_tokens']}")
        print("✅ output_config - 成功!")
except Exception as e:
    print(f"❌ 失败: {e}")

print()

# ========== 测试 2: SDK messages.create + output_config ==========
print("=" * 55)
print("测试2: SDK messages.create + output_config")
print("=" * 55)
client = anthropic.Anthropic(api_key=QINIU_API_KEY, base_url=QINIU_BASE_URL)
try:
    resp = client.messages.create(
        model=MODEL,
        max_tokens=512,
        system=SYSTEM_PROMPT,
        messages=[{"role": "user", "content": PROMPT}],
        output_config={
            "format": {
                "type": "json_schema",
                "schema": BUG_SCHEMA,
            }
        },
    )
    obj = json.loads(resp.content[0].text)
    print(f"回复: {json.dumps(obj, ensure_ascii=False, indent=2)}")
    print(f"Token: {resp.usage.output_tokens}")
    print("✅ SDK + output_config - 成功!")
except Exception as e:
    print(f"❌ 失败: {e}")

print()

# ========== 测试 3: SDK messages.parse + Pydantic ==========
print("=" * 55)
print("测试3: SDK messages.parse() + Pydantic")
print("=" * 55)
try:
    resp = client.messages.parse(
        model=MODEL,
        max_tokens=512,
        system=SYSTEM_PROMPT,
        messages=[{"role": "user", "content": PROMPT}],
        output_format=BugReport,
    )
    parsed = resp.parsed_output
    print(f"回复: {parsed.model_dump_json(indent=2)}")
    print(f"Token: {resp.usage.output_tokens}")
    print("✅ messages.parse() - 成功!")
except Exception as e:
    print(f"❌ 失败: {e}")

print()
print("=" * 55)
print("总结")
print("=" * 55)
