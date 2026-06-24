# 对比测试：七牛云对 Claude 原生 Structured Output 各写法的支持
# 加延迟避免限流，每种写法跑 3 次

import os
import json
import time
import requests
import anthropic
from pydantic import BaseModel

QINIU_API_KEY = os.environ.get("QINIU_API_KEY", "")
QINIU_BASE_URL = "https://api.qnaigc.com"
MODEL = "claude-sonnet-4-20250514"

SYSTEM = "你是一个 Bug 分类助手。severity 只能是 low/medium/high/critical。"
PROMPT = "提取结构化信息：登录页面点击提交按钮后白屏，TypeError: Cannot read property 'token' of undefined"


class BugReport(BaseModel):
    severity: str
    component: str
    summary: str
    steps_to_reproduce: list[str]
    is_reproducible: bool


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

client = anthropic.Anthropic(api_key=QINIU_API_KEY, base_url=QINIU_BASE_URL)


def test_1_parse_pydantic():
    """写法①: messages.parse() + Pydantic"""
    resp = client.messages.parse(
        model=MODEL, max_tokens=512, system=SYSTEM,
        messages=[{"role": "user", "content": PROMPT}],
        output_format=BugReport,
    )
    p = resp.parsed_output
    assert isinstance(p, BugReport), f"类型错误: {type(p)}"
    return resp.usage.output_tokens, f"severity={p.severity}"


def test_2_create_output_config():
    """写法②: messages.create() + output_config"""
    resp = client.messages.create(
        model=MODEL, max_tokens=512, system=SYSTEM,
        messages=[{"role": "user", "content": PROMPT}],
        output_config={"format": {"type": "json_schema", "schema": BUG_SCHEMA}},
    )
    obj = json.loads(resp.content[0].text)
    assert obj["severity"] in {"low", "medium", "high", "critical"}
    return resp.usage.output_tokens, f"severity={obj['severity']}"


def test_3_raw_http():
    """写法③: 原始 HTTP + output_config"""
    resp = requests.post(
        f"{QINIU_BASE_URL}/v1/messages",
        headers={
            "x-api-key": QINIU_API_KEY,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        },
        json={
            "model": MODEL, "max_tokens": 512, "system": SYSTEM,
            "messages": [{"role": "user", "content": PROMPT}],
            "output_config": {"format": {"type": "json_schema", "schema": BUG_SCHEMA}},
        },
        timeout=30,
    )
    data = resp.json()
    if "error" in data:
        raise Exception(json.dumps(data["error"], ensure_ascii=False)[:120])
    obj = json.loads(data["content"][0]["text"])
    assert obj["severity"] in {"low", "medium", "high", "critical"}
    return data["usage"]["output_tokens"], f"severity={obj['severity']}"


def test_4_tool_use():
    """对照: strict tool use"""
    resp = client.messages.create(
        model=MODEL, max_tokens=512, system=SYSTEM,
        messages=[{"role": "user", "content": PROMPT}],
        tools=[{"name": "bug_report", "description": "提取 Bug", "strict": True, "input_schema": BUG_SCHEMA}],
        tool_choice={"type": "tool", "name": "bug_report"},
    )
    obj = resp.content[0].input
    assert obj["severity"] in {"low", "medium", "high", "critical"}
    return resp.usage.output_tokens, f"severity={obj['severity']}"


TESTS = [
    ("① parse(Pydantic)", test_1_parse_pydantic),
    ("② create(output_config)", test_2_create_output_config),
    ("③ raw HTTP(output_config)", test_3_raw_http),
    ("④ strict tool use(对照)", test_4_tool_use),
]

RUNS = 3
DELAY = 8  # 秒，避免限流

print(f"SDK: anthropic {anthropic.__version__} | 模型: {MODEL}")
print(f"代理: 七牛云 ({QINIU_BASE_URL})")
print(f"每种写法跑 {RUNS} 次，间隔 {DELAY}s")
print()

summary = {}

for test_name, test_fn in TESTS:
    print(f"--- {test_name} ---")
    results = []
    for i in range(RUNS):
        if i > 0:
            time.sleep(DELAY)
        try:
            tokens, detail = test_fn()
            print(f"  第{i+1}次: ✅ {tokens} tokens | {detail}")
            results.append("✅")
        except Exception as e:
            err = str(e)
            if "output_format" in err and "deprecated" in err.lower():
                reason = "代理拒绝 output_format"
            elif "429" in err or "rate limit" in err.lower():
                reason = "限流 429"
            elif "validation error" in err.lower() or "Field required" in err:
                reason = "schema 未生效(字段不匹配)"
            else:
                reason = err[:80]
            print(f"  第{i+1}次: ❌ {reason}")
            results.append("❌")

    wins = results.count("✅")
    summary[test_name] = (wins, RUNS, results)
    print()
    time.sleep(DELAY)

print("=" * 65)
print("  七牛云 Structured Output 支持情况汇总")
print("=" * 65)
print(f"  {'写法':<25s} {'成功率':>8s}  {'详情':>12s}  {'类型'}")
print(f"  {'-'*25} {'-'*8}  {'-'*12}  {'-'*10}")
for test_name, (wins, total, details) in summary.items():
    rate = f"{wins}/{total}"
    detail_str = " ".join(details)
    is_native = "原生 SO" if "tool use" not in test_name else "旧方式"
    print(f"  {test_name:<25s} {rate:>8s}  {detail_str:>12s}  {is_native}")
