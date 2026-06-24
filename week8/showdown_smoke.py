"""
周8 长上下文 vs RAG 对决 —— Step 0: DeepSeek 接入 smoke 测试

目的（在搭完整 harness 前，用真调用探明 3 件事）:
  1. V4 模型 id 到底是哪个（通过 Anthropic 格式端点）
  2. 缓存 usage 字段叫什么（成本记账要用）
  3. 缓存怎么触发：cache_control 显式标记 vs 隐式前缀缓存

只有生成器搬 DeepSeek，这里只测生成器这一条链路。
运行: ~/ai-learning/.venv/bin/python week8/showdown_smoke.py
"""

import os
import json
import time
import anthropic

DEEPSEEK_KEY = os.environ.get("DEEPSEEK_API_KEY", "")
DEEPSEEK_BASE_URL = "https://api.deepseek.com/anthropic"

client = anthropic.Anthropic(api_key=DEEPSEEK_KEY, base_url=DEEPSEEK_BASE_URL,
                             timeout=120.0, max_retries=3)

# 候选模型 id——逐个试，报哪个能用（memory 6-22: v4-flash / v4-pro）
CANDIDATE_MODELS = ["deepseek-v4-pro", "deepseek-v4-flash", "deepseek-chat", "deepseek-reasoner"]

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
CORPUS_PATH = os.path.join(SCRIPT_DIR, "..", "week7", "franklin_auto_body.txt")


def dump_usage(usage):
    """把 usage 对象完整打出来，看 DeepSeek 到底报哪些字段（尤其缓存相关）"""
    try:
        return json.dumps(usage.model_dump(), indent=2, ensure_ascii=False)
    except Exception:
        return str(usage)


# ============================================================
# 测试 1: 模型 id 探测 —— 哪个候选能调通
# ============================================================
def test_model_ids():
    print("=" * 60)
    print("测试 1: 模型 id 探测")
    print("=" * 60)
    working = []
    for m in CANDIDATE_MODELS:
        try:
            t0 = time.time()
            resp = client.messages.create(
                model=m, max_tokens=20,
                messages=[{"role": "user", "content": "Reply with exactly: OK"}],
            )
            dt = time.time() - t0
            print(f"  ✅ {m}: 通 ({dt:.1f}s) -> {resp.content[0].text!r}")
            working.append(m)
        except Exception as e:
            print(f"  ❌ {m}: {type(e).__name__}: {str(e)[:120]}")
    return working


# ============================================================
# 测试 2: usage 字段 —— 普通一次调用，看报哪些字段
# ============================================================
def test_usage_fields(model):
    print("\n" + "=" * 60)
    print(f"测试 2: usage 字段（model={model}）")
    print("=" * 60)
    resp = client.messages.create(
        model=model, max_tokens=50,
        messages=[{"role": "user", "content": "用一句话介绍本杰明·富兰克林。"}],
    )
    print("回答:", resp.content[0].text[:100])
    print("usage 完整字段:")
    print(dump_usage(resp.usage))


# ============================================================
# 测试 3: 缓存触发 —— 同一长前缀调两次，对比 usage
#   A) 隐式：不加 cache_control，纯靠前缀相同
#   B) 显式：加 cache_control 标记
# 看哪种方式第二次出现 cache_read，字段叫什么名
# ============================================================
def test_caching(model):
    print("\n" + "=" * 60)
    print(f"测试 3: 缓存触发（model={model}）")
    print("=" * 60)

    # 取真语料前 ~8k 字符当前缀（够过缓存最低门槛，又不烧太多 token）
    with open(CORPUS_PATH) as f:
        prefix = f.read()[:8000]
    print(f"前缀长度: {len(prefix)} 字符（~{len(prefix)//4} token）\n")

    def ask(use_cache_control, question, label):
        if use_cache_control:
            # 显式：把长前缀单独做成一个 block 标 cache_control
            content = [
                {"type": "text", "text": prefix,
                 "cache_control": {"type": "ephemeral"}},
                {"type": "text", "text": f"\n\n问题: {question}"},
            ]
        else:
            content = [{"type": "text", "text": f"{prefix}\n\n问题: {question}"}]
        t0 = time.time()
        resp = client.messages.create(
            model=model, max_tokens=60,
            messages=[{"role": "user", "content": content}],
        )
        print(f"  [{label}] {time.time()-t0:.1f}s")
        print("  usage:", dump_usage(resp.usage).replace("\n", " "))
        print()

    print("--- A) 隐式前缀缓存（无 cache_control，前缀相同，连调两次）---")
    ask(False, "富兰克林出生在哪个城市？", "隐式·第1次")
    ask(False, "富兰克林的父亲做什么职业？", "隐式·第2次")

    print("--- B) 显式 cache_control 标记（连调两次）---")
    ask(True, "富兰克林出生在哪个城市？", "显式·第1次")
    ask(True, "富兰克林的父亲做什么职业？", "显式·第2次")

    print(">>> 看点：第2次的 usage 里有没有出现 cache_read / cache_hit 类字段，")
    print(">>>       以及隐式 vs 显式哪种触发了缓存——这决定长上下文臂怎么写。")


if __name__ == "__main__":
    if not DEEPSEEK_KEY:
        raise SystemExit("DEEPSEEK_API_KEY 未设置")

    working = test_model_ids()
    if not working:
        raise SystemExit("\n没有候选模型能调通——可能模型 id 都不对，或端点/key 有问题。")

    model = working[0]
    print(f"\n>>> 用 {model} 继续后续测试\n")
    test_usage_fields(model)
    test_caching(model)

    print("\n" + "=" * 60)
    print("把上面三段输出贴给我，我据此搭完整对决 harness。")
    print("=" * 60)
