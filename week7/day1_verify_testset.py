"""验证测试集：检查 source_lines 是否包含答案相关内容"""

import json

def load_text(path):
    with open(path) as f:
        return f.readlines()

def load_testset(path):
    with open(path) as f:
        return json.load(f)

def verify():
    lines = load_text("franklin_auto_clean.txt")
    testset = load_testset("test_set.json")

    questions = testset["questions"]
    passed = 0
    failed = 0
    skipped = 0

    for q in questions:
        qid = q["id"]
        source_lines = q["source_lines"]

        # unanswerable 题没有 source_lines，跳过
        if not source_lines:
            skipped += 1
            print(f"  {qid} [SKIP] unanswerable - no source lines")
            continue

        # 读取 source_lines 对应的文本（前后各扩展2行提供上下文）
        min_line = min(source_lines) - 1  # 转为 0-indexed
        max_line = max(source_lines) - 1
        start = max(0, min_line - 2)
        end = min(len(lines), max_line + 3)
        context = "".join(lines[start:end])

        # 显示供人工检查
        print(f"\n{'='*60}")
        print(f"  {qid} | {q['type']} | {q['difficulty']}")
        print(f"  Q: {q['question']}")
        print(f"  A: {q['answer']}")
        print(f"  Lines: {source_lines}")
        print(f"  ---context---")
        for i in range(start, end):
            marker = ">>>" if (i + 1) in source_lines else "   "
            print(f"  {marker} {i+1}: {lines[i].rstrip()}")

        passed += 1

    print(f"\n{'='*60}")
    print(f"总计: {len(questions)} 题")
    print(f"  有来源: {passed} (需人工抽检)")
    print(f"  无来源: {skipped} (unanswerable)")

if __name__ == "__main__":
    verify()
