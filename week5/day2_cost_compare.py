"""
周5 Day2: 长上下文 vs RAG 成本对比
纯计算，不调 API

三种方案:
A. 长上下文: 每次把整个文档塞进 context
B. 长上下文 + Prompt Caching: 文档缓存，后续查询付缓存价
C. RAG: 一次性 embedding，每次只检索 top-k 片段

对比维度:
- 单次查询成本
- N 次查询总成本（找交叉点）
- 不同文档大小的影响
"""


# ===== 价格参数 (2026 年) =====

MODELS = {
    "sonnet": {
        "name": "Sonnet 4.6",
        "input": 3.00,        # $/MTok
        "output": 15.00,      # $/MTok
        "cache_write": 3.75,  # $/MTok (首次写入缓存)
        "cache_read": 0.30,   # $/MTok (命中缓存)
    },
    "haiku": {
        "name": "Haiku 4.5",
        "input": 0.80,
        "output": 4.00,
        "cache_write": 1.00,
        "cache_read": 0.08,
    },
    "opus": {
        "name": "Opus 4.7",
        "input": 15.00,
        "output": 75.00,
        "cache_write": 18.75,
        "cache_read": 1.50,
    },
}

EMBEDDING_COST = 0.02  # $/MTok (OpenAI text-embedding-3-small)

# RAG 检索参数
RAG_TOP_K = 5           # 每次检索返回的 chunk 数
RAG_CHUNK_TOKENS = 500  # 每个 chunk 的 token 数
RAG_QUERY_TOKENS = 50   # query embedding 的 token 数

# 通用参数
PROMPT_OVERHEAD = 200   # system prompt + 指令的 token 数
AVG_OUTPUT_TOKENS = 500 # 平均回答长度


def cost_per_mtok(tokens, price_per_mtok):
    """计算 token 费用"""
    return tokens / 1_000_000 * price_per_mtok


def plan_a_cost(doc_tokens, model, n_queries=1):
    """方案 A: 纯长上下文，每次全量输入"""
    m = MODELS[model]
    input_tokens = doc_tokens + PROMPT_OVERHEAD
    per_query = (
        cost_per_mtok(input_tokens, m["input"])
        + cost_per_mtok(AVG_OUTPUT_TOKENS, m["output"])
    )
    return {
        "per_query": per_query,
        "total": per_query * n_queries,
        "setup": 0,
    }


def plan_b_cost(doc_tokens, model, n_queries=1):
    """方案 B: 长上下文 + Prompt Caching"""
    m = MODELS[model]
    input_tokens = doc_tokens + PROMPT_OVERHEAD

    # 第 1 次: 写缓存 (cache_write 价格)
    first_query = (
        cost_per_mtok(input_tokens, m["cache_write"])
        + cost_per_mtok(AVG_OUTPUT_TOKENS, m["output"])
    )

    # 后续: 读缓存 (cache_read 价格)
    cached_query = (
        cost_per_mtok(input_tokens, m["cache_read"])
        + cost_per_mtok(AVG_OUTPUT_TOKENS, m["output"])
    )

    if n_queries == 1:
        return {"per_query": first_query, "total": first_query, "setup": 0}

    total = first_query + cached_query * (n_queries - 1)
    avg = total / n_queries
    return {
        "per_query": avg,  # 平均每次
        "per_query_cached": cached_query,  # 命中缓存时
        "per_query_first": first_query,    # 首次
        "total": total,
        "setup": 0,
    }


def plan_c_cost(doc_tokens, model, n_queries=1):
    """方案 C: RAG"""
    m = MODELS[model]

    # 一次性 embedding 成本
    embedding_setup = cost_per_mtok(doc_tokens, EMBEDDING_COST)

    # 每次查询: embed query + LLM 调用 (只传 top-k chunks)
    retrieve_tokens = RAG_TOP_K * RAG_CHUNK_TOKENS  # 检索到的内容
    input_tokens = retrieve_tokens + PROMPT_OVERHEAD
    query_embedding = cost_per_mtok(RAG_QUERY_TOKENS, EMBEDDING_COST)

    per_query = (
        query_embedding
        + cost_per_mtok(input_tokens, m["input"])
        + cost_per_mtok(AVG_OUTPUT_TOKENS, m["output"])
    )

    return {
        "per_query": per_query,
        "total": embedding_setup + per_query * n_queries,
        "setup": embedding_setup,
    }


def format_cost(cost):
    """格式化成本显示"""
    if cost < 0.001:
        return f"${cost:.6f}"
    elif cost < 1:
        return f"${cost:.4f}"
    else:
        return f"${cost:.2f}"


def compare_single_query(model="sonnet"):
    """对比单次查询成本"""
    m = MODELS[model]
    print(f"\n{'='*70}")
    print(f"单次查询成本对比 — {m['name']}")
    print(f"{'='*70}")
    print(f"参数: output={AVG_OUTPUT_TOKENS} tokens, RAG top-{RAG_TOP_K}×{RAG_CHUNK_TOKENS} tokens")

    doc_sizes = [10_000, 50_000, 100_000, 200_000, 500_000, 1_000_000]

    print(f"\n{'文档大小':>10} {'A.长上下文':>12} {'B.+Caching':>12} {'C.RAG':>12} {'A/C 倍数':>10}")
    print("-" * 60)

    for doc_tokens in doc_sizes:
        a = plan_a_cost(doc_tokens, model)
        b = plan_b_cost(doc_tokens, model)
        c = plan_c_cost(doc_tokens, model)
        ratio = a["per_query"] / c["per_query"]

        label = f"{doc_tokens//1000}K"
        print(f"{label:>10} {format_cost(a['per_query']):>12} {format_cost(b['per_query']):>12} {format_cost(c['per_query']):>12} {ratio:>9.0f}x")

    print(f"\n注: 方案 B 单次=首次写缓存价格，多次查询后均价更低 (见下方)")


def compare_n_queries(doc_tokens, model="sonnet"):
    """对比 N 次查询的总成本，找交叉点"""
    m = MODELS[model]
    doc_label = f"{doc_tokens//1000}K"

    print(f"\n{'='*70}")
    print(f"N 次查询总成本 — {doc_label} tokens, {m['name']}")
    print(f"{'='*70}")

    query_counts = [1, 5, 10, 20, 50, 100, 500, 1000]

    print(f"\n{'查询次数':>8} {'A.长上下文':>12} {'B.+Caching':>12} {'C.RAG':>12} {'B/C 倍数':>10}")
    print("-" * 58)

    for n in query_counts:
        a = plan_a_cost(doc_tokens, model, n)
        b = plan_b_cost(doc_tokens, model, n)
        c = plan_c_cost(doc_tokens, model, n)
        ratio_bc = b["total"] / c["total"] if c["total"] > 0 else float("inf")

        print(f"{n:>8} {format_cost(a['total']):>12} {format_cost(b['total']):>12} {format_cost(c['total']):>12} {ratio_bc:>9.1f}x")


def cost_breakdown(doc_tokens, model="sonnet", n_queries=10):
    """详细成本拆解"""
    m = MODELS[model]
    doc_label = f"{doc_tokens//1000}K"

    print(f"\n{'='*70}")
    print(f"成本拆解 — {doc_label} tokens, {n_queries} 次查询, {m['name']}")
    print(f"{'='*70}")

    # 方案 A
    a = plan_a_cost(doc_tokens, model, n_queries)
    a_input = cost_per_mtok(doc_tokens + PROMPT_OVERHEAD, m["input"]) * n_queries
    a_output = cost_per_mtok(AVG_OUTPUT_TOKENS, m["output"]) * n_queries

    print(f"\n[A] 长上下文:")
    print(f"  input  ({doc_tokens + PROMPT_OVERHEAD:,} × {n_queries}次): {format_cost(a_input)}")
    print(f"  output ({AVG_OUTPUT_TOKENS} × {n_queries}次):          {format_cost(a_output)}")
    print(f"  总计: {format_cost(a['total'])}")

    # 方案 B
    b = plan_b_cost(doc_tokens, model, n_queries)
    b_first = cost_per_mtok(doc_tokens + PROMPT_OVERHEAD, m["cache_write"])
    b_cached = cost_per_mtok(doc_tokens + PROMPT_OVERHEAD, m["cache_read"]) * (n_queries - 1)
    b_output = cost_per_mtok(AVG_OUTPUT_TOKENS, m["output"]) * n_queries

    print(f"\n[B] 长上下文 + Caching:")
    print(f"  首次写缓存:                   {format_cost(b_first)}")
    print(f"  后续读缓存 ({n_queries-1}次):              {format_cost(b_cached)}")
    print(f"  output ({AVG_OUTPUT_TOKENS} × {n_queries}次):          {format_cost(b_output)}")
    print(f"  总计: {format_cost(b['total'])}")
    print(f"  vs A 节省: {(1 - b['total']/a['total'])*100:.0f}%")

    # 方案 C
    c = plan_c_cost(doc_tokens, model, n_queries)
    c_embed = cost_per_mtok(doc_tokens, EMBEDDING_COST)
    c_input = cost_per_mtok(RAG_TOP_K * RAG_CHUNK_TOKENS + PROMPT_OVERHEAD, m["input"]) * n_queries
    c_output = cost_per_mtok(AVG_OUTPUT_TOKENS, m["output"]) * n_queries

    print(f"\n[C] RAG:")
    print(f"  一次性 embedding:              {format_cost(c_embed)}")
    print(f"  input  ({RAG_TOP_K * RAG_CHUNK_TOKENS + PROMPT_OVERHEAD:,} × {n_queries}次):     {format_cost(c_input)}")
    print(f"  output ({AVG_OUTPUT_TOKENS} × {n_queries}次):          {format_cost(c_output)}")
    print(f"  总计: {format_cost(c['total'])}")
    print(f"  vs A 节省: {(1 - c['total']/a['total'])*100:.0f}%")
    print(f"  vs B 节省: {(1 - c['total']/b['total'])*100:.0f}%")


def model_comparison(doc_tokens=100_000, n_queries=10):
    """跨模型对比"""
    doc_label = f"{doc_tokens//1000}K"

    print(f"\n{'='*70}")
    print(f"跨模型对比 — {doc_label} tokens, {n_queries} 次查询")
    print(f"{'='*70}")

    print(f"\n{'模型':>12} {'A.长上下文':>12} {'B.+Caching':>12} {'C.RAG':>12}")
    print("-" * 52)

    for model_key in ["haiku", "sonnet", "opus"]:
        m = MODELS[model_key]
        a = plan_a_cost(doc_tokens, model_key, n_queries)
        b = plan_b_cost(doc_tokens, model_key, n_queries)
        c = plan_c_cost(doc_tokens, model_key, n_queries)
        print(f"{m['name']:>12} {format_cost(a['total']):>12} {format_cost(b['total']):>12} {format_cost(c['total']):>12}")


def real_scenario():
    """真实场景: 企业文档问答系统"""
    print(f"\n{'='*70}")
    print("真实场景: 企业内部文档问答系统")
    print(f"{'='*70}")

    doc_tokens = 500_000   # 50万 token 的技术文档
    daily_queries = 100    # 每天 100 次查询
    monthly_queries = daily_queries * 22  # 22 个工作日

    print(f"\n假设:")
    print(f"  文档量: {doc_tokens:,} tokens (~一个中型技术文档库)")
    print(f"  日查询: {daily_queries}")
    print(f"  月查询: {monthly_queries:,}")

    for model_key in ["haiku", "sonnet"]:
        m = MODELS[model_key]
        a = plan_a_cost(doc_tokens, model_key, monthly_queries)
        b = plan_b_cost(doc_tokens, model_key, monthly_queries)
        c = plan_c_cost(doc_tokens, model_key, monthly_queries)

        print(f"\n--- {m['name']} 月度成本 ---")
        print(f"  A. 长上下文:     {format_cost(a['total'])}/月")
        print(f"  B. + Caching:   {format_cost(b['total'])}/月")
        print(f"  C. RAG:         {format_cost(c['total'])}/月")
        print(f"  A vs C 倍数:    {a['total']/c['total']:.0f}x")


def main():
    print("=== 周5 Day2: 长上下文 vs RAG 成本对比 ===\n")

    # 1. 单次查询对比
    compare_single_query("sonnet")

    # 2. N 次查询总成本 (100K 文档)
    compare_n_queries(100_000, "sonnet")

    # 3. 详细拆解
    cost_breakdown(100_000, "sonnet", n_queries=10)

    # 4. 跨模型对比
    model_comparison(100_000, 10)

    # 5. 真实场景
    real_scenario()

    # 思考题
    print(f"\n{'='*70}")
    print("=== 思考题 ===")
    print("1. Prompt Caching 在什么条件下最划算？（提示: 缓存有 TTL）")
    print("2. RAG 的 embedding 成本几乎可以忽略，真正的成本在哪？")
    print("3. 如果文档每天更新一次，三种方案的运维成本对比如何？")
    print("4. 有没有混合方案？什么时候该用长上下文，什么时候切 RAG？")


if __name__ == "__main__":
    main()
