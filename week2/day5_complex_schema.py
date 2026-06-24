# Day5 实验3: 复杂 Schema 下 prompt 引导 vs strict tool use
# 对比：纯 prompt 引导 vs strict tool use 在复杂 schema 下的可靠性
# 复杂点：嵌套对象、enum 约束、数组套对象、optional 字段

import anthropic
import json

OFOX_API_KEY = "sk-of-hkMVQyFAnhLReadYGfHPuBnIaJwYNFUitdOkUdSUiAYTdiXtXWmjRfBjGiQldvwY"
client = anthropic.Anthropic(api_key=OFOX_API_KEY, base_url="https://api.ofox.io/anthropic")
MODEL = "claude-sonnet-4-6-20250627"

# ========== 复杂 Schema 定义（给 Prompt 方案看的文本描述）==========
COMPLEX_SCHEMA = """{
  "severity": "low | medium | high | critical",
  "status": "open | investigating | fixed | wontfix",
  "priority": "P0 | P1 | P2 | P3",
  "component": "string",
  "summary": "string（30字以内）",
  "environment": {
    "os": "string",
    "browser": "string | null",
    "device": "string | null",
    "app_version": "string | null"
  },
  "steps": [
    {
      "action": "string（用户操作）",
      "expected": "string（期望结果）",
      "actual": "string（实际结果）"
    }
  ],
  "affected_users": "integer（受影响用户数估算，不确定填 -1）",
  "workaround": "string | null（临时绕过方案，没有填 null）",
  "tags": ["string"]
}"""

# ========== Strict Tool Use Schema ==========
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

# ========== 测试输入 ==========
BUG_REPORTS = [
    # 1. 信息丰富
    """iPhone 15 Pro，iOS 17.2，Safari。在购物车添加第11个商品后总价变成NaN。
    10个以内正常。已有50+用户反馈。临时方案：让用户分两次下单。""",

    # 2. 信息极度不足
    "系统挂了",

    # 3. 后端错误（无浏览器/设备信息）
    """订单服务 v2.3.1 在高峰期（QPS>5000）出现大量 502，
    下游支付网关超时率从 0.1% 飙升到 15%。影响约 2 万用户。
    已临时扩容到 20 个 pod 缓解。""",

    # 4. 多步骤复杂操作
    """Windows 11，Chrome 120。在报表页面选择"自定义日期范围"，
    选了2024-01-01到2024-12-31，点导出，弹出loading，等了3分钟后
    页面显示"导出失败：内存不足"。换成最近30天就能成功。""",

    # 5. 中英混杂 + 多 tag
    """payment gateway 的 webhook callback 偶尔 duplicate delivery，
    导致用户被 double charge。已知 Stripe 和 PayPal 都有这个问题。
    需要加 idempotency check。影响面不大但是 P0 因为涉及钱。""",
]

# ========== Prompt 方案配置 ==========
SYSTEM = """你是一个 JSON 提取器。你只输出合法的 JSON 对象，不输出任何其他文字。
绝对不要用 ```json 包裹。绝对不要输出数组。只输出一个 JSON 对象。"""

PROMPT_TEMPLATE = """<task>从 Bug 报告中提取结构化信息</task>

<bug_report>
{bug}
</bug_report>

<output_schema>
严格按以下 JSON 结构输出，所有字段必填：
{schema}
</output_schema>

<rules>
- 只输出一个 JSON 对象，不要 ```json 代码块，不要解释文字
- severity 只能是 low/medium/high/critical
- status 只能是 open/investigating/fixed/wontfix
- priority 只能是 P0/P1/P2/P3
- environment 里不确定的字段填 null
- steps 数组里每个元素必须有 action/expected/actual 三个字段
- affected_users 不确定填 -1
- workaround 没有填 null
- tags 是字符串数组，提取关键词（如 "前端"/"后端"/"支付"/"性能"）
- 如果报告包含多个问题，只提取最严重的一个
</rules>"""

# ========== 验证逻辑 ==========
VALID_SEVERITY = {"low", "medium", "high", "critical"}
VALID_STATUS = {"open", "investigating", "fixed", "wontfix"}
VALID_PRIORITY = {"P0", "P1", "P2", "P3"}

def validate(raw: str) -> dict:
    """详细验证每个字段，返回错误列表"""
    result = {"json_ok": False, "errors": []}

    try:
        obj = json.loads(raw)
    except (json.JSONDecodeError, TypeError) as e:
        result["errors"].append(f"JSON解析失败: {e}")
        return result

    result["json_ok"] = True

    if not isinstance(obj, dict):
        result["errors"].append(f"不是对象，是 {type(obj).__name__}")
        return result

    # 检查顶级字段
    required_top = ["severity", "status", "priority", "component", "summary",
                     "environment", "steps", "affected_users", "workaround", "tags"]
    for field in required_top:
        if field not in obj:
            result["errors"].append(f"缺少字段: {field}")

    # enum 校验
    if obj.get("severity") not in VALID_SEVERITY:
        result["errors"].append(f"severity 非法: {obj.get('severity')}")
    if obj.get("status") not in VALID_STATUS:
        result["errors"].append(f"status 非法: {obj.get('status')}")
    if obj.get("priority") not in VALID_PRIORITY:
        result["errors"].append(f"priority 非法: {obj.get('priority')}")

    # environment 嵌套对象
    env = obj.get("environment")
    if isinstance(env, dict):
        if "os" not in env:
            result["errors"].append("environment 缺少 os")
    else:
        result["errors"].append(f"environment 不是对象: {type(env).__name__ if env else 'missing'}")

    # steps 数组里套对象
    steps = obj.get("steps")
    if isinstance(steps, list):
        for i, step in enumerate(steps):
            if not isinstance(step, dict):
                result["errors"].append(f"steps[{i}] 不是对象")
            else:
                for key in ["action", "expected", "actual"]:
                    if key not in step:
                        result["errors"].append(f"steps[{i}] 缺少 {key}")
    else:
        result["errors"].append(f"steps 不是数组: {type(steps).__name__ if steps else 'missing'}")

    # affected_users 应该是 int
    au = obj.get("affected_users")
    if not isinstance(au, int):
        result["errors"].append(f"affected_users 不是 int: {type(au).__name__} = {au}")

    # tags 应该是字符串数组
    tags = obj.get("tags")
    if isinstance(tags, list):
        for i, t in enumerate(tags):
            if not isinstance(t, str):
                result["errors"].append(f"tags[{i}] 不是 string: {t}")
    else:
        result["errors"].append(f"tags 不是数组")

    return result

# ========== 跑实验 ==========
METHODS = [
    ("A: 纯Prompt引导", "prompt"),
    ("B: strict tool use", "tool"),
]
RUNS = 2

for method_name, method_type in METHODS:
    print("=" * 60)
    print(f"方案: {method_name}")
    print("=" * 60)

    total = 0
    json_ok = 0
    fully_valid = 0
    all_errors = {}

    for bug in BUG_REPORTS:
        for run in range(RUNS):
            total += 1
            try:
                if method_type == "prompt":
                    resp = client.messages.create(
                        model=MODEL,
                        max_tokens=1024,
                        system=SYSTEM,
                        messages=[{"role": "user", "content": PROMPT_TEMPLATE.format(bug=bug, schema=COMPLEX_SCHEMA)}],
                    )
                    raw = resp.content[0].text
                else:
                    resp = client.messages.create(
                        model=MODEL,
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
                    raw = json.dumps(resp.content[0].input, ensure_ascii=False)

                result = validate(raw)

                if result["json_ok"]:
                    json_ok += 1
                if not result["errors"]:
                    fully_valid += 1

                bug_label = bug[:30].replace("\n", " ")
                if result["errors"]:
                    print(f"  [{bug_label}...] run{run+1} FAIL")
                    for err in result["errors"]:
                        print(f"     - {err}")
                        all_errors[err.split(":")[0]] = all_errors.get(err.split(":")[0], 0) + 1
                else:
                    print(f"  [{bug_label}...] run{run+1} OK | tokens: {resp.usage.output_tokens}")

            except Exception as e:
                print(f"  ERROR: {e}")
                all_errors["API错误"] = all_errors.get("API错误", 0) + 1

    print(f"\n  总测试: {total}")
    print(f"  JSON解析成功: {json_ok}/{total} ({json_ok/total*100:.0f}%)")
    print(f"  完全合规:     {fully_valid}/{total} ({fully_valid/total*100:.0f}%)")

    if all_errors:
        print(f"\n  错误类型统计:")
        for err, count in sorted(all_errors.items(), key=lambda x: -x[1]):
            print(f"    {err}: {count}次")
    print()

# ========== 你要观察的 ==========
# 1. 纯 Prompt 引导 vs strict tool use，复杂 schema 下差距多大？
# 2. strict tool use 在嵌套对象+数组套对象下还能 100% 吗？
# 3. enum 约束（severity/status/priority）tool use 是否完全遵守？
# 4. 信息不足的输入（"系统挂了"）两种方案分别怎么处理？
# 5. affected_users 类型：prompt 引导可能输出字符串，tool use 能保证 int 吗？
