# Day5 实验1: Structured Outputs vs 纯 Prompt 引导
# 对比格式可靠性：纯 prompt 引导 vs output_config(手写schema) vs output_format(Pydantic)
# 每组跑 10 次，统计格式成功率、schema 合规率、output tokens

import anthropic
import json
import time
from pydantic import BaseModel
from enum import Enum

OFOX_API_KEY = "sk-of-hkMVQyFAnhLReadYGfHPuBnIaJwYNFUitdOkUdSUiAYTdiXtXWmjRfBjGiQldvwY"
client = anthropic.Anthropic(api_key=OFOX_API_KEY, base_url="https://api.ofox.io/anthropic")
MODEL = "claude-sonnet-4-6-20250627"

# ========== 测试输入：不同风格的 Bug 报告 ==========
BUG_REPORTS = [
    # 1. 简洁型
    "登录页面点击提交按钮后白屏，控制台报 TypeError: Cannot read property 'token' of undefined",
    # 2. 啰嗦型（模型更想"解释"）
    """用户反馈说他们在使用我们的app时遇到了一个很奇怪的问题，就是当他们在购物车页面
    添加了超过10个商品之后，总价显示为NaN，但是如果商品数量在10个以内就完全正常，
    他们试了好几次都是这样，用的是iPhone 15 Pro Max，iOS 17.2，Safari浏览器""",
    # 3. 中英混杂
    "dashboard的chart component在render时throw了一个unexpected error，看起来是data fetch的response里缺了timestamp field导致的，P0 bug需要urgent fix",
    # 4. 模糊型（信息不全）
    "系统有时候会很慢",
    # 5. 多问题混合
    """1. 搜索功能输入中文偶尔返回空结果 2. 导出Excel超过1万行就OOM
    3. 用户头像上传成功但不显示，F5刷新后才出来""",
]

# ========== 期望提取的结构 ==========

# Pydantic Model（用于方案 C）
class BugReport(BaseModel):
    severity: str  # low / medium / high / critical
    component: str
    summary: str
    steps_to_reproduce: list[str]
    is_reproducible: bool

# 手写 JSON Schema（用于方案 B）
BUG_SCHEMA = {
    "type": "object",
    "properties": {
        "severity": {
            "type": "string",
            "enum": ["low", "medium", "high", "critical"],
            "description": "Bug 严重程度"
        },
        "component": {
            "type": "string",
            "description": "受影响的组件/模块"
        },
        "summary": {
            "type": "string",
            "description": "一句话总结"
        },
        "steps_to_reproduce": {
            "type": "array",
            "items": {"type": "string"},
            "description": "复现步骤"
        },
        "is_reproducible": {
            "type": "boolean",
            "description": "是否可稳定复现"
        }
    },
    "required": ["severity", "component", "summary", "steps_to_reproduce", "is_reproducible"],
    "additionalProperties": False,
}

SYSTEM_PROMPT = """你是一个 Bug 分类助手。从用户描述中提取结构化信息。
severity 只能是 low/medium/high/critical 之一。
如果信息不足以判断某个字段，用合理的默认值。"""

EXTRACT_PROMPT = "请从以下 Bug 报告中提取结构化信息：\n\n{bug_report}"

VALID_SEVERITIES = {"low", "medium", "high", "critical"}

# ========== 方案 A：纯 Prompt 引导 ==========
def run_prompt_only(bug_report: str) -> dict:
    prompt_with_format = EXTRACT_PROMPT.format(bug_report=bug_report) + """

请严格输出 JSON 格式，不要输出任何其他文字，不要用 ```json 包裹。格式如下：
{"severity": "low|medium|high|critical", "component": "组件名", "summary": "一句话总结", "steps_to_reproduce": ["步骤1", "步骤2"], "is_reproducible": true/false}"""

    resp = client.messages.create(
        model=MODEL,
        max_tokens=1024,
        system=SYSTEM_PROMPT,
        messages=[{"role": "user", "content": prompt_with_format}],
    )
    text = resp.content[0].text
    return {
        "raw": text,
        "tokens": resp.usage.output_tokens,
        "parsed": None,
        "valid": False,
    }

# ========== 方案 B：strict tool use + 手写 Schema ==========
def run_schema(bug_report: str) -> dict:
    resp = client.messages.create(
        model=MODEL,
        max_tokens=1024,
        system=SYSTEM_PROMPT,
        messages=[{"role": "user", "content": EXTRACT_PROMPT.format(bug_report=bug_report)}],
        tools=[{
            "name": "bug_report",
            "description": "提取结构化 Bug 报告",
            "strict": True,
            "input_schema": BUG_SCHEMA,
        }],
        tool_choice={"type": "tool", "name": "bug_report"},
    )
    text = json.dumps(resp.content[0].input, ensure_ascii=False)
    return {
        "raw": text,
        "tokens": resp.usage.output_tokens,
        "parsed": None,
        "valid": False,
    }

# ========== 方案 C：strict tool use + Pydantic Schema ==========
def run_pydantic(bug_report: str) -> dict:
    resp = client.messages.create(
        model=MODEL,
        max_tokens=1024,
        system=SYSTEM_PROMPT,
        messages=[{"role": "user", "content": EXTRACT_PROMPT.format(bug_report=bug_report)}],
        tools=[{
            "name": "bug_report",
            "description": "提取结构化 Bug 报告",
            "strict": True,
            "input_schema": BugReport.model_json_schema(),
        }],
        tool_choice={"type": "tool", "name": "bug_report"},
    )
    text = json.dumps(resp.content[0].input, ensure_ascii=False)
    return {
        "raw": text,
        "tokens": resp.usage.output_tokens,
        "parsed": None,
        "valid": False,
    }

# ========== 验证逻辑 ==========
def validate(result: dict) -> dict:
    """尝试 json.loads 并检查 schema 合规性"""
    try:
        obj = json.loads(result["raw"])
        result["parsed"] = obj
    except (json.JSONDecodeError, TypeError):
        return result

    # 检查必需字段是否齐全
    required = {"severity", "component", "summary", "steps_to_reproduce", "is_reproducible"}
    if not required.issubset(obj.keys()):
        return result

    # 检查 severity enum
    if obj["severity"] not in VALID_SEVERITIES:
        return result

    # 检查类型
    if not isinstance(obj["steps_to_reproduce"], list):
        return result
    if not isinstance(obj["is_reproducible"], bool):
        return result

    result["valid"] = True
    return result

# ========== 跑实验 ==========
METHODS = [
    ("A: 纯Prompt引导", run_prompt_only),
    ("B: strict tool use+手写Schema", run_schema),
    ("C: strict tool use+Pydantic Schema", run_pydantic),
]

RUNS = 2  # 每个 bug 报告跑 2 次 × 5 个报告 = 10 次/方案

for method_name, method_fn in METHODS:
    print("=" * 60)
    print(f"方案: {method_name}")
    print("=" * 60)

    json_ok = 0      # json.loads 成功
    schema_ok = 0     # schema 合规
    total = 0
    total_tokens = 0
    failures = []     # 记录失败的 raw output

    for bug in BUG_REPORTS:
        for run in range(RUNS):
            total += 1
            try:
                result = method_fn(bug)
                result = validate(result)
                total_tokens += result["tokens"]

                if result["parsed"] is not None:
                    json_ok += 1
                if result["valid"]:
                    schema_ok += 1
                else:
                    failures.append(result["raw"][:200])

            except Exception as e:
                failures.append(f"ERROR: {e}")

    print(f"  总测试: {total}")
    print(f"  JSON解析成功率: {json_ok}/{total} ({json_ok/total*100:.0f}%)")
    print(f"  Schema合规率:   {schema_ok}/{total} ({schema_ok/total*100:.0f}%)")
    print(f"  平均output tokens: {total_tokens/total:.0f}")

    if failures:
        print(f"\n  失败样例 ({len(failures)} 个):")
        for i, f in enumerate(failures[:3]):  # 最多打 3 个
            print(f"    [{i+1}] {f}")
    print()

# ========== 你要观察的 ==========
# 1. 纯 prompt 引导的 JSON 解析成功率是 100% 吗？哪种 bug 报告更容易翻车？
# 2. Structured Outputs 是不是 100%？如果是，说明 API 层确实保证了格式
# 3. 方案 B 和 C 的结果有没有区别？（底层应该一样）
# 4. output tokens 差多少？prompt 引导会不会因为加了格式说明而更多？
# 5. severity enum 约束：纯 prompt 会不会输出 "medium-high" 之类的非法值？
