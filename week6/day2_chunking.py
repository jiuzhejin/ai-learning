"""
周6 Day2 实验1: 文档分块策略对比

三种策略:
1. Fixed — 固定字符数硬切 (Day1 用的方式)
2. Paragraph — 按 \n\n 自然段落切
3. Recursive — 先按大分隔符切，太大再递归用小分隔符

对比维度:
- chunk 数量、大小分布 (min/max/avg/std)
- 边界质量: 随机抽样看 chunk 开头结尾是否在句子中间断开
- 检索质量: 同 10 个问题, top-3 chunk 的相关性

测试材料: War and Peace 50k 切片 (~195KB)
预估成本: ~$0.01 (3 种策略 × embedding)
"""
import numpy as np
from openai import OpenAI
import os
import time
import json
import hashlib

OFOX_API_KEY = os.environ.get("OFOX_API_KEY", "")
client = OpenAI(api_key=OFOX_API_KEY, base_url="https://api.ofox.io/v1")
MODEL = "text-embedding-3-small"

WEEK5_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "week5")
BOOK_PATH = os.path.join(WEEK5_DIR, "book_50k.txt")

# Day1 的 10 个问题 (覆盖简单/中等/难/边界)
QUESTIONS = [
    "What is Anna Pavlovna's opinion about Napoleon?",
    "Who is Prince Vasili and what does he want?",
    "How does Pierre behave at the soirée that shocks the guests?",
    "What is the relationship between Princess Marya and her father?",
    "Describe the scene where the old Count Bezukhov is dying",
    "How does Tolstoy portray high society's hypocrisy?",
    "Which character struggles with finding meaning in life?",
    "What motivates Prince Andrei to join the army?",
    "What happens at the Battle of Borodino?",
    "Napoleon",
]


# ============================================================
# 三种分块策略
# ============================================================

def chunk_fixed(text, size=500, overlap=100):
    """策略1: 固定大小 — 不管内容，按字符数硬切

    优点: 简单, chunk 大小均匀
    缺点: 可能从句子/段落中间切断
    """
    chunks = []
    start = 0
    while start < len(text):
        end = start + size
        chunks.append(text[start:end])
        start = end - overlap
    return chunks


def chunk_paragraph(text, max_size=1000, min_size=100):
    """策略2: 段落级 — 按 \\n\\n 切, 太短的合并, 太长的强制切

    优点: 尊重文本自然边界
    缺点: chunk 大小不均匀, 有些段落特别长/短
    """
    paragraphs = text.split("\n\n")
    chunks = []
    current = ""

    for para in paragraphs:
        para = para.strip()
        if not para:
            continue

        # 当前 chunk + 新段落 超过上限 → 存当前, 开新 chunk
        if current and len(current) + len(para) + 2 > max_size:
            if len(current) >= min_size:
                chunks.append(current)
            else:
                # 太短, 强制和下一段合并
                current += "\n\n" + para
                continue
            current = para
        else:
            current = current + "\n\n" + para if current else para

    # 最后一个 chunk
    if current:
        # 太短就合并到上一个
        if len(current) < min_size and chunks:
            chunks[-1] += "\n\n" + current
        else:
            chunks.append(current)

    # 超长段落强制切分
    final = []
    for chunk in chunks:
        if len(chunk) > max_size * 1.5:
            # 按句号切
            sentences = chunk.replace(". ", ".\n").split("\n")
            sub = ""
            for s in sentences:
                if len(sub) + len(s) > max_size:
                    if sub:
                        final.append(sub)
                    sub = s
                else:
                    sub = sub + " " + s if sub else s
            if sub:
                final.append(sub)
        else:
            final.append(chunk)

    return final


def chunk_recursive(text, max_size=500, separators=None):
    """策略3: 递归切分 — 先用大分隔符, 切不动再用小分隔符

    分隔符优先级: 章节标题 > 双换行 > 单换行 > 句号 > 硬切
    优点: 尽可能保持语义完整, 只在必要时用更细的分隔符
    缺点: 实现复杂
    """
    if separators is None:
        separators = [
            "\nCHAPTER ",    # 章节边界 (最优)
            "\n\n",          # 段落边界
            "\n",            # 行边界
            ". ",            # 句子边界
            " ",             # 词边界 (最后手段)
        ]

    if len(text) <= max_size:
        return [text]

    # 找当前层级能用的分隔符
    for i, sep in enumerate(separators):
        parts = text.split(sep)
        if len(parts) <= 1:
            continue  # 这个分隔符切不动, 试下一个

        # 用这个分隔符切, 合并小块
        chunks = []
        current = ""
        for part in parts:
            candidate = current + sep + part if current else part
            if len(candidate) > max_size:
                if current:
                    chunks.append(current)
                # 这一块本身就超大, 递归用更细的分隔符
                if len(part) > max_size:
                    sub_chunks = chunk_recursive(part, max_size, separators[i+1:])
                    chunks.extend(sub_chunks)
                    current = ""
                else:
                    current = part
            else:
                current = candidate
        if current:
            chunks.append(current)

        return chunks

    # 所有分隔符都切不动, 硬切
    return chunk_fixed(text, max_size, overlap=0)


# ============================================================
# Embedding + 检索 (复用 Day1 逻辑)
# ============================================================

CACHE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".cache")

def get_cache_path(chunks, model):
    """基于 chunk 内容生成缓存文件名"""
    content_hash = hashlib.md5("".join(chunks).encode()).hexdigest()[:12]
    return os.path.join(CACHE_DIR, f"emb_{model}_{content_hash}_{len(chunks)}.npy")

def embed_texts(texts, model=MODEL, batch_size=100, use_cache=True):
    """批量 embedding, 支持本地缓存"""
    if use_cache:
        os.makedirs(CACHE_DIR, exist_ok=True)
        cache_path = get_cache_path(texts, model)
        if os.path.exists(cache_path):
            print(f"  ✓ 命中缓存: {os.path.basename(cache_path)}")
            return np.load(cache_path)

    all_embeddings = []
    for i in range(0, len(texts), batch_size):
        batch = texts[i:i + batch_size]
        resp = client.embeddings.create(model=model, input=batch)
        all_embeddings.extend([d.embedding for d in resp.data])

    result = np.array(all_embeddings)

    if use_cache:
        np.save(cache_path, result)
        print(f"  ✓ 已缓存: {os.path.basename(cache_path)}")

    return result


def search(query_vec, chunk_vecs, chunks, top_k=3):
    """余弦相似度检索"""
    sims = chunk_vecs @ query_vec / (
        np.linalg.norm(chunk_vecs, axis=1) * np.linalg.norm(query_vec)
    )
    top_idx = np.argsort(sims)[::-1][:top_k]
    return [(int(i), float(sims[i]), chunks[i]) for i in top_idx]


# ============================================================
# 分析函数
# ============================================================

def analyze_chunks(name, chunks):
    """分析 chunk 分布"""
    sizes = [len(c) for c in chunks]
    print(f"\n{'=' * 60}")
    print(f"策略: {name}")
    print(f"{'=' * 60}")
    print(f"  chunk 数量: {len(chunks)}")
    print(f"  大小分布: min={min(sizes)}, max={max(sizes)}, "
          f"avg={np.mean(sizes):.0f}, std={np.std(sizes):.0f}")

    # 大小直方图 (文本版)
    bins = sorted(set([0, 100, 200, 500, 800, 1000, 2000, max(sizes) + 1]))
    hist, _ = np.histogram(sizes, bins=bins)
    print(f"  大小分布直方图:")
    for i in range(len(hist)):
        bar = "█" * min(hist[i], 80)  # 最多80个块避免刷屏
        if hist[i] > 0:
            print(f"    {bins[i]:>5}-{bins[i+1]:>5}: {hist[i]:>3} {bar}")

    # 边界质量: 抽样 5 个 chunk, 看开头结尾
    print(f"\n  边界质量抽样 (看 chunk 是否在句子中间断开):")
    sample_idx = np.linspace(0, len(chunks) - 1, 5, dtype=int)
    for idx in sample_idx:
        chunk = chunks[idx]
        start = chunk[:60].replace("\n", "\\n")
        end = chunk[-60:].replace("\n", "\\n")
        # 简单检测: 开头是否是小写字母 (说明从句子中间切断)
        starts_mid_sentence = chunk[0].islower() if chunk else False
        # 结尾是否不是句号/换行 (说明在句子中间断开)
        ends_mid_sentence = chunk.rstrip()[-1] not in ".!?\n" if chunk.rstrip() else False
        flag = ""
        if starts_mid_sentence:
            flag += " ⚠️开头断句"
        if ends_mid_sentence:
            flag += " ⚠️结尾断句"
        print(f"    chunk[{idx}] ({len(chunk)}字符){flag}")
        print(f"      开头: \"{start}...\"")
        print(f"      结尾: \"...{end}\"")

    return sizes


def compare_retrieval(strategies, questions):
    """对比三种策略的检索结果"""
    print(f"\n{'=' * 60}")
    print(f"检索对比: 同 {len(questions)} 个问题, top-3")
    print(f"{'=' * 60}")

    # Embed queries (一次就够)
    print(f"\n  Embedding queries...")
    q_vecs = embed_texts(questions, use_cache=False)

    # 每种策略: embed chunks + 检索
    all_results = {}
    for name, chunks in strategies.items():
        print(f"\n  Embedding {name} ({len(chunks)} chunks)...")
        t0 = time.time()
        c_vecs = embed_texts(chunks)
        t1 = time.time()
        print(f"  耗时: {t1 - t0:.1f}s")

        results = []
        for qi, q in enumerate(questions):
            hits = search(q_vecs[qi], c_vecs, chunks, top_k=3)
            results.append(hits)
        all_results[name] = results

    # 逐题对比
    for qi, q in enumerate(questions):
        print(f"\n  Q{qi+1}: \"{q}\"")
        for name in strategies:
            hits = all_results[name][qi]
            top1_sim = hits[0][1]
            top1_preview = hits[0][2][:80].replace("\n", " ")
            print(f"    {name:>12}: sim={top1_sim:.4f}  \"{top1_preview}...\"")


def main():
    # 读取文本
    with open(BOOK_PATH) as f:
        text = f.read()
    print(f"文本大小: {len(text)} 字符 ({len(text) / 1000:.0f}K)")

    # === 三种切分 ===
    fixed = chunk_fixed(text, size=500, overlap=100)
    paragraph = chunk_paragraph(text, max_size=1000, min_size=100)
    recursive = chunk_recursive(text, max_size=500)

    # === 分析分布 ===
    analyze_chunks("Fixed (500字符, 100 overlap)", fixed)
    analyze_chunks("Paragraph (max=1000, min=100)", paragraph)
    analyze_chunks("Recursive (max=500)", recursive)

    # === 检索对比 ===
    strategies = {
        "Fixed": fixed,
        "Paragraph": paragraph,
        "Recursive": recursive,
    }
    compare_retrieval(strategies, QUESTIONS)

    print(f"\n{'=' * 60}")
    print("思考题:")
    print("  1. 哪种策略的 chunk 大小最均匀? 均匀一定好吗?")
    print("  2. 边界断句对检索有什么影响? 什么时候影响大?")
    print("  3. 三种策略的 top-1 相似度差异大吗? 为什么?")
    print("  4. 如果文档是代码而不是小说, 分隔符该怎么改?")
    print(f"{'=' * 60}")


if __name__ == "__main__":
    main()
