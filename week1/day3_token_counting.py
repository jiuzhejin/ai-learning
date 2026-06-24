"""Day3 实验3：Token 计算与计费"""
import anthropic

OFOX_API_KEY = "sk-of-hkMVQyFAnhLReadYGfHPuBnIaJwYNFUitdOkUdSUiAYTdiXtXWmjRfBjGiQldvwY"
MODEL = "claude-sonnet-4-6-20250627"

client = anthropic.Anthropic(
    api_key=OFOX_API_KEY,
    base_url="https://api.ofox.io/anthropic",
)


def call_and_report(label, messages, system=None, max_tokens=100):
    """调用 API 并打印 token 统计"""
    kwargs = dict(model=MODEL, max_tokens=max_tokens, messages=messages)
    if system:
        kwargs["system"] = system
    resp = client.messages.create(**kwargs)
    print(f"--- {label} ---")
    print(f"  Input tokens:  {resp.usage.input_tokens}")
    print(f"  Output tokens: {resp.usage.output_tokens}")
    print(f"  回复前 20 字: {resp.content[0].text[:20]}")
    print()
    return resp.usage


# 实验1：同样的问题，中文 vs 英文，token 数差多少？
print("=== 实验1：中文 vs 英文 input token ===")
call_and_report("中文提问", [{"role": "user", "content": "什么是快速排序？一句话回答"}])
call_and_report("英文提问", [{"role": "user", "content": "What is quicksort? Answer in one sentence."}])

# 实验2：system prompt 占多少 token？
print("=== 实验2：system prompt 的 token 开销 ===")
call_and_report("无 system", [{"role": "user", "content": "hi"}])
call_and_report(
    "短 system",
    [{"role": "user", "content": "hi"}],
    system="你是一个 Python 专家。",
)
call_and_report(
    "长 system",
    [{"role": "user", "content": "hi"}],
    system="你是一个资深 Python 专家，擅长算法、数据结构、性能优化。回答时先给结论，再给代码，最后解释复杂度。所有代码必须有类型注解和 docstring。" * 3,
)

# 实验3：多轮对话 token 累积
print("=== 实验3：多轮对话 token 累积 ===")
call_and_report("1轮", [
    {"role": "user", "content": "1+1等于几？"},
])
call_and_report("2轮", [
    {"role": "user", "content": "1+1等于几？"},
    {"role": "assistant", "content": "1+1等于2。"},
    {"role": "user", "content": "再加1呢？"},
])
call_and_report("3轮", [
    {"role": "user", "content": "1+1等于几？"},
    {"role": "assistant", "content": "1+1等于2。"},
    {"role": "user", "content": "再加1呢？"},
    {"role": "assistant", "content": "2+1等于3。"},
    {"role": "user", "content": "再加1呢？"},
])

# 实验4：成本估算（Sonnet 4.6 价格）
print("=== 实验4：成本估算 ===")
print("Sonnet 4.6 定价: input $3/MTok, output $15/MTok")
print()
# 模拟一个典型场景：10轮对话
input_tokens = 500   # 假设累积到 500 input tokens
output_tokens = 200  # 假设平均每轮 20 output tokens
input_cost = input_tokens / 1_000_000 * 3
output_cost = output_tokens / 1_000_000 * 15
print(f"10轮对话 ~{input_tokens} input + {output_tokens} output tokens")
print(f"  Input 成本:  ${input_cost:.6f}")
print(f"  Output 成本: ${output_cost:.6f}")
print(f"  总成本:      ${input_cost + output_cost:.6f}")
print(f"  Output 占比: {output_cost / (input_cost + output_cost) * 100:.1f}%")
