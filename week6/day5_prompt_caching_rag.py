"""
周6 Day5 穿插: Prompt Caching 在 RAG 中的应用

核心问题: RAG 每次查询都重复发送 system prompt, 能不能缓存省钱?

Prompt Caching 定价 (Sonnet 4.6):
  普通 input:   $3.00/M
  缓存写入:     $3.75/M (+25%)
  缓存读取:     $0.30/M (-90%)
  → 第 2 次起, 缓存部分省 90%

限制:
  - Sonnet/Haiku 最低 1024 tokens 才触发缓存
  - 前缀匹配: 从请求开头到 cache_control 标记必须完全一致

实验:
  1. 短 system prompt (~100 tokens) + cache_control → 观察是否触发
  2. 长 system prompt (~1500 tokens, 加领域知识) + cache_control → 连续 3 次查询
  3. 对比 usage 中的 cache_creation_input_tokens / cache_read_input_tokens

预估成本: ~$0.02
"""
import anthropic
import os
import time
import json

OFOX_API_KEY = os.environ.get("OFOX_API_KEY", "")
claude_client = anthropic.Anthropic(api_key=OFOX_API_KEY, base_url="https://api.ofox.io/anthropic")

LLM_MODEL = "claude-sonnet-4-6-20250627"

# ============================================================
# 两种 System Prompt
# ============================================================

# A: 短 prompt (~100 tokens) — Day3 的 RAG prompt
SHORT_SYSTEM = """You are a literary analysis assistant. Answer questions based ONLY on the provided context excerpts.

Rules:
- Use ONLY the information in the provided context to answer
- If the context doesn't contain enough information, say "Based on the provided excerpts, I cannot fully answer this question"
- Keep answers concise (3-5 sentences)
- Reference specific details from the context to support your answer"""

# B: 长 prompt (~1500 tokens) — 加入领域知识 + 分析框架 + few-shot
LONG_SYSTEM = """You are a literary analysis assistant specializing in 19th-century Russian literature, with deep expertise in Leo Tolstoy's works.

## Your Knowledge Domain
- Tolstoy's major works: War and Peace, Anna Karenina, The Death of Ivan Ilyich, Resurrection
- Historical context: Napoleonic Wars (1803-1815), Russian society structure, aristocratic culture
- Literary techniques: narrative perspective, historical realism, psychological characterization
- Key themes: war and peace, family and society, spiritual seeking, hypocrisy of upper class

## Analysis Framework
When analyzing passages, consider these dimensions:
1. **Character Analysis**: motivations, relationships, psychological depth, character development
2. **Social Commentary**: class dynamics, hypocrisy, moral criticism, societal norms
3. **Historical Context**: real events referenced, accuracy of portrayal, Tolstoy's interpretation
4. **Literary Technique**: narrative voice, irony, symbolism, foreshadowing
5. **Thematic Significance**: how the passage connects to the novel's broader themes

## Answer Rules
- Answer ONLY based on the provided context excerpts
- If the context doesn't contain enough information, say "Based on the provided excerpts, I cannot fully answer this question" and explain what's missing
- Keep answers concise (3-5 sentences for simple questions, up to 8 for complex analysis)
- Reference specific details from the context to support your answer
- Distinguish between what the text explicitly states and what can be reasonably inferred

## Quality Standards
- Avoid plot spoilers beyond what's in the provided excerpts
- Use precise literary terminology where appropriate
- When characters are introduced, note their social position and relationships
- Pay attention to Tolstoy's use of French phrases and what they reveal about characters
- Consider the narrator's tone — Tolstoy frequently uses subtle irony

## Example Analysis

Question: "How does Tolstoy characterize Princess Hélène?"
Context: [excerpt about Hélène at the soirée]

Good answer: "Tolstoy presents Princess Hélène primarily through her physical appearance and its effect on others, describing her 'marble shoulders' and 'invariable smile.' This emphasis on surface beauty with minimal inner life is Tolstoy's characteristic technique for depicting characters he views critically — beauty without substance reflects his broader critique of Petersburg society's values."

Bad answer: "Hélène is described as beautiful." (Too brief, no analysis, no connection to themes)

## Output Format
- Lead with your main analytical point
- Support with specific textual evidence from the excerpts
- Connect to broader themes when relevant
- End with any caveats about limitations of the provided context"""

# 3 个不同的查询
QUERIES = [
    "What is Anna Pavlovna's opinion about Napoleon?",
    "How does Pierre behave at the soirée?",
    "What role does Prince Vasili play in the story?",
]

# 模拟 RAG 检索到的 context (简短, 重点不在内容)
FAKE_CONTEXT = """[Excerpt 1]
Anna Pávlovna had had a cough for some days. She was, as she said, suffering from la grippe; grippe being then a new word in St. Petersburg, used only by the elite.

[Excerpt 2]
"If you have nothing better to do, Count, and if the prospect of spending an evening with a poor invalid is not too terrible, I shall be very charmed to see you tonight between 7 and 10; Annette Schérer."

[Excerpt 3]
"Heavens! what a virulent attack!" replied the prince, not in the least disconcerted by this reception. He had just entered, wearing an embroidered court uniform, knee breeches, and shoes, and had stars on his breast and a serene expression on his flat face."""


# ============================================================
# 实验函数
# ============================================================

def query_with_cache(system_prompt, query, context, label=""):
    """发送带 cache_control 的请求"""
    t0 = time.time()
    try:
        response = claude_client.messages.create(
            model=LLM_MODEL,
            max_tokens=200,
            system=[
                {
                    "type": "text",
                    "text": system_prompt,
                    "cache_control": {"type": "ephemeral"},
                }
            ],
            messages=[
                {
                    "role": "user",
                    "content": f"Context:\n{context}\n\n---\nQuestion: {query}",
                }
            ],
        )
        elapsed = time.time() - t0

        usage = response.usage
        result = {
            "label": label,
            "query": query,
            "input_tokens": usage.input_tokens,
            "output_tokens": usage.output_tokens,
            "cache_creation": getattr(usage, "cache_creation_input_tokens", None),
            "cache_read": getattr(usage, "cache_read_input_tokens", None),
            "elapsed": elapsed,
            "answer_preview": response.content[0].text[:80],
            "error": None,
        }
    except Exception as e:
        elapsed = time.time() - t0
        result = {
            "label": label,
            "query": query,
            "input_tokens": 0,
            "output_tokens": 0,
            "cache_creation": None,
            "cache_read": None,
            "elapsed": elapsed,
            "answer_preview": "",
            "error": str(e)[:120],
        }

    return result


def query_without_cache(system_prompt, query, context, label=""):
    """发送不带 cache_control 的请求 (baseline)"""
    t0 = time.time()
    response = claude_client.messages.create(
        model=LLM_MODEL,
        max_tokens=200,
        system=system_prompt,
        messages=[
            {
                "role": "user",
                "content": f"Context:\n{context}\n\n---\nQuestion: {query}",
            }
        ],
    )
    elapsed = time.time() - t0

    usage = response.usage
    return {
        "label": label,
        "query": query,
        "input_tokens": usage.input_tokens,
        "output_tokens": usage.output_tokens,
        "cache_creation": getattr(usage, "cache_creation_input_tokens", None),
        "cache_read": getattr(usage, "cache_read_input_tokens", None),
        "elapsed": elapsed,
        "answer_preview": response.content[0].text[:80],
        "error": None,
    }


def print_result(r):
    """格式化打印单次结果"""
    if r["error"]:
        print(f"  ❌ {r['label']}: {r['error']}")
        return

    print(f"  {r['label']}:")
    print(f"    input={r['input_tokens']}  output={r['output_tokens']}  "
          f"cache_create={r['cache_creation']}  cache_read={r['cache_read']}  "
          f"({r['elapsed']:.1f}s)")
    print(f"    \"{r['answer_preview']}...\"")


# ============================================================
# 主实验
# ============================================================

def main():
    all_results = []

    # === 实验1: 短 system prompt ===
    print("=" * 70)
    print("实验1: 短 System Prompt (~100 tokens) + cache_control")
    print("  Sonnet 最低 1024 tokens 才触发缓存, 预期: 不触发")
    print("=" * 70)

    for i, q in enumerate(QUERIES):
        r = query_with_cache(SHORT_SYSTEM, q, FAKE_CONTEXT, f"短prompt Q{i + 1}")
        print_result(r)
        all_results.append(r)

    # === 实验2: 长 system prompt ===
    print(f"\n{'=' * 70}")
    print("实验2: 长 System Prompt (~1500 tokens) + cache_control")
    print("  预期: Q1 cache_creation > 0, Q2-Q3 cache_read > 0")
    print("=" * 70)

    for i, q in enumerate(QUERIES):
        r = query_with_cache(LONG_SYSTEM, q, FAKE_CONTEXT, f"长prompt Q{i + 1}")
        print_result(r)
        all_results.append(r)

    # === 实验3: 无缓存 baseline ===
    print(f"\n{'=' * 70}")
    print("实验3: 长 System Prompt, 不加 cache_control (baseline)")
    print("=" * 70)

    for i, q in enumerate(QUERIES):
        r = query_without_cache(LONG_SYSTEM, q, FAKE_CONTEXT, f"baseline Q{i + 1}")
        print_result(r)
        all_results.append(r)

    # === 成本分析 ===
    print(f"\n{'=' * 70}")
    print("成本分析")
    print("=" * 70)

    # 理论计算: 假设 system prompt = 1500 tokens, 每次 user message = 300 tokens
    sys_tokens = 1500
    user_tokens = 300
    n_queries = 10

    # 无缓存
    no_cache_cost = n_queries * (sys_tokens + user_tokens) * 3 / 1e6
    # 有缓存 (首次写入 + 后续读取)
    cache_write_cost = sys_tokens * 3.75 / 1e6
    cache_read_cost = (n_queries - 1) * sys_tokens * 0.30 / 1e6
    user_cost = n_queries * user_tokens * 3 / 1e6
    with_cache_cost = cache_write_cost + cache_read_cost + user_cost

    print(f"\n  假设: system prompt = {sys_tokens} tokens, user message = {user_tokens} tokens")
    print(f"  连续 {n_queries} 次查询 (5 分钟内, TTL 不过期)")
    print(f"\n  无缓存: {n_queries} × ({sys_tokens} + {user_tokens}) × $3/M = ${no_cache_cost:.4f}")
    print(f"  有缓存: 写入 {sys_tokens} × $3.75/M + 读取 {n_queries - 1} × {sys_tokens} × $0.30/M + user {n_queries} × {user_tokens} × $3/M")
    print(f"         = ${cache_write_cost:.4f} + ${cache_read_cost:.4f} + ${user_cost:.4f} = ${with_cache_cost:.4f}")
    print(f"  节省: {(1 - with_cache_cost / no_cache_cost) * 100:.0f}%")

    print(f"\n  关键: system prompt 占 input 的 {sys_tokens / (sys_tokens + user_tokens) * 100:.0f}%")
    print(f"  如果 system prompt 只有 100 tokens (占 {100 / (100 + user_tokens) * 100:.0f}%),")
    print(f"  即使缓存命中, 节省也很有限")

    # 保存
    save_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "day5_caching_results.json")
    with open(save_path, "w") as f:
        json.dump(all_results, f, indent=2, ensure_ascii=False)
    print(f"\n结果已保存: {save_path}")

    # 观察要点
    print(f"\n{'=' * 70}")
    print("观察要点:")
    print("  1. cache_creation / cache_read 是 None 还是有值? (OFOX 是否支持)")
    print("  2. 短 prompt 的 cache 字段和长 prompt 有区别吗? (1024 门槛)")
    print("  3. 如果缓存生效, Q2/Q3 的 input_tokens 会变少吗?")
    print("  4. 缓存命中时延迟有变化吗? (理论上更快)")
    print("  5. RAG 场景下 system prompt 通常很短, Prompt Caching 值不值得?")
    print(f"{'=' * 70}")


if __name__ == "__main__":
    main()
