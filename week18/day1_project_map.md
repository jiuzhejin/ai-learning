# Week 18 Day 1：AI / 后端岗位项目地图

## 本周目标

Week 18 不再开发新项目。目标是把已有成果整理为两个能独立演示、能接受追问、能用真实证据支撑的项目。

~~~text
两个项目讲透
>
新增第三个项目
>
堆叠技术名词
~~~

## 岗位能力映射

| 岗位方向 | 最关心的能力 | 当前作品证据 |
|---|---|---|
| AI Engineer / LLM Application | 上下文选择、Prompt 契约、结构化输出、评估、误报控制 | Evidence-Grounded AI Code Review |
| AI Backend / Agent Engineer | tool loop、安全边界、模型路由、成本、观测、降级 | Reliable Local Coding Agent |
| Backend Engineer | 协议设计、状态语义、错误处理、安全策略、可观测性、测试 | 两个项目共同覆盖 |

两个项目共享同一条工程能力链：

~~~text
LLM 调用
→ 上下文与工具
→ 本地确定性控制
→ 安全 / 降级
→ 可观测性
→ 评估与证据
~~~

## 作品一：Reliable Local Coding Agent

### 一句话

一个本地交互式 coding agent：模型只提出工具调用建议；本地代码、hook 和有限恢复策略决定能否执行、如何失败和何时停止。

### 它证明的能力

| 能力 | 真实实现 / 证据 |
|---|---|
| REPL Agent loop | `week13/mini_agent/agent.py` 的 session / turn / step 分层 |
| Tool protocol | `read_file`、`edit_file`、`run_command` 与配对 tool result |
| 安全硬边界 | `pre_tool_use.py`；自然语言无法跳过 hook |
| 红队修复 | 发现 `mv`、`$HOME` 路径绕过后，补路径规范化和 mv 源路径检查 |
| 故障降级 | 已执行命令失败后允许一次恢复，第二次失败停止 turn |
| 可观测性 | model / tool / turn / session 事件、JSONL、成本和 cache usage |
| 模型路由 | default / user / auto 三种显式模式 |

### 可验证命令

~~~bash
cd week13/mini_agent
python3 agent.py

cd ../..
python3 week16/run_security_regression.py
python3 week15/generate_dashboard.py week15/runs
~~~

### 必须诚实说明的边界

~~~text
不是 shell sandbox
不是完整权限系统
不是任意 shell 的完全安全证明
成本是本地估算，不等于 provider 最终账单
~~~

### 简历一句话候选

> 构建本地 Coding Agent，设计 tool-call 协议与 pre-tool hook 安全边界；通过红队发现并修复路径迁移绕过，加入模型路由、JSONL 可观测性、成本 / cache 统计及命令失败的一次有限恢复策略。

## 作品二：Evidence-Grounded AI Code Review

### 一句话

一个比较 before/after Python 快照的只读代码审查器：先用 AST 收集变更、当前调用方、外部入口和被删除 guard 契约，再让 LLM 在受限证据上产生可校验 finding。

### 它证明的能力

| 能力 | 真实实现 / 证据 |
|---|---|
| 无 Git 快照审查 | before/after 目录 + `difflib` |
| 上下文选择 | AST 收集 changed symbol、direct consumer、HTTP / CLI entry |
| 安全语义证据 | 被删除的直接 guard 调用 + guard 的 before 定义 |
| Prompt 契约 | 明确字段语义、推理步骤、不可信代码数据边界和输出 schema |
| 防幻觉准入 | changed line、consumer / entry / guard 证据坐标本地校验 |
| 评估 | 两正两负真实模型 case，参考运行 4/4 通过 |
| Provider 诚实性 | 区分 requested_model 和 provider_model |

### 可验证命令

~~~bash
cd week17
python3 evaluate_examples.py --output /tmp/week17_evaluation.json
python3 review.py \
  --before examples/case_01_none_regression/before \
  --after examples/case_01_none_regression/after \
  --output /tmp/week17_case_01_report.json
~~~

### 必须诚实说明的边界

~~~text
只支持 Python 顶层函数和简单 direct import 调用
不建完整调用图
不支持动态导入、反射、类方法或跨仓库依赖
4/4 是小型自建样例集参考结果，不是通用 benchmark
JSON / 坐标校验不能替代业务语义人工复核
~~~

### 简历一句话候选

> 构建证据驱动的 AI Code Review CLI：基于 before/after 快照和 AST 收集调用方、HTTP 入口及被删除 guard 契约，约束 LLM finding 必须引用真实 diff 与影响证据；在 2 个正例、2 个负例上完成真实模型评估 4/4。

## 作品选择策略

优先展示顺序：

~~~text
1. Evidence-Grounded AI Code Review
   → 更像独立、可演示的 AI 应用项目

2. Reliable Local Coding Agent
   → 证明 Agent 工程、安全、可靠性与可观测性
~~~

面试时不要罗列 Week 13、14、15、16 的学习周次；把它们整合为同一个 Coding Agent 项目的迭代过程。

## 不进入作品主线的内容

以下内容可以被追问时补充，但不作为作品首页主线：

~~~text
早期 API / Prompt 练习
单独的缓存探索
独立 HTML 面板实现细节
底层 Python 语法练习
没有真实评估或问题闭环的实验
~~~

## Day 1 结论

Week 18 的项目组合已经确定：

~~~text
AI Code Review
→ 证明高 precision LLM 应用、上下文策略与评估

Reliable Coding Agent
→ 证明 Agent 工程、安全、可靠性与可观测性
~~~

后续 Day 2 和 Day 3 只做 README 收口：让这两个项目在不读学习笔记的情况下也能被独立理解、运行和验证。
