# 测试七牛云 AI 代理访问 Claude API
# 七牛云提供 OpenAI 兼容格式的 Claude API 代理
# 注册获取 API Key: https://portal.qiniu.com/ai-inference/api-key
# 新用户有 6 亿免费 token

import os
import anthropic
from openai import OpenAI

# 七牛云 API 配置
QINIU_API_KEY = os.environ.get("QINIU_API_KEY", "YOUR_API_KEY_HERE")
QINIU_BASE_URL = "https://api.qnaigc.com"

# --- 方式1: OpenAI 兼容格式 (推荐，七牛云原生支持) ---
print("=" * 50)
print("方式1: OpenAI 兼容格式调用 Claude")
print("=" * 50)

openai_client = OpenAI(
    api_key=QINIU_API_KEY,
    base_url=f"{QINIU_BASE_URL}/v1",
)

try:
    response = openai_client.chat.completions.create(
        model="claude-sonnet-4-20250514",
        max_tokens=256,
        messages=[{"role": "user", "content": "你好！请用一句话介绍你自己。"}],
    )
    print(f"模型: {response.model}")
    print(f"回复: {response.choices[0].message.content}")
    if response.usage:
        print(f"Token: input={response.usage.prompt_tokens}, output={response.usage.completion_tokens}")
    print("✅ OpenAI 兼容格式 - 成功!")
except Exception as e:
    print(f"❌ 失败: {e}")

print()

# --- 方式2: Anthropic 原生格式 ---
print("=" * 50)
print("方式2: Anthropic 原生格式调用 Claude")
print("=" * 50)

anthropic_client = anthropic.Anthropic(
    api_key=QINIU_API_KEY,
    base_url=QINIU_BASE_URL,
)

try:
    message = anthropic_client.messages.create(
        model="claude-sonnet-4-20250514",
        max_tokens=256,
        messages=[{"role": "user", "content": "你好！请用一句话介绍你自己。"}],
    )
    print(f"模型: {message.model}")
    print(f"回复: {message.content[0].text}")
    print(f"Token: input={message.usage.input_tokens}, output={message.usage.output_tokens}")
    print("✅ Anthropic 原生格式 - 成功!")
except Exception as e:
    print(f"❌ 失败: {e}")

print()

# --- 方式3: 查看可用模型列表 ---
print("=" * 50)
print("方式3: 查询可用模型列表")
print("=" * 50)

try:
    models = openai_client.models.list()
    claude_models = [m.id for m in models.data if "claude" in m.id.lower()]
    print(f"可用 Claude 模型 ({len(claude_models)} 个):")
    for m in sorted(claude_models):
        print(f"  - {m}")
    print("✅ 模型列表获取 - 成功!")
except Exception as e:
    print(f"❌ 失败: {e}")
