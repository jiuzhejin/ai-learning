# Week 17 Day 2：从变更函数到可证明影响上下文

## 本日目标

不调用 LLM，先解决一个代码审查的基础问题：模型如何知道“本次改动影响了谁”，而不是只根据 diff 猜测。

## 输入模型

第一版不依赖 Git，输入是两个本地 Python 项目快照：

```text
before/
after/
```

本地程序用标准库比较快照，`after/` 作为当前代码事实。

## 上下文收集

第一版只支持：

```text
Python 顶层函数
+
from module import symbol
+
直接 symbol(...) 调用
```

流程：

```text
before / after 函数源码不同
→ changed symbol
→ 在 after 中查找直接 import 调用方
→ 收集调用方完整函数源码与调用行
```

输出采用嵌套结构：

```text
changed symbol
  └── consumers[]
```

而不是两个平级数组。一个调用方可以同时作为多个 changed symbol 的 consumer；第一版允许在不同证据链中重复它，以保持因果关系清楚。

## 外部入口

仅有内部 consumer 不够。无普通 caller 的函数，若有明确外部入口，也可成为 review target：

```text
if __name__ == "__main__" → script / hook entry
@app.get / @router.post 等 → HTTP entry
```

因此：

```text
consumers 非空
或
entry_evidence 非空
→ reviewable=true

两者均空
→ 当前静态证据不足，不独立送审
```

“没有找到静态 caller”不等于函数安全或不可达。

## 样例验证

- Case 1：find_user 的 consumer 是 display_user；
- Case 2：display_user 自身也被修改，但只作为 find_user 的 consumer 上下文，不独立审；
- Case 3：只改 normalize_name，不把无关的历史 display_user 风险送审；
- Case 4：无内部 caller 的 HTTP handler 由路由装饰器成为 review target。

## 结论

Day 2 的价值是把“代码 review 上下文”从整仓文本压缩为：

```text
本次变更函数
+
当前直接消费者
+
可静态证明的外部入口
```

这为 Day 3 的高 precision LLM 审查提供了可验证、低噪声的证据包。
