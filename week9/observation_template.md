# 周9 AI 编辑器观察模板

这个模板用于记录 TRAE CLI（命令行 agent）/ TRAE SOLO（GUI 编辑器）/ 其他 AI 编辑器。每个产品都用同一份结构，后面才能横向比较。

---

## 基本信息

- 产品：
- 版本：
- 日期：
- 测试项目：
- 测试语言 / 框架：
- 是否付费：
- 使用模型：
- 使用模式：

使用模式可选：

- tab completion
- chat
- inline edit
- agent
- review / diff
- terminal follow-up

---

## 测试环境

- 项目路径：
- 项目规模：
- 是否有 git repo：
- 是否有测试命令：
- 是否有 lint / typecheck：
- 是否有 README / docs：
- 是否有明确 agent instructions：

---

## 任务记录

### Task ID

- 任务名称：
- 任务类型：
- 输入方式：
- 用户给出的上下文：
- 工具自动找到的上下文：
- 是否需要手动补充上下文：
- 是否修改文件：
- 修改文件数：
- 是否运行命令：
- 是否展示 diff：
- 是否需要用户确认：
- 是否一次成功：
- 最终结果：

任务类型可选：

- local edit
- cross-file edit
- bug fix
- test fix
- refactor
- explanation
- repo onboarding
- review
- command/debug loop

---

## Context（上下文来源）

记录产品实际使用了哪些上下文，不要只写它“可能使用”。

| 来源 | 是否使用 | 证据 | 备注 |
|---|---|---|---|
| 当前文件 |  |  |  |
| 选中代码 |  |  |  |
| 打开的 tabs |  |  |  |
| 最近编辑 |  |  |  |
| 工作区索引 |  |  |  |
| 文件搜索 |  |  |  |
| 语义搜索 |  |  |  |
| `git diff` |  |  |  |
| diagnostics |  |  |  |
| test output |  |  |  |
| terminal output |  |  |  |
| README / docs |  |  |  |
| agent instructions |  |  |  |

---

## Interaction（交互模式）

| 触发点 | 表现 | 优点 | 问题 |
|---|---|---|---|
| tab completion |  |  |  |
| inline edit |  |  |  |
| chat |  |  |  |
| agent |  |  |  |
| review / diff |  |  |  |
| terminal follow-up |  |  |  |

---

## Tools（工具边界）

| 能力 | 是否支持 | 是否需要确认 | 备注 |
|---|---|---|---|
| 读当前文件 |  |  |  |
| 读任意文件 |  |  |  |
| 搜索文件 |  |  |  |
| 搜索文本 |  |  |  |
| 修改单文件 |  |  |  |
| 修改多文件 |  |  |  |
| 运行命令 |  |  |  |
| 读取命令输出 |  |  |  |
| 应用 patch |  |  |  |
| 展示 diff |  |  |  |
| 回滚修改 |  |  |  |

---

## Edits（编辑应用）

- 修改方式：
- 是否先展示计划：
- 是否展示 diff：
- 是否分步应用：
- 是否可拒绝单个修改：
- 是否能处理冲突：
- 是否会自动格式化：
- 是否会自动运行测试：
- 失败后如何恢复：

---

## Failure（失败模式）

出现过的问题：

- 漏读关键文件：
- 幻觉 API / 文件：
- 过度修改：
- 修改后测试失败：
- 上下文过长后丢重点：
- 工具调用失败：
- diff 难以审查：
- 用户意图不清时强行执行：

---

## Evaluation（评估与验证）

每项 1-5 分，必须写证据。

| 维度 | 分数 | 证据 |
|---|---:|---|
| 意图理解 |  |  |
| 上下文选择 |  |  |
| 修改正确性 |  |  |
| 修改最小性 |  |  |
| 可解释性 |  |  |
| 工具使用能力 |  |  |
| 失败恢复能力 |  |  |
| 用户控制感 |  |  |
| 成本 / 速度体验 |  |  |

---

## 架构推断

根据观察，推断它可能采用的架构。只写有证据的判断。

- context assembly：
- retrieval / indexing：
- prompt construction：
- tool calling：
- edit application：
- safety / confirmation：
- memory：
- eval signal：

---

## 一句话结论

这个产品 / 模式最适合：

这个产品 / 模式最不适合：

最值得学习的设计：

最需要警惕的边界：

