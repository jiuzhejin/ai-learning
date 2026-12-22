# Week 17 Day 1：代码审查 MVP 的证据契约

## 产品问题

第一版不是“让 LLM 看 diff 并提出建议”，而是：

> 对本次变更发现高置信度、可行动、具有当前真实影响链的问题。

## 输入设计

不依赖 Git。审查器接收两个本地 Python 项目快照：

```text
before/
after/
```

本地代码比较两个目录，生成 diff；`after/` 是当前代码事实和调用方搜索范围。

使用目录而不是单文件，是因为 finding 需要当前调用方证据。一个函数在文件 A 中改变，调用方可能位于文件 B 中；只给单文件无法证明真实影响。

## 第一版范围

```text
语言：Python
输入：before/ + after/ 目录快照
变更：difflib 生成 unified diff
上下文：变更函数 + after/ 中可静态识别的直接调用方
输出：结构化 JSON + 可读 Markdown
行为：只读，不修改代码
```

不做 Git、多语言、完整调用图、动态反射分析、自动修复和 Web UI。

## finding 准入门槛

每条正式 finding 必须包含：

```text
本次变更
→ 当前调用方 / 消费者 / 外部契约 / 副作用链
→ 具体触发条件
→ 可观察后果
→ 最小修复方向
```

其中，接口或行为变更优先要求当前调用方证据；入口点、hook 或安全副作用可使用明确入口契约或副作用链作为替代证据。

没有可达影响链的“未来可能有问题”不作为正式 finding。

没有普通调用方的变更函数，若存在明确的外部入口注册，也可作为 review target。第一版仅静态识别 `if __name__ == "__main__"` 和常见 HTTP 路由装饰器；不能证明入口时不擅自推断。

## 输出契约草案

```json
{
  "severity": "high | medium | low",
  "category": "correctness | security | regression",
  "title": "一句话标题",
  "changed_location": {"file": "relative.py", "line": 1},
  "impact_evidence": [
    {"file": "relative.py", "line": 1, "reason": "当前消费者证据"}
  ],
  "trigger": "具体输入或状态",
  "impact": "可观察后果",
  "suggestion": "最小修复方向"
}
```

本地代码至少校验文件、行号和 changed location 的真实性；LLM 负责语义判断，但不能虚构坐标或调用方。

更严格的规则：`changed_location` 必须命中函数内真正的 before / after diff 行，不能只落在函数范围内；静态扫描未找到 consumer 代表证据不足，不代表函数安全或不可达。同一变更根因只允许一个 finding，多个消费者作为同一 finding 的 `impact_evidence`。

## 评估样例

Day 1 创建三组项目快照：

1. `case_01_none_regression`：函数返回约定改变，当前调用方直接解引用，应报告；
2. `case_02_none_handled`：调用方已处理 `None`，不应报告；
3. `case_03_legacy_issue`：风险在变更前已存在，且本次只改无关代码，不应报告。

这三组样例先固定“什么算 finding、什么不算”，后续实现和 Prompt 都以它们为最小评价尺子。
