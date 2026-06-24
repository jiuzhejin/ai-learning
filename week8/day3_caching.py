"""
周8 Day3 —— Prompt Caching 实测（DeepSeek 自动前缀缓存）

背景: DeepSeek 缓存和 Anthropic 不同——自动触发、无 TTL 旋钮、零写入溢价。
所以原计划的"选哪个 TTL"在这里没旋钮可选，实验改成问:
  谁吃得到缓存(B) / 怎么吃到、吃多久、标记有没有用(C)。

子命令（每块都是 A/B 对照，指标先定）:
  hitrate  —— B块: 从已跑的 showdown_{rag,lc}_results.json 逐题算缓存命中率
              指标: cache_read / (input_tokens + cache_read)
              假设: LC 第1题0%、第2题起~95%; RAG 全程低(前缀随检索块每题变)
              ★ 免费，不调 API

  prefix   —— C1: 前缀敏感性。warm 一个前缀后，改 首/中/尾 token 各调一次
              指标: 每个变体的 cache_read tokens
              教: 缓存匹配"最长公共前缀"，越早改命中越少

  persist  —— C2: 持久性。同前缀间隔 0s / 60s 再调
              指标: cache_read 是否仍命中
              教: 短间隔稳定命中; 真实过期(几小时~几天)单次 session 测不了，诚实标注

  control  —— C3: cache_control 标记有没有用。加 vs 不加，各连调两次
              指标: 第2次 cache_read
              教: DeepSeek 自动缓存，显式标记多余(对比 Anthropic 必须标)

运行: ~/ai-learning/.venv/bin/python week8/day3_caching.py <hitrate|prefix|persist|control>
"""

import os
import sys
import json
import time
import anthropic

DEEPSEEK_KEY = os.environ.get("DEEPSEEK_API_KEY", "")
DEEPSEEK_BASE_URL = "https://api.deepseek.com/anthropic"
GEN_MODEL = "deepseek-chat"  # 对齐 showdown 生成器

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
CORPUS_PATH = os.path.join(SCRIPT_DIR, "..", "week7", "franklin_auto_body.txt")

client = anthropic.Anthropic(api_key=DEEPSEEK_KEY, base_url=DEEPSEEK_BASE_URL,
                             timeout=120.0, max_retries=3)


def usage_of(resp):
    """统一取 4 个 token 字段（DeepSeek 报 Anthropic 同款名）"""
    u = resp.usage
    return {
        "input": u.input_tokens,                                      # 未命中(全价)
        "cache_read": getattr(u, "cache_read_input_tokens", 0) or 0,  # 命中部分
        "cache_creation": getattr(u, "cache_creation_input_tokens", 0) or 0,
        "output": u.output_tokens,
    }


def ask(content, max_tokens=30):
    """发一次请求，返回 usage 字典。content 可为字符串或 block 列表。"""
    if isinstance(content, str):
        content = [{"type": "text", "text": content}]
    resp = client.messages.create(
        model=GEN_MODEL, max_tokens=max_tokens,
        messages=[{"role": "user", "content": content}],
    )
    return usage_of(resp)


def load_corpus(n_chars):
    with open(CORPUS_PATH) as f:
        return f.read()[:n_chars]


# ============================================================
# B块: hitrate —— 从已跑结果逐题算缓存命中率（免费）
# ============================================================
def cmd_hitrate():
    print("=" * 64)
    print("B块: RAG vs LC 逐题缓存命中率（读已跑数据，不调 API）")
    print("指标: hit% = cache_read / (input_tokens + cache_read)")
    print("=" * 64)

    for arm in ["rag", "lc"]:
        path = os.path.join(SCRIPT_DIR, f"showdown_{arm}_results.json")
        if not os.path.exists(path):
            print(f"\n[{arm}] 缺 {path}，跳过")
            continue
        recs = json.load(open(path))["records"]
        print(f"\n— {arm.upper()} 臂（{len(recs)} 题，按执行顺序）—")
        tot_full = tot_read = 0
        rows = []
        for i, (qid, r) in enumerate(recs.items(), 1):
            u = r["gen_usage"]
            full, read = u["input_tokens"], u["cache_read"]
            tot_full += full
            tot_read += read
            hit = read / (full + read) if (full + read) else 0
            rows.append((i, qid, full, read, hit))
        # 只打前 5 题看演化 + 省略号 + 汇总（55 题太长）
        for i, qid, full, read, hit in rows[:5]:
            print(f"  第{i:>2}题 {qid:<6} full_in={full:>6,} cache_read={read:>6,} hit={hit:>5.1%}")
        if len(rows) > 5:
            print(f"  ... 省略中间 {len(rows)-5} 题 ...")
        agg_hit = tot_read / (tot_full + tot_read) if (tot_full + tot_read) else 0
        print(f"  ▶ 全臂汇总: full_in={tot_full:>8,} cache_read={tot_read:>8,} "
              f"整体hit={agg_hit:.1%}")

    print("\n>>> 看点: LC 第1题 hit≈0(付全价)、第2题起飙到~95%(90k 稳定前缀)；")
    print(">>>       RAG 整体 hit 低——检索 top-2 块每题都变，前缀对不上，缓存吃不到。")
    print(">>>       这解释了 Day2 '缓存只把 LC 成本砍 88%，RAG 几乎没省'。")


# ============================================================
# C1: prefix —— 前缀敏感性
# ============================================================
def cmd_prefix():
    print("=" * 64)
    print("C1: 前缀敏感性（改 首/中/尾 token，看 cache_read 怎么变）")
    print("=" * 64)
    base = load_corpus(6000)  # ~1.5k token，够过缓存单元门槛
    q = "\n\n用一句话概括上文。"

    print(f"\n前缀 {len(base)} 字符（~{len(base)//4} token）")
    print("\n[warm] 先调一次原始前缀建立缓存:")
    w = ask(base + q)
    print(f"   input={w['input']:,} cache_read={w['cache_read']:,}")

    def mutate(label, text):
        u = ask(text + q)
        print(f"   [{label:<10}] input={u['input']:>6,} cache_read={u['cache_read']:>6,}")
        return u

    print("\n[对照] 各变体调一次，比 cache_read:")
    mutate("原样", base)                                   # 应满命中
    mutate("改首字符", "X" + base[1:])                     # 应几乎不命中
    mid = len(base) // 2
    mutate("改中间", base[:mid] + "X" + base[mid+1:])      # 命中到改动点前
    mutate("尾部追加", base)                               # 前缀不变，应满命中
    #   注: "尾部追加"= 前缀原样 + 后面问题不同，验证"前缀稳定、后缀变"仍命中

    print("\n>>> 看点: 改首字符 → cache_read 崩到~0(前缀从头断);")
    print(">>>       改中间 → cache_read 只剩改动点之前(DeepSeek 按单元缓存,可能取整到单元边界);")
    print(">>>       原样/尾部追加 → cache_read 满(前缀完整)。印证'最长公共前缀匹配'。")


# ============================================================
# C2: persist —— 持久性（短间隔）
# ============================================================
def cmd_persist():
    print("=" * 64)
    print("C2: 缓存持久性（同前缀，间隔 0s / 60s 再调）")
    print("=" * 64)
    base = load_corpus(8000)
    q = "\n\n富兰克林的父亲做什么职业？"

    print("\n[t=0] 第1次(建缓存):")
    a = ask(base + q)
    print(f"   input={a['input']:,} cache_read={a['cache_read']:,}")

    print("[t=0] 第2次(立即, 间隔~0s):")
    b = ask(base + q)
    print(f"   input={b['input']:,} cache_read={b['cache_read']:,}")

    gap = 60
    print(f"\n[等待 {gap}s ...]")
    time.sleep(gap)

    print(f"[t={gap}s] 第3次(间隔{gap}s):")
    c = ask(base + q)
    print(f"   input={c['input']:,} cache_read={c['cache_read']:,}")

    print("\n>>> 看点: 第2、3次 cache_read 都应 >0 = 短间隔内稳定命中。")
    print(">>> ⚠️ 局限: DeepSeek 缓存号称'几小时~几天'，真实过期单次 session 测不了，")
    print(">>>        这里只证短间隔不失效；长期 TTL 是文档声明、未实测。")


# ============================================================
# C3: control —— cache_control 标记有没有用
# ============================================================
def cmd_control():
    print("=" * 64)
    print("C3: cache_control 标记在 DeepSeek 上有没有用（加 vs 不加）")
    print("=" * 64)
    # 两组用不同前缀切片，避免互相 warm 干扰
    base_a = load_corpus(7000)
    base_b = load_corpus(7000)[::-1][:7000]  # 反转一份当独立前缀，防与A组撞缓存
    q1 = "\n\n问题: 上文主题是什么？"
    q2 = "\n\n问题: 上文提到了谁？"

    print("\n--- A) 不加 cache_control（纯前缀）---")
    a1 = ask([{"type": "text", "text": base_a + q1}])
    print(f"   第1次 input={a1['input']:,} cache_read={a1['cache_read']:,} "
          f"cache_creation={a1['cache_creation']:,}")
    a2 = ask([{"type": "text", "text": base_a + q2}])
    print(f"   第2次 input={a2['input']:,} cache_read={a2['cache_read']:,} "
          f"cache_creation={a2['cache_creation']:,}")

    print("\n--- B) 加 cache_control: ephemeral ---")
    def with_cc(q):
        return [
            {"type": "text", "text": base_b, "cache_control": {"type": "ephemeral"}},
            {"type": "text", "text": q},
        ]
    b1 = ask(with_cc(q1))
    print(f"   第1次 input={b1['input']:,} cache_read={b1['cache_read']:,} "
          f"cache_creation={b1['cache_creation']:,}")
    b2 = ask(with_cc(q2))
    print(f"   第2次 input={b2['input']:,} cache_read={b2['cache_read']:,} "
          f"cache_creation={b2['cache_creation']:,}")

    print("\n>>> 看点: 若 A、B 两组第2次 cache_read 都 >0 且 cache_creation 全 0")
    print(">>>       → DeepSeek 自动缓存，cache_control 标记多余(不报错但无影响)。")
    print(">>>       对比 Anthropic: 必须标 cache_control 才缓存 + 写入有 1.25x 溢价。")


# ============================================================
# C1b: prefix_long —— 长前缀改中间，验证"单元级"假设
#   假设: 短前缀只有1个unit(改中间→0)；长前缀切成多个unit,
#         改中间应保住改动点之前的整数个unit → cache_read≈改动位置
# ============================================================
def cmd_prefix_long():
    print("=" * 64)
    print("C1b: 长前缀改中间（验证单元级缓存 vs token级）")
    print("=" * 64)
    base = load_corpus(160000)  # ~40k token，够切出多个 unit
    q = "\n\n用一句话概括上文。"
    print(f"\n前缀 {len(base)} 字符（~{len(base)//4} token）")

    print("\n[warm] 先调一次原始长前缀建立缓存:")
    w = ask(base + q)
    print(f"   input={w['input']:,} cache_read={w['cache_read']:,}")

    print("\n[对照] 在不同位置改 1 个字符，看 cache_read 在哪截断:")
    print(f"   {'改动位置':<10}{'cache_read':>12}{'(占前缀比例)':>14}")
    total = w['input']  # warm 时全价 token 数 ≈ 前缀总 token
    for pct in [0, 25, 50, 75, 95]:
        pos = int(len(base) * pct / 100)
        if pos == 0:
            mutated = "X" + base[1:]
        else:
            mutated = base[:pos] + "X" + base[pos:]
        u = ask(mutated + q)
        ratio = u['cache_read'] / total if total else 0
        print(f"   改{pct:>3}%处   cache_read={u['cache_read']:>10,}{ratio:>12.1%}")

    print("\n>>> 看点: 若 cache_read 随改动位置阶梯式上升(改95%处命中最多),")
    print(">>>       = 长前缀切了多个 unit,命中到改动点前最后一个 unit 边界")
    print(">>>       → 证实'单元级、按检查点取整',解释短前缀为何全有或全无。")


# ============================================================
# C1c: rewrite —— 验证"没命中的部分会被写进缓存"
#   第1次全文(warm,全价写入) → 第2次全文(全命中)
#   → 第3次改50%(命中前半,后半全价+写入) → 第4次同第3次(应~全命中)
#   关键看点: 第4次 cache_read 从第3次的~50% 跳到~97%
#            = 第3次把后半写进了缓存
# ============================================================
def cmd_rewrite():
    print("=" * 64)
    print("C1c: 验证'未命中部分会被写入缓存'（5 步）")
    print("⚠️ 一次性实验! 跑第二遍就被第一遍的缓存污染,看不到跳变。")
    print("=" * 64)
    # 真隔离: 用字符 180000~340000 这段全新语料(prefix/prefix_long 等都没碰过)
    #   头部前缀那招对 DeepSeek 块匹配无效(上轮已证),只有全新内容才干净
    with open(CORPUS_PATH) as f:
        base = f.read()[180000:340000]
    q = "\n\n用一句话概括上文。"
    pos = len(base) // 2
    mutated = base[:pos] + "X" + base[pos:]  # 在 50% 处戳一个字符
    total = len(base) // 4  # 粗略 token 数，仅供算比例
    print(f"\n前缀 {len(base)} 字符（~{total:,} token），改动点=50%\n")

    def step(label, text):
        u = ask(text + q)
        tot_in = u['input'] + u['cache_read']
        hit = u['cache_read'] / tot_in if tot_in else 0
        print(f"  {label:<22} input={u['input']:>7,} cache_read={u['cache_read']:>8,} "
              f"hit={hit:>5.1%}")
        return u

    s1 = step("第1次 全文(warm)", base)
    s2 = step("第2次 全文(原样)", base)
    s3 = step("第3次 改50%", mutated)
    s4 = step("第4次 改50%(同第3次)", mutated)
    s5 = step("第5次 回到原文", base)

    print(f"\n>>> 验证A(miss会写入): 第3次={s3['cache_read']:,} → 第4次={s4['cache_read']:,}")
    jumped = s4['cache_read'] > s3['cache_read'] * 1.5
    print(f"  {'✅ 跳上来了' if jumped else '❌ 没跳'} "
          f"(+{s4['cache_read']-s3['cache_read']:,}) → "
          f"{'第3次把后半写进了缓存' if jumped else '假设存疑'}")

    print(f"\n>>> 验证B(分支并存): 第5次回原文 cache_read={s5['cache_read']:,}")
    coexist = s5['cache_read'] > s4['cache_read'] * 0.8  # 接近全命中
    print(f"  {'✅ 原文仍全命中' if coexist else '❌ 掉回半命中'} → "
          f"{'原文缓存没被 mutated 覆盖,两分支并存(前缀树)' if coexist else 'mutated 覆盖了原文,看原始数'}")
    print("  (不会精确100%: DeepSeek 总留 ~尾部 token 不缓存)")


CMDS = {"hitrate": cmd_hitrate, "prefix": cmd_prefix, "prefix_long": cmd_prefix_long,
        "rewrite": cmd_rewrite, "persist": cmd_persist, "control": cmd_control}

if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] not in CMDS:
        raise SystemExit(f"用法: day3_caching.py <{'|'.join(CMDS)}>")
    cmd = sys.argv[1]
    if cmd != "hitrate" and not DEEPSEEK_KEY:
        raise SystemExit("DEEPSEEK_API_KEY 未设置")
    CMDS[cmd]()
