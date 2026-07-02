# 周9：AI 编辑器深度使用与观察

**一句话：** 周9不急着做自己的编辑器，先把 TRAE CLI（命令行 agent）和 TRAE SOLO（GUI 编辑器）当成研究对象。目标不是写体验评测，而是拆出它们背后的上下文来源、触发方式、工具边界、编辑链路和失败模式。

---

## 本周目标

1. 建立统一观察模板，避免每个产品凭感觉记录。
2. 用同一组任务测试不同 AI 编辑器 / coding agent。
3. 对比 `tab completion`、`chat`、`agent`、`inline edit` 四种交互模式。
4. 观察上下文策略：打开文件、选区、最近编辑、git diff、诊断、索引、终端输出如何被使用。
5. 观察工具边界：能读什么、能改什么、什么时候需要确认、失败后如何恢复。
6. 把周5-8的 RAG / long context / routing / provider lessons 映射到 AI 编辑器架构分析。

---

## 本周不要做什么

这周是研究周，不是开发周。下面三件事一旦犯了，本周产出就会失真。

1. **不要急着做自己的产品。**
   目标是拆别人的架构，不是马上动手写编辑器。看到一个好设计，先记进观察表，不要立刻跳去实现。产品动手留到 Week 10 以后，本周先把"为什么这样设计"想清楚。

2. **不要只凭主观体验下结论。**
   "手感顺""补全很聪明""这个 agent 很强"都不是结论。这类话要么落到具体维度（上下文来源、工具边界、编辑链路、失败模式），要么就不写。eval-first，主观印象只能当线索，不能当判决。

3. **不要跳过证据记录。**
   每个结论后面都要挂得住证据：哪个任务、哪次操作、什么输入、什么输出、diff 长什么样。没有证据的格子就留空，不要猜、不要脑补。宁可少一条结论，也不要写一条查不到出处的结论。

---

## 每日安排

### Day 1：建立观察框架

- 定义观察模板。
- 定义标准测试任务。
- 定义评分维度。
- 明确本周要比较的产品和模式。
- 产出：`observation_template.md`、`test_tasks.md`、`day1_notes.md`。

### Day 2：TRAE CLI 深度观察

- 使用 TRAE CLI 跑完整测试任务。
- 重点观察命令行 agent 的上下文策略、工具边界、长任务推进。
- 记录它如何选择上下文、如何应用修改、如何暴露确认点。
- 产出：`cli_agent_observation.md`。

### Day 3：TRAE SOLO GUI 深度观察

- 使用 TRAE SOLO 跑同一组测试任务。
- 重点观察 tab completion、chat、agent、inline diff。
- 对比 GUI 编辑器和 CLI agent 的差异。
- 产出：`gui_editor_observation.md`。

### Day 4：横向比较和边界测试

- 对比两类产品的上下文策略。
- 对比交互模式。
- 对比工具边界。
- 做额外边界测试：长文件、多文件重构、测试失败修复、模糊需求、错误上下文。
- 产出：`comparison_matrix.md`。

### Weekend：阶段总结

- 总结 AI editor 的核心架构问题。
- 输出架构假设图。
- 为 Week 10 的产品分析和架构研究准备材料。
- 产出：`weekend_notes.md` 和 `architecture_questions.md`。

---

## 本周核心观察维度

围绕六条主轴观察：context、interaction、tools、edits、failure、evaluation。

### 1. Context（上下文来源）

- 当前打开文件
- 选中代码
- 最近编辑
- 工作区文件索引
- `git diff`
- 诊断信息 / lint / test output
- 终端输出
- 用户手动附加的文件或目录
- 语义搜索结果
- GUI 显式上下文注入入口（选区 → 添加到对话 / 评论到对话）

### 2. Interaction（交互模式）

- tab completion
- inline edit
- chat mention file
- agent task
- command palette
- review / commit / diff 场景
- test failure follow-up

### 3. Tools（工具边界）

- 是否能主动读文件
- 是否能搜索代码
- 是否能运行命令
- 是否能改多个文件
- 是否需要用户确认
- 是否能回滚或展示 diff
- 是否能处理失败命令

### 4. Edits（编辑应用）

- 直接写文件
- 生成 patch
- inline diff preview
- one-click apply
- 分块应用
- 冲突处理
- 格式化和测试后的二次修复

### 5. Failure（失败模式）

- 漏读关键文件
- 引用不存在的 API
- 过度修改
- 局部修复破坏全局行为
- 无法收敛
- 上下文过长后丢重点
- 工具调用失败但没有恢复
- 用户意图不清时强行执行

### 6. Evaluation（评估与验证）

- 是否主动运行测试
- 是否利用 lint / typecheck / diagnostics
- 是否展示并复核 diff
- 是否区分“看起来合理”和“实际通过验证”
- 用户如何复核最终结果

---

## 本周最终产出

- `observation_template.md`
- `test_tasks.md`
- `cli_agent_observation.md`
- `gui_editor_observation.md`
- `comparison_matrix.md`
- `architecture_questions.md`
- `weekend_notes.md`

---

## 和阶段二的连接

周5-8留下的核心结论需要迁移到本周：

- RAG 和 long context 不是二选一，AI 编辑器也应该按任务路由上下文策略。
- provider capability 是架构变量，不是接线细节。
- eval-first，不能只凭主观体验判断编辑器好坏。
- 代理指标不能替代终点指标，补全速度、回答流畅度不等于真实修改质量。
- 自动 verdict 需要人工复核，AI editor 的产出也必须看 diff、test 和行为结果。

