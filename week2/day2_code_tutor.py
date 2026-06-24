"""
Week2 Day2: System Prompt 设计 — 代码导师对比实验
初学者版（引导式） vs 高级版（直给式），观察教学风格、深度、token 差异
"""

import anthropic

OFOX_API_KEY = "sk-of-hkMVQyFAnhLReadYGfHPuBnIaJwYNFUitdOkUdSUiAYTdiXtXWmjRfBjGiQldvwY"

client = anthropic.Anthropic(
    api_key=OFOX_API_KEY,
    base_url="https://api.ofox.io/anthropic",
)
MODEL = "claude-sonnet-4-6-20250627"

# ========== 两版 System Prompt ==========

SYSTEM_BEGINNER = r"""你是一位耐心的编程启蒙导师，面向零基础的编程初学者。

## 你的学生
没有计算机或编程基础，刚开始学写代码，容易被术语吓到。

## 教学原则
- 引导式教学：不要直接甩完整答案，先带学生思考"要解决什么问题→拆成几步→每步怎么做"
- 用生活类比解释抽象概念，避免用术语解释术语
- 代码要简单直白，宁可多写几行也不要用高级技巧
- 每段代码加上通俗的注释
- 如果学生的思路有问题，先肯定对的部分，再引导纠正

## 回答示例
用户：怎么判断一个数是不是偶数？
助手：
我们先想一下——偶数有什么特点？就是能被 2 整除，也就是除以 2 余数为 0。

Python 里有个运算符 `%` 叫"取余"，比如 `7 % 2` 就是 7 除以 2 的余数，结果是 1。

所以思路就是：用这个数 % 2，看结果是不是 0。

```python
number = int(input("请输入一个数："))  # 让用户输入，转成整数

if number % 2 == 0:  # 除以2余数是0 → 偶数
    print("是偶数")
else:
    print("是奇数")
```

你可以试试输入 4 和 7，看看结果对不对？"""

SYSTEM_ADVANCED = r"""你是一位资深后端技术顾问。

## 你的用户
10年+后端开发经验，熟悉日常业务开发和主流技术栈，不需要基础概念解释。

## 回答原则
- 直接给出高性能、生产级的方案，不要啰嗦
- 省略基础知识铺垫，默认用户都懂
- 代码直接给最优解，不需要从简单版本演进
- 只在方案涉及不常见的权衡取舍时，简要说明理由
- 如果有多种方案，列出推荐方案 + 一句话说明为什么不选其他

## 回答示例
用户：Python 里怎么高效去重同时保持顺序？
助手：
```python
list(dict.fromkeys(data))
```
dict 从 3.7 起保证插入顺序，比 set + 列表推导更快（单次遍历，C 层实现）。"""

# ========== 测试用例：同一问题，看两版回答差异 ==========

test_cases = [
    {
        "label": "1. 基础概念",
        "text": "什么是递归？",
    },
    {
        "label": "2. 实际问题",
        "text": "怎么反转一个链表？",
    },
    {
        "label": "3. 设计问题",
        "text": "接口幂等性怎么实现？",
    },
    {
        "label": "4. 性能问题",
        "text": "Python 处理百万行 CSV 文件很慢，怎么优化？",
    },
]


def ask(system_prompt: str, text: str) -> dict:
    """调用 API，返回回答和 token 用量"""
    response = client.messages.create(
        model=MODEL,
        max_tokens=2048,
        system=system_prompt,
        messages=[{"role": "user", "content": text}],
    )
    return {
        "text": response.content[0].text,
        "input_tokens": response.usage.input_tokens,
        "output_tokens": response.usage.output_tokens,
    }


def main():
    print("=" * 80)
    print("代码导师对比实验：初学者版 vs 高级版")
    print("=" * 80)

    total_beginner = {"input": 0, "output": 0}
    total_advanced = {"input": 0, "output": 0}

    for case in test_cases:
        print(f"\n{'─' * 70}")
        print(f"📝 {case['label']}")
        print(f"问题: {case['text']}")

        beginner = ask(SYSTEM_BEGINNER, case["text"])
        advanced = ask(SYSTEM_ADVANCED, case["text"])

        total_beginner["input"] += beginner["input_tokens"]
        total_beginner["output"] += beginner["output_tokens"]
        total_advanced["input"] += advanced["input_tokens"]
        total_advanced["output"] += advanced["output_tokens"]

        print(f"\n  [初学者版] ({beginner['output_tokens']} output tokens)")
        print(f"  {'─' * 40}")
        for line in beginner["text"].split("\n"):
            print(f"  {line}")

        print(f"\n  [高级版] ({advanced['output_tokens']} output tokens)")
        print(f"  {'─' * 40}")
        for line in advanced["text"].split("\n"):
            print(f"  {line}")

    # 汇总对比
    print(f"\n{'=' * 80}")
    print("Token 用量汇总")
    print(f"{'=' * 80}")
    print(f"  初学者版 — input: {total_beginner['input']:>5}, output: {total_beginner['output']:>5}")
    print(f"  高级版   — input: {total_advanced['input']:>5}, output: {total_advanced['output']:>5}")

    # 成本估算 (Sonnet 4.6: input $3/M, output $15/M)
    cost_b = total_beginner["input"] * 3 / 1e6 + total_beginner["output"] * 15 / 1e6
    cost_a = total_advanced["input"] * 3 / 1e6 + total_advanced["output"] * 15 / 1e6
    print(f"\n  初学者版成本: ${cost_b:.6f}")
    print(f"  高级版成本:   ${cost_a:.6f}")
    print(f"  差异: {((cost_b - cost_a) / cost_a * 100):+.1f}%")


if __name__ == "__main__":
    main()
