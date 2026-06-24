# Day3 实验1: Few-shot 从非结构化 Bug 报告提取结构化工单
# 对比: 0-shot / 1-shot / 3-shot 对提取质量的影响
# 观察: 格式合规率、缺失字段处理、severity 判断合理性

import anthropic
import json
import time

OFOX_API_KEY = "sk-of-hkMVQyFAnhLReadYGfHPuBnIaJwYNFUitdOkUdSUiAYTdiXtXWmjRfBjGiQldvwY"
client = anthropic.Anthropic(api_key=OFOX_API_KEY, base_url="https://api.ofox.io/anthropic")
MODEL = "claude-sonnet-4-6-20250627"

# ========== System Prompt ==========
SYSTEM = """你是一个 Bug 报告解析引擎。
将用户提交的非结构化 Bug 描述解析为标准化 JSON 工单。
只输出 JSON，不要任何解释。"""

# ========== 期望输出的字段 ==========
FIELDS_SPEC = """输出字段：
- severity: P0(系统崩溃/数据丢失) / P1(核心功能不可用) / P2(功能异常但有workaround) / P3(体验问题)
- component: 所属模块（如"支付"、"登录"、"订单"等）
- steps: 复现步骤数组，无法提取则为 null
- expected: 期望行为，无法提取则为 null
- actual: 实际行为
- environment: 环境信息（系统/浏览器/版本等），无法提取则为 null"""

# ========== Few-shot 示例 ==========
# 示例1: 简洁型 — 信息不全，教模型用 null 填充
EXAMPLE_1 = {
    "input": "首页加载不出来，一直转圈。",
    "output": json.dumps({
        "severity": "P1",
        "component": "首页",
        "steps": None,
        "expected": "首页正常加载",
        "actual": "页面持续 loading，无法显示内容",
        "environment": None
    }, ensure_ascii=False)
}

# 示例2: 啰嗦型 — 信息很多但夹杂废话，教模型只取关键信息
EXAMPLE_2 = {
    "input": "你好，我想反馈一个问题。我今天下午大概3点左右在公司用 Mac 上的 Chrome 浏览器（版本号是 120 吧应该是）打开咱们的后台管理系统，然后我点了导出报表按钮，选了上个月的数据，点确认之后等了大概两分钟吧，然后浏览器弹了个提示说下载失败，我又试了两次还是一样的。不过我发现导出本周的数据是可以的，就上个月的不行。麻烦帮忙看看哈谢谢！",
    "output": json.dumps({
        "severity": "P2",
        "component": "报表导出",
        "steps": ["打开后台管理系统", "点击导出报表", "选择上月数据范围", "点击确认", "等待约2分钟后提示下载失败"],
        "expected": "成功导出上月报表数据",
        "actual": "下载失败，重试无效；本周数据可正常导出",
        "environment": "Mac / Chrome 120 / 后台管理系统"
    }, ensure_ascii=False)
}

# 示例3: 情绪型 — 带抱怨和夸张，教模型忽略情绪只提事实
EXAMPLE_3 = {
    "input": "又崩了！！你们这支付系统到底行不行啊？？我在 iPhone 15 上点微信支付直接闪退，订单号 20240315001，998 块钱的东西付不了款，已经第三次了！！客户都要投诉了！！！",
    "output": json.dumps({
        "severity": "P0",
        "component": "支付",
        "steps": ["选择商品（订单号 20240315001，金额 998 元）", "点击微信支付", "App 闪退"],
        "expected": "正常完成微信支付流程",
        "actual": "点击微信支付后 App 闪退，已复现3次",
        "environment": "iPhone 15 / iOS"
    }, ensure_ascii=False)
}

ALL_EXAMPLES = [EXAMPLE_1, EXAMPLE_2, EXAMPLE_3]


def build_prompt(n_shot: int, test_input: str) -> str:
    """构造 user prompt：字段说明 + N 个示例 + 待解析文本"""
    parts = [FIELDS_SPEC]

    if n_shot > 0:
        parts.append("\n<examples>")
        for ex in ALL_EXAMPLES[:n_shot]:
            parts.append(f"<example>")
            parts.append(f"<input>{ex['input']}</input>")
            parts.append(f"<output>{ex['output']}</output>")
            parts.append(f"</example>")
        parts.append("</examples>")

    parts.append(f"\n请解析以下 Bug 报告：\n<input>{test_input}</input>")
    return "\n".join(parts)


# ========== 测试集: 6 条不同风格的 Bug 报告 ==========
TEST_CASES = [
    {
        "name": "极简型",
        "input": "搜索功能坏了",
        "notes": "信息极度匮乏，看模型怎么处理 null",
    },
    {
        "name": "技术型",
        "input": "Android 12 / Pixel 7 上，用户资料页的头像上传接口返回 413 Entity Too Large，图片 8MB，JPEG 格式，之前 5MB 的图片可以正常上传，怀疑是服务端文件大小限制改了。",
        "notes": "信息丰富，有技术细节，看提取精度",
    },
    {
        "name": "混合情绪型",
        "input": "说实话你们这个 App 其他功能还挺好用的，但是这个优惠券真的太离谱了，我明明领了一张满100减20的券，结账的时候选了根本不生效，显示'不满足使用条件'，我购物车里 150 块的东西还不满足？？用的 iOS 17 的 Safari。",
        "notes": "有夸奖有抱怨，看能不能忽略情绪只提事实",
    },
    {
        "name": "多 Bug 混合",
        "input": "两个问题：1）登录页验证码偶尔收不到短信，等了5分钟都没来，换了个手机号就行了；2）登录进去之后通知中心的小红点数字显示 99+，但点进去只有3条消息。",
        "notes": "包含两个不同的 Bug，看模型处理策略",
    },
    {
        "name": "英文夹杂型",
        "input": "dashboard 页面的 chart render 有问题，switch 到 dark mode 之后 legend 的 font color 没变，还是黑色的，在 dark background 上完全看不清。Chrome DevTools 里看了下是 CSS variable 没生效。Windows 11 + Chrome 121。",
        "notes": "中英混合，技术术语多",
    },
    {
        "name": "语音转文字型",
        "input": "呃那个就是我在那个商品详情页嘛然后我点那个加入购物车就是那个按钮按了没反应啊然后我就多按了几下嘛结果后来去购物车一看加了好几个一样的就是重复添加了你们看一下",
        "notes": "无标点、口语化、语音转文字风格",
    },
]


def validate_output(text: str) -> tuple[bool, dict | None, str]:
    """验证输出是否是合法 JSON 且包含所有字段"""
    cleaned = text.strip()
    # 去掉 markdown 代码块
    if cleaned.startswith("```"):
        cleaned = cleaned.split("\n", 1)[1]
        cleaned = cleaned.rsplit("```", 1)[0].strip()

    try:
        parsed = json.loads(cleaned)
    except json.JSONDecodeError as e:
        return False, None, f"JSON 解析失败: {e}"

    # 兼容数组（模型把多 Bug 拆成了多个 JSON）
    items = parsed if isinstance(parsed, list) else [parsed]
    required = ["severity", "component", "steps", "expected", "actual", "environment"]
    valid_severities = ["P0", "P1", "P2", "P3"]

    for item in items:
        missing = [f for f in required if f not in item]
        if missing:
            return False, parsed, f"缺少字段: {missing}"
        if item["severity"] not in valid_severities:
            return False, parsed, f"severity 值不合法: {item['severity']}"

    note = f"(返回了 {len(items)} 个工单)" if len(items) > 1 else "OK"
    return True, parsed, note


# ========== 跑实验 ==========
for n_shot in [0, 1, 3]:
    print("=" * 70)
    print(f"实验: {n_shot}-shot")
    print("=" * 70)

    total_input = 0
    total_output = 0
    valid_count = 0

    for tc in TEST_CASES:
        prompt = build_prompt(n_shot, tc["input"])
        start = time.time()

        resp = client.messages.create(
            model=MODEL,
            max_tokens=500,
            system=SYSTEM,
            messages=[{"role": "user", "content": prompt}],
        )
        elapsed = time.time() - start
        raw_output = resp.content[0].text

        total_input += resp.usage.input_tokens
        total_output += resp.usage.output_tokens

        is_valid, parsed, reason = validate_output(raw_output)
        if is_valid:
            valid_count += 1

        status = "✅" if is_valid else "❌"
        print(f"\n  {status} [{tc['name']}] ({elapsed:.1f}s, out={resp.usage.output_tokens}tok)")
        print(f"     输入: {tc['input'][:50]}...")

        if parsed:
            # 模型可能返回数组（多 Bug 拆分），统一处理
            items = parsed if isinstance(parsed, list) else [parsed]
            for idx, item in enumerate(items):
                prefix = f"     [{idx+1}] " if len(items) > 1 else "     "
                print(f"{prefix}severity={item.get('severity')}  component={item.get('component')}")
                print(f"{prefix}steps={item.get('steps')}")
                print(f"{prefix}actual={str(item.get('actual', 'N/A'))[:60]}")
        else:
            print(f"     原始输出: {raw_output[:100]}")
        if reason != "OK":
            print(f"     ⚠️  {reason}")

    print(f"\n  📊 格式合规: {valid_count}/{len(TEST_CASES)}")
    print(f"  📊 总 token: input={total_input}  output={total_output}")
    cost = total_input * 3 / 1_000_000 + total_output * 15 / 1_000_000
    print(f"  📊 成本: ${cost:.4f}")
    print()

# ========== 你要观察的 ==========
# 1. 极简型（"搜索功能坏了"）：0-shot 会编造信息还是老实填 null？1-shot 教了 null 之后呢？
# 2. 情绪型：0-shot 会不会把情绪词也塞进 actual？3-shot 教了忽略情绪后呢？
# 3. 多 Bug 混合：模型是拆成两个 JSON 还是合成一个？哪种处理方式更好？
# 4. 语音转文字型：这是最难的，没有标点没有结构，看提取质量
# 5. severity 判断：对比不同 shot 数下 P0-P3 的判断是否一致、是否合理
# 6. 成本：3-shot 的 input 比 0-shot 多多少？这个开销换来的质量提升值不值？
