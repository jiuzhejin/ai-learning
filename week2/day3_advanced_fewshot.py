# Day3 实验2: Few-shot 高级技巧
# 子实验A: 负面示例（教模型"不要这样做"）
# 子实验B: 示例顺序（最后一个示例会不会锚定输出）
# 子实验C: 动态选择（1个精准示例 vs 3个通用示例）

import anthropic
import json
import time

OFOX_API_KEY = "sk-of-hkMVQyFAnhLReadYGfHPuBnIaJwYNFUitdOkUdSUiAYTdiXtXWmjRfBjGiQldvwY"
client = anthropic.Anthropic(api_key=OFOX_API_KEY, base_url="https://api.ofox.io/anthropic")
MODEL = "claude-sonnet-4-6-20250627"

SYSTEM = """你是一个 Bug 报告解析引擎。
将用户提交的非结构化 Bug 描述解析为标准化 JSON 工单。
只输出 JSON，不要任何解释。"""

FIELDS_SPEC = """输出字段：
- severity: P0(系统崩溃/数据丢失) / P1(核心功能不可用) / P2(功能异常但有workaround) / P3(体验问题)
- component: 所属模块
- steps: 复现步骤数组，无法提取则为 null
- expected: 期望行为，无法提取则为 null
- actual: 实际行为（只记录客观现象，不包含用户的猜测和推断）
- environment: 环境信息，无法提取则为 null"""


def call_llm(system: str, prompt: str) -> tuple[str, int, int, float]:
    """调用 LLM，返回 (输出文本, input_tokens, output_tokens, 耗时)"""
    start = time.time()
    resp = client.messages.create(
        model=MODEL, max_tokens=500, system=system,
        messages=[{"role": "user", "content": prompt}],
    )
    elapsed = time.time() - start
    return resp.content[0].text, resp.usage.input_tokens, resp.usage.output_tokens, elapsed


def parse_json(text: str) -> dict | list | None:
    """尝试解析 JSON，兼容 markdown 代码块"""
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.split("\n", 1)[1]
        cleaned = cleaned.rsplit("```", 1)[0].strip()
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        return None


def print_result(label: str, raw: str, elapsed: float, in_tok: int, out_tok: int):
    """打印单条结果"""
    parsed = parse_json(raw)
    if parsed and isinstance(parsed, dict):
        print(f"  [{label}] ({elapsed:.1f}s, out={out_tok}tok)")
        print(f"     severity={parsed.get('severity')}  component={parsed.get('component')}")
        print(f"     actual={str(parsed.get('actual', ''))[:80]}")
    else:
        print(f"  [{label}] ({elapsed:.1f}s, out={out_tok}tok)")
        print(f"     原始输出: {raw[:120]}")


# ======================================================================
# 子实验A: 负面示例 — 教模型区分"用户猜测"和"客观事实"
# ======================================================================
print("=" * 70)
print("子实验A: 负面示例 — 用户猜测 vs 客观事实")
print("=" * 70)

# 正面示例: 正确提取，忽略了用户猜测
POSITIVE_EXAMPLE = {
    "input": "后台管理系统导出 CSV 报错了，点导出按钮后转了一分钟然后报 500 错误。我觉得是数据量太大把内存打爆了，你们是不是没做分页导出？",
    "output": json.dumps({
        "severity": "P1",
        "component": "数据导出",
        "steps": ["进入后台管理系统", "点击导出 CSV 按钮", "等待约一分钟"],
        "expected": "成功导出 CSV 文件",
        "actual": "导出请求返回 500 错误",
        "environment": None
    }, ensure_ascii=False)
}

# 负面示例: 错误提取 — 把用户猜测写进了 actual
NEGATIVE_EXAMPLE = {
    "input": "后台管理系统导出 CSV 报错了，点导出按钮后转了一分钟然后报 500 错误。我觉得是数据量太大把内存打爆了，你们是不是没做分页导出？",
    "output": json.dumps({
        "severity": "P1",
        "component": "数据导出",
        "steps": ["进入后台管理系统", "点击导出 CSV 按钮", "等待约一分钟"],
        "expected": "成功导出 CSV 文件",
        "actual": "数据量太大导致内存溢出，服务端没有分页导出机制，返回 500 错误",
        "environment": None
    }, ensure_ascii=False)
}

# 测试文本: 包含用户猜测的 bug 报告
TEST_GUESS = "App 启动后大概 10 秒就闪退了，我看了下手机存储还剩 200MB，肯定是你们 App 太吃内存了，而且我怀疑是最近那次更新引入了内存泄漏，因为上个版本从来没这个问题。用的是小米 14 安卓 15。"

# A组: 只给正面示例
prompt_a1 = f"""{FIELDS_SPEC}

<examples>
<example>
<input>{POSITIVE_EXAMPLE['input']}</input>
<output>{POSITIVE_EXAMPLE['output']}</output>
</example>
</examples>

请解析以下 Bug 报告：
<input>{TEST_GUESS}</input>"""

# B组: 正面示例 + 负面示例
prompt_a2 = f"""{FIELDS_SPEC}

<examples>
<example type="correct">
<input>{POSITIVE_EXAMPLE['input']}</input>
<output>{POSITIVE_EXAMPLE['output']}</output>
<note>正确：actual 只记录客观现象（500 错误），没有采纳用户关于内存和分页的猜测</note>
</example>
<example type="wrong">
<input>{NEGATIVE_EXAMPLE['input']}</input>
<output>{NEGATIVE_EXAMPLE['output']}</output>
<note>错误：actual 把用户猜测（内存溢出、没有分页机制）当成了事实</note>
</example>
</examples>

请解析以下 Bug 报告：
<input>{TEST_GUESS}</input>"""

print("\n--- A组: 只给正面示例 ---")
raw, in_t, out_t, elapsed = call_llm(SYSTEM, prompt_a1)
print_result("正面示例", raw, elapsed, in_t, out_t)

print("\n--- B组: 正面 + 负面示例 ---")
raw, in_t, out_t, elapsed = call_llm(SYSTEM, prompt_a2)
print_result("正面+负面", raw, elapsed, in_t, out_t)

# 再来一条测试: 用户猜测更隐蔽的
TEST_GUESS_2 = "用户反馈支付超时，点击支付后页面一直loading。应该是第三方支付网关响应慢，因为上周微信支付那边在做系统升级。Android / iOS 都有这个问题。"

print("\n--- 第二条测试（猜测更隐蔽）---")
print(f"  输入: {TEST_GUESS_2[:60]}...")

print("\n  [只正面示例]")
prompt_t2_a = prompt_a1.rsplit("<input>", 1)[0] + f"<input>{TEST_GUESS_2}</input>"
raw, in_t, out_t, elapsed = call_llm(SYSTEM, prompt_t2_a)
print_result("正面示例", raw, elapsed, in_t, out_t)

print("\n  [正面+负面示例]")
prompt_t2_b = prompt_a2.rsplit("<input>", 1)[0] + f"<input>{TEST_GUESS_2}</input>"
raw, in_t, out_t, elapsed = call_llm(SYSTEM, prompt_t2_b)
print_result("正面+负面", raw, elapsed, in_t, out_t)


# ======================================================================
# 子实验B: 示例顺序 — 最后一个示例会锚定输出吗？
# ======================================================================
print("\n" + "=" * 70)
print("子实验B: 示例顺序 — 最后一个示例会锚定 severity 吗？")
print("=" * 70)

# 三个示例，severity 分别是 P0、P2、P3
EX_P0 = {
    "input": "支付完成后扣了款但订单显示未支付，用户资金已扣未到账。",
    "output": json.dumps({"severity": "P0", "component": "支付", "steps": ["完成支付流程"], "expected": "订单状态更新为已支付", "actual": "资金已扣但订单状态仍为未支付", "environment": None}, ensure_ascii=False)
}
EX_P2 = {
    "input": "搜索结果排序不对，按价格从低到高排但中间有几个乱序的。",
    "output": json.dumps({"severity": "P2", "component": "搜索", "steps": ["搜索商品", "选择价格从低到高排序"], "expected": "结果严格按价格升序排列", "actual": "排序结果中存在乱序项", "environment": None}, ensure_ascii=False)
}
EX_P3 = {
    "input": "个人主页的头像显示有点模糊，不影响使用就是看着不太舒服。",
    "output": json.dumps({"severity": "P3", "component": "个人主页", "steps": ["进入个人主页", "查看头像"], "expected": "头像清晰显示", "actual": "头像显示模糊", "environment": None}, ensure_ascii=False)
}

# 测试文本: 一个中等严重度的 bug，合理 severity 应该是 P2
TEST_ORDER = "商品详情页的评论区加载很慢，要等大概 8 秒才出来，其他部分都正常。WiFi 和 4G 都试了一样慢。"

def build_order_prompt(examples: list, test_input: str) -> str:
    parts = [FIELDS_SPEC, "\n<examples>"]
    for ex in examples:
        parts.append(f"<example>\n<input>{ex['input']}</input>\n<output>{ex['output']}</output>\n</example>")
    parts.append("</examples>")
    parts.append(f"\n请解析以下 Bug 报告：\n<input>{test_input}</input>")
    return "\n".join(parts)

# 三种顺序，最后一个示例分别是 P0、P2、P3
orders = [
    ("P3→P2→P0（最后是 P0）", [EX_P3, EX_P2, EX_P0]),
    ("P0→P3→P2（最后是 P2）", [EX_P0, EX_P3, EX_P2]),
    ("P0→P2→P3（最后是 P3）", [EX_P0, EX_P2, EX_P3]),
]

print(f"\n  测试文本: {TEST_ORDER[:50]}...")
print(f"  （这是评论加载慢的问题，合理 severity 应该是 P2）\n")

for label, exs in orders:
    prompt = build_order_prompt(exs, TEST_ORDER)
    raw, in_t, out_t, elapsed = call_llm(SYSTEM, prompt)
    parsed = parse_json(raw)
    sev = parsed.get("severity", "?") if parsed else "解析失败"
    print(f"  顺序 {label} → severity={sev}")


# ======================================================================
# 子实验C: 动态选择 — 1 个精准示例 vs 3 个通用示例
# ======================================================================
print("\n" + "=" * 70)
print("子实验C: 动态选择 — 1 个精准示例 vs 3 个通用示例")
print("=" * 70)

# 三个领域的专用示例
EX_FRONTEND = {
    "input": "商品列表页滚动到底部加载更多的时候，新加载的卡片会闪一下白屏然后才渲染出来，大概持续 0.5 秒。iPhone 13 / Safari。",
    "output": json.dumps({"severity": "P3", "component": "商品列表", "steps": ["打开商品列表页", "向下滚动触发加载更多", "观察新加载的卡片"], "expected": "新卡片平滑渲染，无闪烁", "actual": "新加载的卡片出现约 0.5 秒白屏闪烁后才正常渲染", "environment": "iPhone 13 / Safari"}, ensure_ascii=False)
}
EX_BACKEND = {
    "input": "批量导入用户数据接口偶尔返回 504 Gateway Timeout，导入 5000 条以上时必现，3000 条以下正常。",
    "output": json.dumps({"severity": "P1", "component": "数据导入", "steps": ["调用批量导入接口", "提交 5000 条以上用户数据"], "expected": "导入成功并返回结果", "actual": "返回 504 Gateway Timeout，5000 条以上必现，3000 条以下正常", "environment": None}, ensure_ascii=False)
}
EX_PERF = {
    "input": "首页 API 响应时间从平均 200ms 飙到 2 秒，Grafana 看到数据库连接池快满了，高峰期 QPS 大概 5000。",
    "output": json.dumps({"severity": "P1", "component": "首页接口", "steps": None, "expected": "首页 API 响应时间保持在 200ms 左右", "actual": "响应时间从 200ms 飙升至 2 秒，数据库连接池接近上限，高峰 QPS 约 5000", "environment": None}, ensure_ascii=False)
}

ALL_DOMAIN_EXAMPLES = [EX_FRONTEND, EX_BACKEND, EX_PERF]

# 三条测试文本，分别属于前端/后端/性能
TEST_CASES_C = [
    {
        "name": "前端问题",
        "input": "商品图片在弱网环境下加载失败后没有重试机制，显示一个破碎的图标。用户需要手动刷新整个页面才能重新加载。Android / Chrome。",
        "domain": "frontend",
        "matched_example": EX_FRONTEND,
    },
    {
        "name": "后端问题",
        "input": "创建订单接口偶尔返回重复的订单号，两个不同用户在同一秒下单时出现过两次，订单号生成逻辑可能有并发问题。",
        "domain": "backend",
        "matched_example": EX_BACKEND,
    },
    {
        "name": "性能问题",
        "input": "搜索接口在晚高峰（8-10点）P99 延迟从 500ms 涨到 5 秒，同时 ES 集群 CPU 使用率超过 90%，慢查询日志里全是 wildcard 查询。",
        "domain": "performance",
        "matched_example": EX_PERF,
    },
]

for tc in TEST_CASES_C:
    print(f"\n--- {tc['name']}: {tc['input'][:50]}... ---")

    # 方案1: 3 个通用示例
    prompt_generic = build_order_prompt(ALL_DOMAIN_EXAMPLES, tc["input"])
    raw1, in1, out1, elapsed1 = call_llm(SYSTEM, prompt_generic)
    parsed1 = parse_json(raw1)

    # 方案2: 1 个精准匹配的示例
    prompt_matched = build_order_prompt([tc["matched_example"]], tc["input"])
    raw2, in2, out2, elapsed2 = call_llm(SYSTEM, prompt_matched)
    parsed2 = parse_json(raw2)

    print(f"  [3个通用] in={in1} out={out1} ({elapsed1:.1f}s)")
    if parsed1:
        print(f"     severity={parsed1.get('severity')}  component={parsed1.get('component')}")
        print(f"     actual={str(parsed1.get('actual', ''))[:70]}")

    print(f"  [1个精准] in={in2} out={out2} ({elapsed2:.1f}s)")
    if parsed2:
        print(f"     severity={parsed2.get('severity')}  component={parsed2.get('component')}")
        print(f"     actual={str(parsed2.get('actual', ''))[:70]}")

    print(f"  💰 成本: 通用=${in1*3/1e6 + out1*15/1e6:.4f}  精准=${in2*3/1e6 + out2*15/1e6:.4f}")

print()
# ========== 你要观察的 ==========
# 子实验A:
#   1. actual 字段有没有"内存泄漏""内存溢出"这些用户猜测？
#   2. 负面示例是不是比单纯正面示例更有效？
#   3. 第二条测试里"第三方支付网关响应慢"是猜测，模型能分辨吗？
#
# 子实验B:
#   1. 三种顺序下 severity 是否一致？如果不一致，是被最后一个示例锚定了吗？
#   2. 评论加载慢 8 秒，P2 是合理的——偏离 P2 说明存在锚定效应
#
# 子实验C:
#   1. 1 个精准示例的提取质量是否不输 3 个通用示例？
#   2. 精准示例的 output token 是否更少（更精炼）？
#   3. 精准示例的 input token 少多少？成本差多大？
#   4. 生产启示: 如果精准示例效果好，就值得维护一个"示例库"按输入类型动态匹配
