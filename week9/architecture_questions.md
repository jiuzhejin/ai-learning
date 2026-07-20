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

基于 Week 9 已有实测，先记**可检验的最小假设**。这里只写假设，不当作已证实事实；没有实测的产品不写品牌判断。

- TRAE CLI 可能的架构：
  从可观察行为看，更像**先检索相关文件、再按需组装上下文**的 agent 工具。证据是 T1 的 summary + 最新周采样、T4 的 grep 全局定位、T7 的 git diff / 工作区范围驱动。是否内部还混合使用 long-context packing，Week 9 证据不足。

- TRAE SOLO Code 模块可能的架构：
  从可观察行为看，底层与 TRAE CLI 高度相近：grep/采样式读取、事后 diff、测试修复、code review 能力都接近；产品层额外提供显式上下文注入入口（添加到对话 / 评论到对话）以及 Work / Code / Design 模块分层。是否内部采用与 CLI 相同的上下文打包策略，Week 9 只能说“高度疑似”，不能坐实。

- 补全插件类产品可能的架构：
  与 agent 工具不是一类产品形态。其关键差异可能在局部上下文、低延迟、事前预览与逐步接受，而不是 repo 级任务编排。Week 9 只证伪了“TRAE SOLO 本体不属于这一类”，尚未直接实测这一类产品本身。
