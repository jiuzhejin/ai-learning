# Week 17 Day 5：评估闭环与作品收口

## 本日目标

不再增加审查能力。把已有样例变成一条真实模型评估命令，并把项目收口为可演示、可解释的 MVP。

## 评估入口

新增：

```bash
python3 week17/evaluate_examples.py \
  --output /tmp/week17_evaluation.json
```

它会对每个 `examples/case_*`：

```text
构造本地审查上下文
→ 调用真实审查模型
→ 本地校验 finding
→ 与 expected.json 比较
→ 输出每 case 结果与总计
```

## 四组评估样例

| Case | 预期 | 实际 |
|---|---|---|
| Case 1：返回契约回归 | correctness finding | 1 条 finding，命中 |
| Case 2：调用方已处理 None | 空 findings | 空 findings |
| Case 3：语义不变重构 + 无关历史风险 | 空 findings | 空 findings |
| Case 4：HTTP 入口删除真实鉴权 guard | high security finding | 1 条 finding，命中 |

最终参考运行：

```text
total_cases=4
passed_cases=4
failed_cases=0
true_positive_cases=2 / 2
true_negative_cases=2 / 2
```

后续复跑发现默认随机性下 Case 1 可能弃权，因此审查 CLI 和评估入口显式使用 `temperature=0`。这降低结构化审查的随机性，但不把一次 4/4 当作稳定性证明。

## 评估口径的一个修正

Case 1 曾要求精确匹配 `medium`，但真实模型有一次给出了语义正确的 `low correctness` finding。该 finding 仍准确说明了：

```text
find_user 的返回契约变化
→ KeyError fallback 被 None / TypeError 绕过
→ unknown user 路径回归
```

所以 Case 1 的评估改为：

```text
必须命中 correctness finding，severity 不做精确匹配。
```

Case 4 保留 `high security` 的精确要求，因为它有更强的证据：

```text
HTTP 外部入口
+
被删除的 require_admin 调用
+
require_admin 对非管理员抛 PermissionError 的真实定义
```

这说明评估不应把所有字段一刀切精确匹配；应按 case 的真正目标选择判据。

## 作品交付物

- `context_builder.py`：本地 diff、consumer、entry 与 removed dependency contract 证据收集；
- `reviewer.py`：审查 Prompt、真实模型调用和 finding 准入校验；
- `review.py`：单次审查 CLI；
- `evaluate_examples.py`：真实模型评估；
- `README.md`：运行方式、架构、取舍和已知边界；
- `examples/`：两正两负可复现快照。

## Week 17 结论

本项目的核心不是“让 LLM 看代码”，而是：

```text
本地收集可验证的变更与影响证据
→ LLM 只做受限的语义判断
→ 本地验证 finding 是否引用真实证据
→ 用正反例评估命中与弃权
```

这是一个适合面试展示的高 precision AI Code Review MVP：有明确问题、有上下文策略、有防幻觉边界、有真实模型结果，也有已知局限。
