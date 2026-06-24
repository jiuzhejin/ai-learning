# AI 基础学习计划：周1-周4 学习笔记整理

> 2026-04-22 ~ 2026-05-30（约 6 周实际时间）

---

## 总览

| 周 | 主题 | 穿插网络知识 | 一句话总结 |
|---|---|---|---|
| 周1 | API 基础 + 成本意识 | SSE / Chunked / EventSource | Token 是唯一的货币，Output 比 Input 贵 5 倍 |
| 周2 | Prompt Engineering + Structured Outputs | WebSocket / SSE 选型 / SSE 服务端 / 流式 JSON | Prompt 是建议，API 是约束 |
| 周3 | Tool Use → Agent → 工程化 | HTTP/2 / Keep-Alive / 超时重试 | Agent 没有成本意识，约束靠架构不靠 prompt |
| 周4 | 实战项目：ETF 投资研报 Agent | — | LLM 是分析师不是计算器，能本地做的不花 LLM 的钱 |

---

## 周1：API 基础 + 成本意识

### Day1 — 跑通第一次 LLM API 调用

**核心内容：** Anthropic vs OpenAI API 差异，SSE streaming 原理

**关键认知：**
- API 是无状态的，每次请求必须带完整对话历史
- Anthropic 把 system prompt 做成独立参数（vs OpenAI 放在 messages 里）
- max_tokens 强制必填，逼你思考成本
- SSE 事件生命周期：`message_start → content_block_delta ×N → message_stop`

**重要发现：** temperature 在 Opus 4.6 之后已 deprecated，被 `output_config.effort` 取代——从"调随机性"变成"调思考力度"

### Day2 — 核心参数实验

**核心内容：** max_tokens / stop_sequences / output_config.effort 行为实验

**关键认知：**
- **stop_sequences 是省钱利器** — 不需要的部分直接不生成，省 output token（单价 5 倍）
- stop_sequences 是纯文本子串匹配，选标记要像选变量名一样谨慎（`"1"` 会截断 `"10"`）
- effort 不等于 temperature：从调随机性变成调思考深度
- Claude 会感知 max_tokens 并主动收尾（但代码/结构化内容惯性强，可能来不及）

**穿插：** HTTP Chunked Transfer Encoding — SSE 的底层传输机制，无 Content-Length，一块一块发

### Day3 — Streaming + Token 计费

**核心内容：** Streaming TTFT 测量，token 计算规则，成本结构

**关键认知：**
- **Streaming 的价值是 TTFT（1.4s vs 14s），不是总速度** — 总耗时不变
- 中文比英文贵 20-30%（tokenizer 基于英文语料）
- System prompt 不免费，每轮重发，是成本优化重点
- 多轮对话 input tokens 线性增长（第 N 轮为前 N-1 轮历史买单）
- **Output 成本占总成本 2/3**，控制输出是第一优先级

### Day4 — 多轮对话 + 上下文截断

**核心内容：** 三种截断策略对比（纯截断 / 摘要压缩 / 全量保留），EventSource API

**关键认知：**
- **摘要压缩性价比最高** — 半量 token 换几乎同等回答质量，轮次越多越划算
- 摘要会丢隐含偏好（"我不喜欢太学术的解释"），事实性信息基本保留
- 选截断策略的核心判断：**丢信息的代价 × 对话长度**
- EventSource 不适合 LLM（GET only + 自动重连有害），实际用 fetch 手动解析

### Day5 — 模型选择 + 周复习

**核心内容：** Sonnet vs Haiku 成本对比，规模化估算

**关键认知：**
- Haiku 简单分类完全够用，速度快 5 倍，成本低 4 倍
- 全用 Opus 年 40 万美金，全用 Haiku 只要 2 万——**模型选择是最大杠杆**
- **降成本五板斧：** 模型路由 / 控 output 长度 / stop_sequences / 上下文截断 / Prompt Caching（未学）

### 周1 一条主线：成本

```
Day1: API 无状态 → 每次重发历史 → 成本线性增长的根因
Day2: stop_sequences → 不生成就不花钱
Day3: output 单价 5 倍 → 控制输出是第一优先级
Day4: 摘要压缩 → 一次性压缩成本换持续节省
Day5: 模型路由 → 同样质量选最便宜的模型
```

---

## 周2：Prompt Engineering + Structured Outputs

### Day1 — Prompt 五大技巧

| 技巧 | 核心价值 | 实验结论 |
|------|---------|---------|
| XML 标签 | 安全隔离（防 injection） | 数据和指令混合时必须用，token 开销可忽略 |
| Few-shot | 控格式省 token | 1-3 个最佳性价比，0→1 shot output 降 66% |
| Role+约束 | 激活领域知识 | 通用角色没价值，专业角色+约束是生产首选 |
| Thinking/CoT | 复杂推理保障 | 模型不犯错就别开，开了只是多花钱 |
| WHY > WHAT | 泛化能力 | 一个好的 WHY 能让模型自动推导 10 个 WHAT |

**WHY 公式：** `谁在用 + 用在哪 + 出问题会怎样`

**穿插：** WebSocket 基础 — 全双工 + 服务端主动推送，LLM 文本 streaming 用 SSE 够用

### Day2 — System Prompt 设计

**核心内容：** 翻译助手 + 代码导师两个完整实验

**System Prompt 四要素模板：**
```
角色 — 你是谁（专业角色，不要通用助手）
用户 — 服务谁（画像越具体，模型越能适配）
原则 — 怎么做（行为准则，用 WHY 驱动）
约束 — 输出边界（格式 + Few-shot 控制骨架）
```

**关键认知：**
- System Prompt 是产品设计，不是技术配置
- Few-shot 两个杠杆可叠加：省 token + 控风格
- 好的 prompt 也定义"什么时候不回答"（初学者版对超纲问题先确认）

**穿插：** SSE vs WebSocket 选型 — LLM 用了 SSE 协议的 1/2 层，没用 EventSource API（第 3 层）

### Day3 — Few-shot 实战

**核心内容：** Bug 报告结构化提取，Few-shot 高级技巧

**关键认知：**
- 模型越强，0-shot 越够用（Sonnet 4.6 对结构化提取已经很强）
- 1 个精准示例 ≈ 3 个通用示例，动态示例选择省 20% 成本
- 负面示例是后备手段，指令写清楚就够了
- 示例顺序无锚定效应（Sonnet 4.6 有独立判断）
- **prompt 控 JSON 不可靠**（未转义引号问题）→ 引出 Day5

**穿插：** SSE 服务端实现 — 设 header + 循环写格式化文本，客户端用 fetch + ReadableStream

### Day4 — Extended Thinking

**核心内容：** Thinking 质量对比，Budget 扫描，TTFT 影响

**关键认知：**
- **Budget 与质量不是线性关系** — 1024 对了，2048/4096/8192 反而错了，16384 又对了
- Thinking 真正价值在**精确模拟类任务**（递归执行跟踪，多步状态变换）
- 简单问题 / 陷阱题都不需要 thinking
- **TTFT 影响巨大** — 复杂问题从 2.67s 涨到 27s，需要"思考中"动画
- 模型不一定用完 budget，会自己判断"够了"

**穿插：** 流式 JSON 解析 — JSONL 天然适合流式（每行独立可解析），JSON 数组需状态机

### Day5 — Structured Outputs

**核心内容：** Prompt 引导 vs strict tool use 对比，复杂 Schema 可靠性

**最重要结论：**

| | Prompt 引导 | Structured Outputs |
|---|---|---|
| 本质 | 建议（自然语言请求） | 约束（constrained decoding） |
| 可靠性 | Schema 越复杂越翻车 | 结构 100% 合规 |
| 语义 | 控制 | 不控制 |

**生产环境策略：** Prompt 控语义质量 + Structured Outputs 控结构合规 = 既准又稳

### 周2 一句话

**Prompt 是建议，API 是约束。**

---

## 周3：Tool Use → Agent → 工程化

### Day1 — Tool Use 基础

**核心内容：** 单 tool / 多 tool 跑通 agentic loop

**Tool 三件套：** Schema（给 Claude 看的菜单）+ 实现（你的代码）+ 路由（name → function）

**Agentic Loop：**
```python
while stop_reason == "tool_use":
    执行 tool → 构造 tool_result → 下一轮请求
```

**关键认知：**
- Loop 和 tool 解耦——while 循环不用改，换 tools 就换能力
- 模型会自主规划多步执行（"找最短文件"自动拆解为 list → 分析 → read）
- tool schema 的 description 是最重要的字段
- tool schema 影响模型自我认知（提到了"查询天气"能力）

### Day2 — 扩展工具集 + 安全边界

**核心内容：** 有副作用的工具（run_command / http_request），5 tool 联合 Agent

**安全发现（最重要）：**
- tool description 有无安全提示 → 决定模型删不删你的文件
- **只读 ≠ 安全**（`cat /etc/passwd`、`env` 泄露系统信息）
- 模型有一定安全意识（主动脱敏 key），但不可靠
- **安全防护必须在代码层做**（命令白名单、敏感路径过滤、环境变量脱敏）

**Agent 行为模式：**
- 自主构造复杂命令（你说 `ls`，模型加 `-la`）
- 错误恢复（超时自动换方案）
- 并行/串行自主判断（独立操作并行，有依赖串行）
- **专用工具是主路径，通用工具是逃生舱**

**成本警告：** Agent 没有成本意识（7 轮读 11 个文件，114k tokens）

### Day3 — Server-side Tools

**核心内容：** Client tool vs Server-side tool 的控制权取舍

| | Client Tool | Server-side Tool |
|---|---|---|
| 执行位置 | 你的代码 | Anthropic 服务端 |
| 控制权 | 完全 | 无（encrypted_content） |
| API 轮次 | ≥2 轮 | 1 轮 |
| 选型 | 特有能力 + 需审计 | 通用能力（搜网页、跑代码） |

**穿插：** HTTP Keep-Alive — 省 TCP+TLS 握手，SDK 自带连接池自动复用

### Day4 — ReAct Agent + 健壮性

**核心内容：** ReAct 模式，错误处理，死循环防护

**关键认知：**
- 简单任务不需要 ReAct，模型本身够聪明
- **ReAct 核心价值是可观测性**（审计 agent 决策过程），不是"结果更好"
- 模型有很好的错误恢复能力（分析原因换策略，不盲目重试）
- Token 预算是"软限制"（单轮并行调用可一次超标）
- 重复检测不能一刀切（有些重复是合理的）

**穿插：** 超时与重试 — 三层超时（连接/读/总），指数退避+抖动是业界标准

### Day5 — 对话记忆 + 周复习

**核心内容：** 三种记忆方案对比（完整历史 / 无记忆 / 摘要）

| | 完整历史 | 无记忆 | 摘要记忆 |
|---|---|---|---|
| 工具调用 | 2 次 | 4 次 | 4 次（含失败） |
| 准确性 | ✅ | ✅ | ❌（漏了关键信息） |
| 推荐 | 近期轮次 | — | 早期轮次（模型生成） |

**Thinking + Agent：** 更彻底（多验证步骤）但更贵（1.7 倍 token）

### 周3 贯穿认知

1. **Agent 没有成本意识** — 从 Day2 的 114k tokens 到 Day5 的 107k tokens，反复验证
2. **Prompt 是建议，代码是约束** — ReAct 引导推理，但 token budget / 重复检测才是硬限制
3. **简单问题不要加机制** — ReAct / Thinking / 记忆，简单任务下都是多花钱

---

## 周4：实战项目 — ETF 投资研报 Agent

### 项目概述

输入 ETF 代码或名称，获得结构化技术分析研报，支持追问和实时行情。

**核心设计原则：本地能做的不花 LLM 的钱。**

### 架构决策

| 决策 | 做法 | 原因 |
|------|------|------|
| LLM 角色 | 综合判断 + 人话解读 | 指标计算是确定性的，用 LLM 算既贵又不可靠 |
| 输入解析 | 三级降级（正则→模糊匹配→LLM） | 能本地解决的不调 LLM |
| 数据源 | 三源降级+缓存 | 东方财富→新浪→腾讯→过期缓存 |
| Prompt | 两套分治（研报 vs 追问） | 格式约束和自由回答是矛盾的，硬塞一起互相干扰 |
| 启动 | 延迟加载重型依赖 | 启动时间从 5s+ 降到 ~1s |

### 技术实现

- 指标计算：MA/MACD/RSI/KDJ/布林带/ATR/最大回撤，全部 pandas 本地完成
- 数据缓存：按 ETF 独立文件，含今天数据时秒返回
- 实时补数：日 K 缺今天时用实时接口补，已收盘写入缓存
- 83 个单元测试

### 周4 学到了什么

1. **Agent 就是 Python 脚本 + while 循环** — 没有魔法框架
2. **数据源不稳定是现实问题** — 必须有降级方案，跨源拼接必须统一单位
3. **两套 Prompt 比一套加分支更干净**
4. **单元测试能发现设计问题** — 死代码、注释过时、计算错误
5. **自己用自己的产品是最好的需求来源**

---

## 四周知识演进图

```
周1: API 基础                       周2: Prompt Engineering
┌─────────────────────┐            ┌─────────────────────────┐
│ 无状态 → 全量重发     │            │ 五大技巧（XML/Few-shot/  │
│ Token = 唯一货币      │            │   Role/Thinking/WHY）    │
│ Output 比 Input 贵5倍 │────────→  │ System Prompt 四要素      │
│ 降成本五板斧          │            │ Prompt=建议, API=约束     │
└─────────────────────┘            └────────────┬────────────┘
                                                │
周4: 实战项目                       周3: Tool Use + Agent
┌─────────────────────┐            ┌─────────────────────────┐
│ ETF 研报 Agent       │            │ Tool 三件套 + Agentic Loop│
│ 本地计算 + LLM 分析   │←────────  │ 安全边界（代码层防护）     │
│ 三级降级 + 缓存       │            │ ReAct 可观测性            │
│ 两套 Prompt 分治      │            │ Agent 没有成本意识        │
└─────────────────────┘            └─────────────────────────┘
```

## 贯穿四周的核心认知

1. **API 无状态是一切的根** — 多轮对话、记忆、成本增长、Prompt Caching 需求，全由此衍生
2. **Token 是唯一的货币** — 所有决策最终都体现在 token 消耗上
3. **Output 比 Input 贵得多** — 控制输出长度、选对模型，比优化输入更有效
4. **Prompt 是建议，API/代码是约束** — 安全、格式、成本控制都不能只靠 prompt
5. **Agent 没有成本意识** — 必须在架构层约束（token 预算、max_rounds、模型路由）
6. **简单问题不要加机制** — ReAct/Thinking/Few-shot，简单任务下都是多花钱
7. **能本地做的不花 LLM 的钱** — 确定性计算、输入解析、格式验证，全部本地

## 穿插网络知识总线

```
TCP 字节流
  → TLS 加密
    → HTTP/1.1 Keep-Alive（连接复用，省握手）
      → Chunked Transfer（SSE 底层传输）
        → SSE 事件格式（LLM streaming 标准）
          → SDK 解析为 Python 对象
    → HTTP/2 多路复用（单连接并发）
      → Server Push（已失败并移除）
    → HTTP/3 QUIC（解决 TCP 队头阻塞）
  → WebSocket（全双工，语音/协作场景）

超时三层：连接超时 / 读超时 / 总超时
重试策略：指数退避 + 抖动（业界标准）
```

## 待学内容（已埋伏笔）

| 内容 | 伏笔来源 | 预计阶段 |
|------|---------|---------|
| Prompt Caching | 周1 Day3 system prompt 每轮重发 | 阶段二 |
| 模型路由 | 周1 Day5 Haiku vs Sonnet | 周15 |
| 长上下文 vs RAG | 周1 Day4 上下文管理 | 阶段二 |
| MCP (Model Context Protocol) | — | 周5 |
