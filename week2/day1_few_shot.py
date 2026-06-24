# Day1 实验2: Few-shot 数量与质量实验
# 变量: 0/1/3/5 个示例
# 观察: 输出格式一致性、分类准确度、token 开销

import anthropic
import time
import json

OFOX_API_KEY = "sk-of-hkMVQyFAnhLReadYGfHPuBnIaJwYNFUitdOkUdSUiAYTdiXtXWmjRfBjGiQldvwY"
client = anthropic.Anthropic(api_key=OFOX_API_KEY, base_url="https://api.ofox.io/anthropic")
MODEL = "claude-sonnet-4-6-20250627"

# --- 任务: 情感分析，要求输出固定 JSON 格式 ---
# 这个任务的关键是：没有 few-shot 时 Claude 可能自由发挥格式

SYSTEM = "你是一个情感分析引擎。对用户输入的文本进行情感分析。"

# 期望的输出格式
# {"sentiment": "positive|negative|neutral|mixed", "confidence": 0.0-1.0, "key_phrases": ["..."]}

# --- 准备 few-shot 示例 ---
EXAMPLES = [
    {
        "input": "这家餐厅的牛排太好吃了，下次还来！",
        "output": '{"sentiment": "positive", "confidence": 0.95, "key_phrases": ["太好吃了", "下次还来"]}'
    },
    {
        "input": "快递慢得要死，包装还破了，差评。",
        "output": '{"sentiment": "negative", "confidence": 0.92, "key_phrases": ["慢得要死", "包装破了", "差评"]}'
    },
    {
        "input": "功能很强大但是界面太丑了，纠结要不要继续用。",
        "output": '{"sentiment": "mixed", "confidence": 0.78, "key_phrases": ["功能强大", "界面太丑", "纠结"]}'
    },
    {
        "input": "已收到货。",
        "output": '{"sentiment": "neutral", "confidence": 0.88, "key_phrases": ["已收到"]}'
    },
    {
        "input": "本来很期待的，结果一般般吧，也不算差。",
        "output": '{"sentiment": "mixed", "confidence": 0.65, "key_phrases": ["很期待", "一般般", "不算差"]}'
    },
]

def build_examples_block(n):
    """构造 n 个 few-shot 示例的 XML 块"""
    if n == 0:
        return ""
    lines = ["<examples>"]
    for ex in EXAMPLES[:n]:
        lines.append(f"<example>")
        lines.append(f"<input>{ex['input']}</input>")
        lines.append(f"<output>{ex['output']}</output>")
        lines.append(f"</example>")
    lines.append("</examples>")
    return "\n".join(lines)

# --- 测试集: 5 条新文本，覆盖不同情感 ---
TEST_CASES = [
    "这个耳机降噪效果惊人，但佩戴时间长了耳朵疼。",          # 预期: mixed
    "客服态度极差，打了三次电话都没解决问题。",              # 预期: negative
    "今天下午有个会议。",                                  # 预期: neutral
    "终于等到更新了！新功能太实用了，开发团队辛苦了！",        # 预期: positive
    "价格还行吧，功能也就那样，没什么特别的感觉。",          # 预期: neutral/mixed（边界case）
]

# ========== 跑实验: 0/1/3/5 shot ==========
for n_shot in [0, 1, 3, 5]:
    print("=" * 70)
    print(f"实验: {n_shot}-shot")
    print("=" * 70)

    examples_block = build_examples_block(n_shot)

    instruction = "请对以下文本进行情感分析，输出 JSON 格式，包含 sentiment、confidence、key_phrases 三个字段。"
    if examples_block:
        instruction = f"{instruction}\n\n{examples_block}\n"

    total_input_tokens = 0
    total_output_tokens = 0
    valid_json_count = 0
    results = []

    for i, text in enumerate(TEST_CASES):
        prompt = f"{instruction}\n<input>{text}</input>"
        start = time.time()
        resp = client.messages.create(
            model=MODEL,
            max_tokens=300,
            system=SYSTEM,
            messages=[{"role": "user", "content": prompt}],
        )
        elapsed = time.time() - start
        output = resp.content[0].text.strip()

        total_input_tokens += resp.usage.input_tokens
        total_output_tokens += resp.usage.output_tokens

        # 去掉 markdown 代码块标记（Claude 默认会用 ```json 包裹）
        cleaned = output
        if cleaned.startswith("```"):
            cleaned = cleaned.split("\n", 1)[1]
            cleaned = cleaned.rsplit("```", 1)[0]
        cleaned = cleaned.strip()

        # 检查是否是合法 JSON
        is_valid = False
        try:
            parsed = json.loads(cleaned)
            if all(k in parsed for k in ["sentiment", "confidence", "key_phrases"]):
                is_valid = True
                valid_json_count += 1
        except (json.JSONDecodeError, TypeError):
            pass

        results.append((text[:20], output[:80], is_valid, elapsed))

    # 打印结果
    for text_preview, output_preview, is_valid, elapsed in results:
        status = "✅" if is_valid else "❌"
        print(f"  {status} [{elapsed:.1f}s] {text_preview}... → {output_preview}")

    print(f"\n  📊 格式合规: {valid_json_count}/{len(TEST_CASES)}")
    print(f"  📊 总 token: input={total_input_tokens} output={total_output_tokens}")
    print(f"  📊 每条平均 input token: {total_input_tokens / len(TEST_CASES):.0f}")
    print()

# ========== 你要观察的 ==========
# 1. 0-shot vs 1-shot: 格式合规率有没有跳变？（这通常是最大的提升）
# 2. 1-shot vs 3-shot: 输出格式是否更一致？confidence 值是否更合理？
# 3. 3-shot vs 5-shot: 还有没有边际收益？还是开始浪费 token？
# 4. 注意最后一条边界 case（"没什么特别的感觉"），不同 shot 数下分类是否不同？
# 5. token 开销: 每增加一个示例，input token 增加多少？值不值？
