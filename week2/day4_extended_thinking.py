# Day4 实验1: Extended Thinking 深度对比
# Day1 测了 adaptive + 简单逻辑题，今天用真正难的任务测 enabled + budget_tokens
# 变量: off / adaptive / enabled(budget=1024) / enabled(budget=8192)
# 观察: 答案质量、thinking 内容、token 消耗、耗时

import anthropic
import time

OFOX_API_KEY = "sk-of-hkMVQyFAnhLReadYGfHPuBnIaJwYNFUitdOkUdSUiAYTdiXtXWmjRfBjGiQldvwY"
client = anthropic.Anthropic(api_key=OFOX_API_KEY, base_url="https://api.ofox.io/anthropic")
MODEL = "claude-sonnet-4-6-20250627"

# ========== 测试任务（比 Day1 的逻辑题难得多）==========

# 任务 A: 找 subtle bug — 需要模拟执行才能发现
# Bug: 只检查了父子关系，没检查全局约束（如左子树的右孩子可能大于根节点）
CODE_BUG = """以下 Python 函数用于检查二叉树是否是有效的 BST。代码有一个 subtle bug，请找出来。

```python
class TreeNode:
    def __init__(self, val=0, left=None, right=None):
        self.val = val
        self.left = left
        self.right = right

def is_valid_bst(root):
    if root is None:
        return True
    if root.left and root.left.val >= root.val:
        return False
    if root.right and root.right.val <= root.val:
        return False
    return is_valid_bst(root.left) and is_valid_bst(root.right)
```

要求：1) 指出 bug 2) 给出会返回错误结果的测试用例 3) 给出修复代码"""

# 任务 B: 多约束冲突 — 没有标准答案，看推理深度和权衡质量
ARCH_DECISION = """你是技术负责人，需要为实时聊天系统做技术选型，约束如下：

1. 消息必须持久化，支持离线消息和历史搜索
2. P99 延迟 < 100ms，支持 10万并发连接
3. 团队只有 Go 和 Python 经验
4. 前 6 个月只有 2 台 8核32G 服务器
5. MVP 需 6 周内上线
6. 半年后要支持万人群聊和端到端加密

给出选型（消息队列、存储、协议、语言），并明确说明做了哪些取舍。控制在 300 字以内。"""

# 任务 C: 约瑟夫环 — 需要精确模拟每一步，容易算错
# 正确答案: 9 号（淘汰顺序: 2,4,6,8,10,12,3,7,11,5,1）
JOSEPHUS = """12 个人围成一圈，编号 1-12。从 1 号开始报数，报到 2 的人淘汰。
淘汰后从下一个人继续报数。重复直到剩最后一个人。

请写出完整的淘汰顺序，并给出最终存活者的编号。

格式：
淘汰顺序: 2, 4, 6, ...
存活者: X 号"""

TASKS = [
    ("代码Bug分析", CODE_BUG, "只检查"),  # 关键词匹配：要识别出"只检查了相邻/父子"
    ("架构决策", ARCH_DECISION, None),     # 无标准答案，人工评估推理深度
    ("约瑟夫环", JOSEPHUS, "9"),           # 正确答案 9 号
]

# ========== 实验配置 ==========
CONFIGS = [
    {"name": "A: 关闭 thinking", "thinking": None, "max_tokens": 4096},
    {"name": "B: adaptive thinking", "thinking": {"type": "adaptive"}, "max_tokens": 16000},
    {"name": "C: enabled + budget 1024", "thinking": {"type": "enabled", "budget_tokens": 1024}, "max_tokens": 16000},
    {"name": "D: enabled + budget 8192", "thinking": {"type": "enabled", "budget_tokens": 8192}, "max_tokens": 16000},
]

# ========== 跑实验 ==========
for config in CONFIGS:
    print("=" * 70)
    print(f"配置: {config['name']}")
    print("=" * 70)

    for task_name, task_prompt, expected_keyword in TASKS:
        kwargs = {
            "model": MODEL,
            "max_tokens": config["max_tokens"],
            "messages": [{"role": "user", "content": task_prompt}],
        }
        if config["thinking"]:
            kwargs["thinking"] = config["thinking"]

        start = time.time()
        try:
            resp = client.messages.create(**kwargs)
            elapsed = time.time() - start

            thinking_text = ""
            answer_text = ""
            for block in resp.content:
                if block.type == "thinking":
                    thinking_text = block.thinking
                elif block.type == "text":
                    answer_text = block.text

            # 质量快速判断
            if expected_keyword:
                quality = "✅" if expected_keyword in answer_text else "❓"
            else:
                quality = "📝 人工评估"

            print(f"\n  {quality} {task_name}")
            print(f"     回答(前300字): {answer_text[:300]}")
            if thinking_text:
                print(f"     思考(前200字): {thinking_text[:200]}")
                print(f"     思考总长: {len(thinking_text)} 字符")
            print(f"     ⏱ {elapsed:.2f}s | usage: {resp.usage}")

        except Exception as e:
            print(f"\n  ⚠️ {task_name}: {e}")

    print()

# ========== 你要观察的 ==========
# 1. 代码Bug: 关闭thinking能找到bug吗？开了之后分析更深吗？
# 2. 架构决策: thinking内容里有没有"列约束→发现冲突→做取舍"的推理链？
# 3. 约瑟夫环: 哪个配置能算对9号？thinking里有没有逐步模拟？
# 4. budget=1024 vs 8192: 质量差多少？大budget会不会"过度思考"？
# 5. adaptive 时模型自己用了多少 thinking？和 enabled 定额比如何？
# 6. thinking tokens 占 output tokens 的比例是多少？
