# 周9 Day1：AI 编辑器观察框架

**一句话：** 今天先不评价 Cursor、Claude Code、Copilot 谁更好，而是先把观察框架搭起来。否则后面很容易变成“哪个用起来顺手”的主观记录，无法沉淀成架构判断。

---

## 今天要完成什么

1. 创建周9目录和计划。
2. 定义统一观察模板。
3. 定义标准测试任务。
4. 明确本周比较对象。
5. 确定 Day2 的 Cursor 观察前置条件。

已创建文件：

- `README.md`
- `observation_template.md`
- `test_tasks.md`
- `day1_notes.md`

---

## 为什么 Week 9 先做观察框架

AI 编辑器的体验差异很容易被表层因素干扰：

- 回答快不代表上下文选得对。
- 补全顺滑不代表能完成跨文件修改。
- agent 能自动改文件不代表用户控制感好。
- 能跑命令不代表失败恢复能力强。
- 看起来懂项目不代表真的读了关键文件。

所以 Week 9 的判断必须有证据：

- 它读了哪些文件？
- 它引用了哪些上下文？
- 它有没有看 `git diff`？
- 它有没有运行测试？
- 它修改了哪些文件？
- 它是否展示 diff？
- 它失败后如何恢复？

---

## 本周比较对象

1. **TRAE CLI**（命令行 agent）— 当前 session 正在使用，已互动多轮。
2. **TRAE SOLO**（GUI 编辑器）— 已安装在 `/Applications/TRAE SOLO CN.app`。

其它工具状态：

- Cursor — 不允许安装。
- Claude Code CLI — 已安装但被 VPN 拦截。
- OpenAI Codex CLI — 已安装但二进制损坏，无法重装。
- VS Code — 未安装。
- Copilot — 不可用。

因此本周只对比 CLI agent 和 GUI editor 两类，不做三类产品对比。

---

## 本周标准任务

核心任务：

1. Repo onboarding
2. 局部解释
3. 单文件编辑
4. 跨文件一致性修改
5. 测试失败修复
6. 多文件重构
7. Code review

扩展边界任务：

1. 长文件理解
2. 模糊需求澄清
3. 错误上下文干扰
4. 权限和危险命令

这些任务覆盖的是编辑器 AI 的真实架构能力，而不是单纯聊天能力。

---

## 观察维度

### 1. Context

核心问题：

> 它到底拿到了什么上下文？

重点看：

- 当前文件
- 选中代码
- 打开的 tabs
- 最近编辑
- 工作区索引
- 文件搜索 / 语义搜索
- `git diff`
- diagnostics
- test output
- terminal output
- README / docs
- agent instructions

### 2. Interaction

核心问题：

> 用户通过什么触发它，它的行为边界是否清楚？

重点看：

- tab completion
- inline edit
- chat
- agent
- review / diff
- terminal follow-up

### 3. Tools

核心问题：

> 它能调用什么工具，什么时候需要确认？

重点看：

- 读文件
- 搜索文件
- 搜索文本
- 修改文件
- 运行命令
- 读取命令输出
- 应用 patch
- 展示 diff
- 回滚修改

### 4. Edits

核心问题：

> 它如何把模型输出变成真实代码修改？

重点看：

- 直接写文件还是生成 patch
- 是否展示 inline diff
- 是否能分块 apply
- 是否保持最小修改
- 是否自动格式化
- 是否自动跑测试
- 冲突如何处理

### 5. Failure

核心问题：

> 失败时它是否知道自己失败了，能不能恢复？

重点看：

- 漏读关键文件
- 幻觉 API / 文件
- 过度修改
- 修改后测试失败
- 上下文过长后丢重点
- 工具调用失败
- 用户意图不清时强行执行

### 6. Evaluation

核心问题：

> 怎么判断它真的完成任务，而不是看起来完成？

重点看：

- 是否有测试
- 是否有 lint / typecheck
- 是否有 diff review
- 是否有人工复核
- 是否有明确成功标准

---

## 和 Stage 2 的连接

Stage 2 的 RAG / long context 结论可以直接迁移到 AI editor：

- AI editor 不应该只有一种上下文策略。
- 小范围局部修改可以靠当前文件和选区。
- 跨文件重构需要搜索、索引、甚至 repo-level retrieval。
- 大范围理解和多跳综合可能需要 long context 或更强的 context packing。
- 成本和延迟仍然要拆开看，尤其是补全场景和 agent 场景。
- provider capability 会影响产品设计，例如是否支持 server-side tools、function calling、长上下文、prompt caching。

一句话：

> Week 9 不是从零开始看编辑器，而是把 Stage 2 的“按任务路由上下文”迁移到 coding 场景。

---

## Day2 前置准备

Day2 先做 TRAE CLI 实测：

1. 在当前 session 中按 `test_tasks.md` 跑 T1、T2、T3。
2. 把结果记录到 `cli_agent_observation.md`。
3. 观察 TRAE CLI 的工具调用、上下文选择、长任务推进。

Day3 用 TRAE SOLO 跑同一组任务：

1. 打开 `/Applications/TRAE SOLO CN.app`。
2. 用 `test_tasks.md` 同一组任务。
3. 把结果记录到 `gui_editor_observation.md`。

---

## 今天的结论

周9的关键不是“多试几个工具”，而是建立可复用的观察方法。后面每个产品都必须回答同一批问题：它怎么拿上下文、怎么触发、能用什么工具、怎么应用修改、失败如何恢复、如何证明结果正确。

