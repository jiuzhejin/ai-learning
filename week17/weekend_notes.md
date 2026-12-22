# Week 17 收口：Evidence-Grounded AI Code Review MVP

## 本周目标

构建一个可展示的、只读的 Python AI Code Review MVP。重点不是让 LLM 随便看代码，而是让它只基于本地验证过的变更和影响证据输出 finding。

## 最终能力

```text
before / after Python 项目快照
→ AST 识别变更函数和真实 diff 行
→ 收集直接 consumers
→ 收集 CLI / HTTP 外部入口
→ 收集被删除直接依赖的真实契约定义
→ 筛选 reviewable target
→ LLM 受限语义判断
→ 本地验证 finding 坐标与证据
→ JSON 报告与样例评估
```

## 五天成果

| Day | 关键结果 |
|---|---|
| Day 1 | 定义高 precision finding：变更、当前影响证据、trigger、impact、最小修复缺一不可 |
| Day 2 | 用 before/after 快照和 AST 收集 changed symbols、consumers、entry evidence |
| Day 3 | 建立 Prompt 输入协议、严格 JSON 输出与本地证据校验；Case 1-3 验证正例、弃权与历史问题隔离 |
| Day 4 | 为安全 finding 补 guard 契约源码，Case 4 从函数名猜测升级为有证据的越权判断 |
| Day 5 | 四个样例真实 LLM 评估 4/4 通过，README 收口为可演示作品 |

## 真实评估

```text
Case 1：返回契约回归 → correctness finding
Case 2：调用方已处理 → 空 findings
Case 3：语义不变重构 + 历史风险无关 → 空 findings
Case 4：HTTP 入口删除真实鉴权 guard → high security finding

total_cases=4
passed_cases=4
true_positive_cases=2 / 2
true_negative_cases=2 / 2
```

## 面试表达

> 我做的不是一个把 diff 发给模型的 review 工具。它先比较 before/after 快照，用 AST 收集被改函数的当前调用方、外部入口和被删除 guard 的真实契约；模型只能基于这些证据判断。模型输出后，本地还会验证它引用的 diff 行、调用方或 guard 定义是否真实存在。最终用两组应报、两组应弃权的真实模型评估验证了 4/4。

## 关键取舍

- 高 precision 优先于完整召回；
- 找不到 caller 是证据不足，不是安全结论；
- HTTP route 只证明可达，guard 定义才证明权限语义；
- 不做完整调用图、Git 集成、多语言、自动修复或 Web UI；
- 不把模型 JSON 合规、坐标存在误当作业务语义已证明。

## 项目入口

```bash
cd week17
python3 review.py --before <before_dir> --after <after_dir> --output report.json
python3 evaluate_examples.py --output evaluation.json
```

## Week 17 结论

Week 17 已完成一个适合求职展示的 AI Code Review MVP：有明确问题定义、有上下文策略、有防幻觉边界、有真实模型评估，也诚实记录了静态分析和业务语义的已知限制。
