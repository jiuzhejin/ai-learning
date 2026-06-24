# Day1 实验3: System Role 效果对比
# 变量: 无角色 / 通用角色 / 专业角色 / 专业角色+约束
# 观察: 回答深度、术语使用、语气差异

import anthropic
import time

OFOX_API_KEY = "sk-of-hkMVQyFAnhLReadYGfHPuBnIaJwYNFUitdOkUdSUiAYTdiXtXWmjRfBjGiQldvwY"
client = anthropic.Anthropic(api_key=OFOX_API_KEY, base_url="https://api.ofox.io/anthropic")
MODEL = "claude-sonnet-4-6-20250627"

# --- 角色变体 ---
ROLES = {
    "A: 无角色": None,

    "B: 通用助手": "You are a helpful assistant.",

    "C: 安全专家": (
        "You are a senior application security engineer with 10 years of experience. "
        "You specialize in OWASP Top 10, threat modeling, and secure code review."
    ),

    "D: 安全专家+约束": (
        "You are a senior application security engineer with 10 years of experience. "
        "You specialize in OWASP Top 10, threat modeling, and secure code review. "
        "When reviewing code, always: "
        "1) Identify the vulnerability type (CWE number if applicable). "
        "2) Explain the attack vector with a concrete example. "
        "3) Provide a fixed version of the code. "
        "4) Rate severity as Critical/High/Medium/Low. "
        "Keep your response under 300 words."
    ),
}

# --- 测试问题: 故意有漏洞的代码 ---
QUESTION = """
Review this Python code for security issues:

```python
from flask import Flask, request
import sqlite3

app = Flask(__name__)

@app.route('/search')
def search():
    query = request.args.get('q', '')
    conn = sqlite3.connect('app.db')
    cursor = conn.execute(f"SELECT * FROM products WHERE name LIKE '%{query}%'")
    results = cursor.fetchall()
    return f"<h1>Results for: {query}</h1><ul>{''.join(f'<li>{r[1]}</li>' for r in results)}</ul>"
```
"""

# ========== 跑实验 ==========
for name, role in ROLES.items():
    print("=" * 70)
    print(f"实验 {name}")
    print("=" * 70)

    kwargs = {
        "model": MODEL,
        "max_tokens": 1500,
        "messages": [{"role": "user", "content": QUESTION}],
    }
    if role:
        kwargs["system"] = role

    start = time.time()
    resp = client.messages.create(**kwargs)
    elapsed = time.time() - start

    print(resp.content[0].text)
    print(f"\n⏱ {elapsed:.2f}s | tokens: in={resp.usage.input_tokens} out={resp.usage.output_tokens}")
    print()

# ========== 你要观察的 ==========
# 1. A vs B: "无角色" 和 "通用助手" 有区别吗？（可能差别不大）
# 2. B vs C: 加了专业角色后，是否出现 CWE 编号、OWASP 术语？回答深度如何？
# 3. C vs D: 加了输出约束后，格式是否统一？是否遵守了 300 字限制？
# 4. 关注 Claude 是否同时发现了 SQL 注入 AND XSS 两个漏洞（代码里有两个）
# 5. 思考: role 设定 vs 直接在 user message 里说——有区别吗？
#    （下一个实验可以试试把角色信息放 user message 里对比）
