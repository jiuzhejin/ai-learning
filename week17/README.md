# Week 17：Evidence-Grounded AI Code Review MVP

## 目标

构建一个只读的 Python 代码审查 CLI。它比较两个本地项目快照，不依赖 Git；只输出能证明当前影响链的高置信度 finding。

```text
before/ + after/
  → 本地生成 diff
  → 收集改动函数与 after 快照中的直接调用方
  → LLM 审查
  → 本地校验证据位置
  → JSON finding 报告
```

## MVP 边界

- 输入是两个本地 Python 项目快照目录；
- 使用标准库生成 diff；
- 只查找 after 快照中可静态识别的直接调用方；
- 只报告 correctness、security、regression 三类问题；
- 不自动修改代码；
- 不依赖 Git、多语言调用图或完整静态分析。

## 快速开始

审查两个本地 Python 项目快照：

```bash
cd week17

python3 review.py \
  --before examples/case_01_none_regression/before \
  --after examples/case_01_none_regression/after \
  --output /tmp/week17_case_01_report.json
```

报告是 JSON，包含已接受的 findings、被本地拒绝的 findings 和请求/模型/usage 元信息。

运行四组真实模型评估：

```bash
python3 evaluate_examples.py \
  --temperature 0 \
  --output /tmp/week17_evaluation.json
```

一次 Day 5 参考运行结果：

```text
total_cases=4
passed_cases=4
positive_cases=2，true_positive_cases=2
negative_cases=2，true_negative_cases=2
```

其中 Case 1 评估“是否发现正确的 correctness 回归”，不要求模型每次精确给出同一个 severity；Case 4 则要求 `high security`，因为它同时具备外部入口和 guard 契约证据。

审查默认显式传入 `temperature=0` 以减少结构化审查任务的随机性；这不能替代多次评估，单次 4/4 仍不是稳定性或通用能力证明。

## 审查准则

正式 finding 必须：

1. 与本次变更有直接因果关系；
2. 有当前消费者、入口契约或副作用链证据；
3. 有具体触发条件和可观察后果；
4. 有最小、可行动的修复方向；
5. severity 与实际影响和可达性一致。

缺少证据时，宁可不报。

静态扫描没有找到 consumer 只表示当前证据不足，不表示函数不可达或安全。finding 的变更位置必须命中真实 diff 行；同一变更根因只报一条，并在同一 finding 中列出多个影响消费者。

没有普通调用方的函数，只有在存在明确外部入口证据时才可独立审查；第一版支持 `if __name__ == "__main__"` 和常见 HTTP 路由装饰器。

安全类 high finding 还必须同时引用：

```text
外部 entry evidence
+
被删除依赖的真实定义 / 契约证据
```

例如删除 HTTP handler 内的 `require_admin()` 时，审查上下文必须包含 `require_admin()` 在 before 快照中的真实实现，不能只根据函数名猜测鉴权语义。

## 示例目录

- `examples/case_01_none_regression`：真实回归，应报告；
- `examples/case_02_none_handled`：调用方已处理新返回值，不应报告；
- `examples/case_03_legacy_issue`：旧问题未由本次改动引入，不应报告。
- `examples/case_04_http_entry`：无内部调用方但有 HTTP 路由入口，应作为审查目标。

## 架构与面试表达

这不是“把 diff 发给 LLM”的代码审查器。它的核心链路是：

```text
before / after 项目快照
  → AST 找变更函数与真实 diff 行
  → 收集直接 consumers / 外部入口 / 被删除依赖契约
  → 只把有可达证据的 target 发给 LLM
  → 严格 JSON finding
  → 本地校验变更位置和影响证据
```

面试中可以说明以下取舍：

- 高 precision 优先于覆盖所有潜在问题；
- 静态扫描未找到 caller 代表证据不足，不代表函数安全；
- 模型负责语义判断，本地程序负责上下文选择、坐标真实性和结果准入；
- 外部入口证明可达，guard 定义证明业务契约，两者缺一不可；
- 不做自动修复，先保证 finding 可解释、可验证。

## 已知边界

- 仅支持 Python 顶层函数；
- 仅识别 `from module import symbol` 后的直接 `symbol(...)` 调用；
- 不支持完整调用图、类方法、动态导入、反射和跨仓库依赖；
- 只收集“before 有、after 删除”的直接 import 依赖定义；
- provider 回包的实际模型可能不同于本地请求模型，报告会分别记录；
- JSON / 坐标校验不能替代对业务语义的人工复核。
