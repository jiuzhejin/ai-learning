# 周9 架构问题清单

这些问题用于把产品观察转成 Week 10 的架构研究，不用于当天立刻下结论。

---

## Context Assembly

- AI 编辑器如何决定当前任务需要哪些文件？
- 当前文件、选区、打开 tabs、最近编辑、git diff 的优先级是什么？
- 它更像 long context packing，还是 retrieval-first？
- 它是否会显式暴露“我用了哪些上下文”？
- 它是否允许用户修正上下文选择？

---

## Interaction Modes

- tab completion、chat、agent 是否共享同一个上下文系统？
- inline edit 和 agent edit 的安全边界是否不同？
- 用户什么时候应该选择 chat，什么时候应该选择 agent？
- 产品是否清楚告诉用户当前模式能做什么、不能做什么？

---

## Tool Calling

- 工具是专用工具优先，还是通用 shell 优先？
- 文件读取、搜索、编辑、命令执行是否有不同权限边界？
- 工具失败后模型如何恢复？
- 工具调用过程是否可审查？

---

## Edit Application

- 模型输出如何变成代码修改？
- 是直接写文件，还是生成 patch / diff？
- 是否支持部分接受和拒绝？
- 多文件修改如何保证一致性？
- 如何避免过度修改？

---

## Evaluation

- 产品如何知道修改是对的？
- 是否主动运行测试？
- 是否能利用 lint / typecheck / diagnostics？
- 是否能区分“看起来合理”和“实际通过验证”？
- 用户如何复核结果？

---

## Safety and Control

- 危险命令如何确认？
- 大范围文件修改如何确认？
- 是否支持回滚？
- 是否明确区分建议、计划、执行？
- 用户中途打断后状态如何处理？

---

## Product Architecture Hypotheses

待 Week 9 实测后填写：

- Cursor 可能的架构：
- Claude Code / TRAE CLI 可能的架构：
- Copilot / Alt 可能的架构：

