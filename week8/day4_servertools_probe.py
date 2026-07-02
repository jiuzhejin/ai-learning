"""
周8 附加实验：server-side tools 透传验证
验 DeepSeek Anthropic 端点 / OFOX 代理 是否支持 Anthropic 式 server-side tools，
还是像 week3 OFOX 那样静默忽略。

用法（自己跑，别让我替你跑）：
  .venv/bin/python week8/day4_servertools_probe.py deepseek
  .venv/bin/python week8/day4_servertools_probe.py ofox
  .venv/bin/python week8/day4_servertools_probe.py relay   # 可选：真 Claude 中转(APIYI/ClaudeAPI)做正对照

三态判别（看每个工具末尾的 VERDICT）：
  EXECUTED  → 出现 server_tool_use + *_tool_result 块（真透传真执行）
  IGNORED   → 只有 text 块、没有任何 tool 块（静默忽略，week3 OFOX 那样）
  REJECTED  → 抛 4xx（代理直接拒绝这个 type）
"""
import os
import sys
import hashlib
import anthropic

# ── provider 配置：base_url + key 环境变量 + 模型 + 工具版本 ──────────────
# key 用环境变量，别硬编码（沿用 ETF Agent 的纪律）
PROVIDERS = {
    "deepseek": {
        "base_url": "https://api.deepseek.com/anthropic",
        "key_env": "DEEPSEEK_API_KEY",
        "model": "deepseek-chat",
    },
    "ofox": {
        # 按你 week1 起就在用的 OFOX 代理地址改这里（OFOX_BASE_URL 没设就用占位）
        "base_url": os.environ.get("OFOX_BASE_URL", "https://api.ofox.example/v1"),
        "key_env": "OFOX_API_KEY",
        "model": os.environ.get("OFOX_MODEL", "claude-sonnet-4-6"),
    },
    "relay": {
        # 可选：真 Claude 中转（APIYI/ClaudeAPI），做"应该 EXECUTED"的正对照
        "base_url": os.environ.get("RELAY_BASE_URL", ""),
        "key_env": "RELAY_API_KEY",
        "model": os.environ.get("RELAY_MODEL", "claude-opus-4-8"),
    },
}

# 用基础版 type：真 Claude 的中转也认（没有动态过滤但能跑），兼容性最大
TOOLS = {
    "code_execution": {
        "tool": {"type": "code_execution_20260120", "name": "code_execution"},
        # 让它跑代码，答案我们本地能核对 → 真执行才答得对
        "prompt": "Run Python to compute the SHA256 hex digest of the exact "
                  "string 'deepseek-server-tools' and return only the digest.",
        "result_block_types": {"bash_code_execution_tool_result",
                               "code_execution_tool_result"},
    },
    "web_search": {
        "tool": {"type": "web_search_20250305", "name": "web_search"},
        "prompt": "Search the web for the current top story on Hacker News "
                  "right now and give its title.",
        "result_block_types": {"web_search_tool_result"},
    },
    "web_fetch": {
        "tool": {"type": "web_fetch_20250910", "name": "web_fetch"},
        "prompt": "Fetch https://example.com and tell me the exact text inside "
                  "the <h1> tag.",
        "result_block_types": {"web_fetch_tool_result"},
    },
}


def probe(client, model, name, spec):
    print(f"\n{'='*60}\n[{name}] type={spec['tool']['type']}")
    try:
        resp = client.messages.create(
            model=model,
            max_tokens=1024,
            tools=[spec["tool"]],
            messages=[{"role": "user", "content": spec["prompt"]}],
        )
    except anthropic.APIStatusError as e:
        print(f"  HTTP {e.status_code}: {e.message}")
        print(f"  VERDICT: REJECTED")
        return
    except Exception as e:
        print(f"  ERROR: {type(e).__name__}: {e}")
        print(f"  VERDICT: ERROR")
        return

    block_types = [b.type for b in resp.content]
    has_server_use = any(b.type == "server_tool_use" for b in resp.content)
    has_result = any(b.type in spec["result_block_types"] for b in resp.content)
    text = "".join(b.text for b in resp.content if b.type == "text")

    print(f"  stop_reason : {resp.stop_reason}")
    print(f"  block types : {block_types}")
    print(f"  text        : {text[:200]!r}")

    if has_server_use and has_result:
        verdict = "EXECUTED"
    elif resp.stop_reason == "pause_turn" or has_server_use:
        verdict = "PARTIAL (server_tool_use 出现但无 result，可能要续 pause_turn)"
    else:
        verdict = "IGNORED (只有 text，没有任何 server tool 块)"
    print(f"  VERDICT: {verdict}")


def main():
    if len(sys.argv) < 2 or sys.argv[1] not in PROVIDERS:
        print(f"用法: python {sys.argv[0]} [{'/'.join(PROVIDERS)}]")
        sys.exit(1)
    name = sys.argv[1]
    cfg = PROVIDERS[name]
    key = os.environ.get(cfg["key_env"])
    if not key:
        print(f"缺环境变量 {cfg['key_env']}")
        sys.exit(1)
    if not cfg["base_url"]:
        print(f"{name} 的 base_url 没配（设 {name.upper()}_BASE_URL）")
        sys.exit(1)

    print(f"provider={name}  base_url={cfg['base_url']}  model={cfg['model']}")
    # 本地先算出 code_execution 该有的正确答案，方便核对真执行
    truth = hashlib.sha256(b"deepseek-server-tools").hexdigest()
    print(f"（本地核对用）正确 SHA256 = {truth}")

    client = anthropic.Anthropic(api_key=key, base_url=cfg["base_url"])
    for tname, spec in TOOLS.items():
        probe(client, cfg["model"], tname, spec)


if __name__ == "__main__":
    main()
