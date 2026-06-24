# Day4 穿插: 流式 JSON 增量解析
# 场景: 模型流式输出结构化数据，客户端边收边处理，不等完整响应
# 两种方案对比: JSONL（逐行） vs JSON 数组（更难）

import anthropic
import json
import time

OFOX_API_KEY = "sk-of-hkMVQyFAnhLReadYGfHPuBnIaJwYNFUitdOkUdSUiAYTdiXtXWmjRfBjGiQldvwY"
client = anthropic.Anthropic(api_key=OFOX_API_KEY, base_url="https://api.ofox.io/anthropic")
MODEL = "claude-sonnet-4-6-20250627"

# ========== 方案 A: JSONL（每行一个 JSON 对象）==========
print("=" * 60)
print("方案 A: JSONL 流式解析（推荐）")
print("=" * 60)

PROMPT_JSONL = """列出 8 个常见 HTTP 状态码。每行一个 JSON 对象，不要其他文字，不要```。
格式示例:
{"code": 200, "name": "OK", "category": "成功"}
{"code": 404, "name": "Not Found", "category": "客户端错误"}"""

buffer = ""
parsed_count = 0
first_parse_time = None
start = time.time()

with client.messages.stream(
    model=MODEL,
    max_tokens=1024,
    messages=[{"role": "user", "content": PROMPT_JSONL}],
) as stream:
    for text in stream.text_stream:
        buffer += text

        # 按行尝试解析
        while "\n" in buffer:
            line, buffer = buffer.split("\n", 1)
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
                parsed_count += 1
                elapsed = time.time() - start
                if first_parse_time is None:
                    first_parse_time = elapsed
                print(f"  [{elapsed:.2f}s] ✅ #{parsed_count}: {obj['code']} {obj['name']} ({obj['category']})")
            except json.JSONDecodeError:
                print(f"  ⏳ 跳过非JSON: {line[:50]}")

# 处理 buffer 里剩余的最后一行
if buffer.strip():
    try:
        obj = json.loads(buffer.strip())
        parsed_count += 1
        print(f"  [{time.time()-start:.2f}s] ✅ #{parsed_count}: {obj['code']} {obj['name']} ({obj['category']})")
    except json.JSONDecodeError:
        pass

total_time = time.time() - start
print(f"\n  共解析 {parsed_count} 条 | 首条: {first_parse_time:.2f}s | 总耗时: {total_time:.2f}s")

# ========== 方案 B: JSON 数组增量解析（更难，对比用）==========
print("\n" + "=" * 60)
print("方案 B: JSON 数组增量解析（挑战）")
print("=" * 60)

PROMPT_ARRAY = """列出 5 个常见 HTTP 状态码，输出为 JSON 数组。不要其他文字，不要```。
[
  {"code": 200, "name": "OK", "category": "成功"},
  ...
]"""

buffer2 = ""
parsed_count2 = 0
start2 = time.time()

# 简单的增量解析器: 追踪花括号深度，提取完整的 {} 对象
brace_depth = 0
current_obj = ""
in_string = False
escape_next = False

with client.messages.stream(
    model=MODEL,
    max_tokens=1024,
    messages=[{"role": "user", "content": PROMPT_ARRAY}],
) as stream:
    for text in stream.text_stream:
        for char in text:
            if escape_next:
                current_obj += char
                escape_next = False
                continue

            if char == '\\' and in_string:
                current_obj += char
                escape_next = True
                continue

            if char == '"' and not escape_next:
                in_string = not in_string
                current_obj += char
                continue

            if in_string:
                current_obj += char
                continue

            # 不在字符串里
            if char == '{':
                brace_depth += 1
                current_obj += char
            elif char == '}':
                brace_depth -= 1
                current_obj += char
                if brace_depth == 0 and current_obj.strip():
                    try:
                        obj = json.loads(current_obj)
                        parsed_count2 += 1
                        elapsed = time.time() - start2
                        print(f"  [{elapsed:.2f}s] ✅ #{parsed_count2}: {obj['code']} {obj['name']}")
                    except json.JSONDecodeError:
                        print(f"  ❌ 解析失败: {current_obj[:50]}")
                    current_obj = ""
            elif brace_depth > 0:
                current_obj += char

total_time2 = time.time() - start2
print(f"\n  共解析 {parsed_count2} 条 | 总耗时: {total_time2:.2f}s")

# ========== 你要观察的 ==========
# 1. JSONL vs JSON数组: 哪个更容易增量解析？
# 2. 一个 text delta 会包含半个 JSON 对象吗？（buffer 的必要性）
# 3. 首条解析时间 vs 总耗时 — 流式解析的延迟优势有多大？
# 4. JSON数组解析器的复杂度 — 值得吗？生产环境你会选哪种？
# 5. 模型有没有严格遵守格式？如果前后加了解释文字怎么办？
