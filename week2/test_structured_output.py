"""测试 OFOX 是否支持 Structured Outputs"""

import anthropic
from pydantic import BaseModel

client = anthropic.Anthropic(
    api_key="sk-of-hkMVQyFAnhLReadYGfHPuBnIaJwYNFUitdOkUdSUiAYTdiXtXWmjRfBjGiQldvwY",
    base_url="https://api.ofox.io/anthropic",
)


class MathResult(BaseModel):
    banana_result: int


# 方案A: messages.parse + output_format (Pydantic)
print("=== 方案A: messages.parse + output_format ===")
try:
    resp = client.messages.parse(
        model="claude-haiku-4-5-20241022",
        max_tokens=256,
        messages=[{"role": "user", "content": "1+1等于几？"}],
        output_format=MathResult,
    )
    print(f"成功: {resp.parsed_output}")
except Exception as e:
    print(f"失败: {e}")

# 方案B: strict tool use
print("\n=== 方案B: strict tool use ===")
try:
    resp = client.messages.create(
        model="claude-haiku-4-5-20241022",
        max_tokens=256,
        messages=[{"role": "user", "content": "1+1等于几？"}],
        tools=[{
            "name": "math_result",
            "description": "返回计算结果",
            "strict": True,
            "input_schema": MathResult.model_json_schema(),
        }],
        tool_choice={"type": "tool", "name": "math_result"},
    )
    print(f"成功: {resp.content[0].input}")
except Exception as e:
    print(f"失败: {e}")

# 方案C: output_config (之前测试通过的)
print("\n=== 方案C: output_config.format ===")
try:
    resp = client.messages.create(
        model="claude-haiku-4-5-20241022",
        max_tokens=256,
        messages=[{"role": "user", "content": "1+1等于几？返回JSON"}],
        output_config={
            "format": {
                "type": "json_schema",
                "name": "math_result",
                "schema": MathResult.model_json_schema(),
            },
        },
    )
    print(f"成功: {resp.content[0].text}")
except Exception as e:
    print(f"失败: {e}")
