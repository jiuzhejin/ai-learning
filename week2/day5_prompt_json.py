# Day5 实验2: 不同 Prompt 策略的 JSON 输出可靠性
# OFOX 代理不支持 Structured Outputs，所以用 prompt 引导对比
# 对比策略: 基础 / 严格约束 / Few-shot / 两步法（先分析再提取）
# 每组跑 10 次（5 个 bug 报告 × 2 次），统计成功率

import anthropic
import json
import time

OFOX_API_KEY = "sk-of-hkMVQyFAnhLReadYGfHPuBnIaJwYNFUitdOkUdSUiAYTdiXtXWmjRfBjGiQldvwY"
client = anthropic.Anthropic(api_key=OFOX_API_KEY, base_url="https://api.ofox.io/anthropic")
MODEL = "claude-sonnet-4-6-20250627"

# ========== 测试输入 ==========
BUG_REPORTS = [
    "登录页面点击提交按钮后白屏，控制台报 TypeError: Cannot read property 'token' of undefined",
    """用户反馈说他们在使用我们的app时遇到了一个很奇怪的问题，就是当他们在购物车页面
    添加了超过10个商品之后，总价显示为NaN，但是如果商品数量在10个以内就完全正常，
    他们试了好几次都是这样，用的是iPhone 15 Pro Max，iOS 17.2，Safari浏览器""",
    "dashboard的chart component在render时throw了一个unexpected error，看起来是data fetch的response里缺了timestamp field导致的，P0 bug需要urgent fix",
    "系统有时候会很慢",
    """1. 搜索功能输入中文偶尔返回空结果 2. 导出Excel超过1万行就OOM
    3. 用户头像上传成功但不显示，F5刷新后才出来""",
]

VALID_SEVERITIES = {"low", "medium", "high", "critical"}

# ========== 策略 A: 基础 prompt ==========
PROMPT_A = """请从以下 Bug 报告中提取结构化信息，输出 JSON。

Bug 报告：{bug}

请严格输出 JSON 格式，不要输出任何其他文字，不要用 ```json 包裹。格式如下：
{{"severity": "low|medium|high|critical", "component": "组件名", "summary": "一句话总结", "steps_to_reproduce": ["步骤1"], "is_reproducible": true/false}}"""

# ========== 策略 B: 严格约束 + XML 隔离 ==========
SYSTEM_B = """你是一个 JSON 提取器。你只输出合法的 JSON 对象，不输出任何其他文字。
绝对不要用 ```json 包裹。绝对不要输出数组。只输出一个 JSON 对象。"""

PROMPT_B = """<task>从 Bug 报告中提取结构化信息</task>

<bug_report>
{bug}
</bug_report>

<output_schema>
字段要求（全部必填）：
- severity: 只能是 "low" / "medium" / "high" / "critical" 之一
- component: string，受影响的模块名
- summary: string，一句话总结（30字以内）
- steps_to_reproduce: string数组，复现步骤
- is_reproducible: boolean，true 或 false
</output_schema>

<rules>
- 只输出一个 JSON 对象
- 不要输出 ```json 代码块
- 不要输出任何解释文字
- 如果报告包含多个 bug，只提取最严重的一个
</rules>"""

# ========== 策略 C: Few-shot ==========
SYSTEM_C = "你是 Bug 分类助手。只输出 JSON 对象，不要其他文字，不要用 ```json 包裹。"

PROMPT_C = """从 Bug 报告中提取结构化信息。不要用 ```json 包裹，直接输出 JSON 对象。

示例输入：用户点击支付按钮后页面卡住，余额被扣但订单未创建
示例输出：{{"severity": "critical", "component": "支付模块", "summary": "支付后订单未创建但余额已扣", "steps_to_reproduce": ["点击支付按钮", "观察页面卡住", "检查余额已扣但无订单"], "is_reproducible": false}}

现在提取：
{bug}"""

# ========== 策略 D: 两步法（先分析再提取）==========
def run_two_step(bug: str) -> dict:
    """第一步让模型自由分析，第二步强制输出 JSON"""
    # 第一步：自由分析
    resp1 = client.messages.create(
        model=MODEL,
        max_tokens=512,
        messages=[{"role": "user", "content": f"分析这个 bug 报告的严重程度、涉及组件、能否复现：\n\n{bug}"}],
    )
    analysis = resp1.content[0].text

    # 第二步：从分析结果提取 JSON
    resp2 = client.messages.create(
        model=MODEL,
        max_tokens=256,
        system="只输出 JSON 对象，不要其他任何文字，不要用 ```json 包裹。",
        messages=[{"role": "user", "content": f"""把以下分析转成 JSON。只输出 JSON 对象，不要其他文字，不要用 ```json 包裹。

分析：{analysis}

格式：{{"severity": "low|medium|high|critical", "component": "string", "summary": "string", "steps_to_reproduce": ["string"], "is_reproducible": bool}}"""}],
    )
    text = resp2.content[0].text
    tokens = resp1.usage.output_tokens + resp2.usage.output_tokens
    return {"raw": text, "tokens": tokens}

# ========== 验证 ==========
def validate(raw: str) -> tuple[bool, bool]:
    """返回 (json_ok, schema_ok)"""
    try:
        obj = json.loads(raw)
    except (json.JSONDecodeError, TypeError):
        return False, False

    if not isinstance(obj, dict):
        return True, False  # JSON 合法但不是对象（可能是数组）

    required = {"severity", "component", "summary", "steps_to_reproduce", "is_reproducible"}
    if not required.issubset(obj.keys()):
        return True, False

    if obj["severity"] not in VALID_SEVERITIES:
        return True, False

    if not isinstance(obj["steps_to_reproduce"], list):
        return True, False

    if not isinstance(obj["is_reproducible"], bool):
        return True, False

    return True, True

# ========== 单步策略通用执行器 ==========
def run_single(bug: str, system: str | None, prompt_template: str) -> dict:
    kwargs = {
        "model": MODEL,
        "max_tokens": 512,
        "messages": [{"role": "user", "content": prompt_template.format(bug=bug)}],
    }
    if system:
        kwargs["system"] = system
    resp = client.messages.create(**kwargs)
    return {"raw": resp.content[0].text, "tokens": resp.usage.output_tokens}

# ========== 跑实验 ==========
STRATEGIES = [
    ("A: 基础prompt", lambda bug: run_single(bug, None, PROMPT_A)),
    ("B: 严格约束+XML", lambda bug: run_single(bug, SYSTEM_B, PROMPT_B)),
    ("C: Few-shot", lambda bug: run_single(bug, SYSTEM_C, PROMPT_C)),
    ("D: 两步法", run_two_step),
]

RUNS = 2

for name, fn in STRATEGIES:
    print("=" * 60)
    print(f"策略: {name}")
    print("=" * 60)

    json_ok = 0
    schema_ok = 0
    total = 0
    total_tokens = 0
    failures = []

    for bug in BUG_REPORTS:
        for _ in range(RUNS):
            total += 1
            try:
                result = fn(bug)
                total_tokens += result["tokens"]
                j_ok, s_ok = validate(result["raw"])
                if j_ok:
                    json_ok += 1
                if s_ok:
                    schema_ok += 1
                if not s_ok:
                    failures.append(result["raw"][:150])
            except Exception as e:
                failures.append(f"ERROR: {e}")

    print(f"  JSON解析成功: {json_ok}/{total} ({json_ok/total*100:.0f}%)")
    print(f"  Schema合规:   {schema_ok}/{total} ({schema_ok/total*100:.0f}%)")
    print(f"  平均tokens:   {total_tokens/total:.0f}")

    if failures:
        print(f"\n  失败样例 ({len(failures)} 个):")
        for i, f in enumerate(failures[:3]):
            print(f"    [{i+1}] {f}")
    print()

# ========== 你要观察的 ==========
# 1. 四种策略的成功率排序？哪个最高？
# 2. 严格约束(B)比基础(A)好多少？XML 隔离和规则列表有用吗？
# 3. Few-shot(C)能不能靠一个示例稳住格式？
# 4. 两步法(D)成功率更高吗？代价是 token 翻倍值不值？
# 5. 失败样例的共性是什么？哪种 bug 报告最容易让 prompt 翻车？
# 6. 即使最好的策略，能到 100% 吗？如果不能，说明了什么？
