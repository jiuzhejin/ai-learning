# Week3 Day4: ReAct Agent + 错误处理 + 超时重试

## 主线：ReAct Agent

### ReAct 模式

Thought → Action → Observation → Thought 循环，让推理过程显式可见。

实现方式：用 system prompt 引导模型在 text block 里输出推理过程，代码里用 emoji 标记呈现：
- 🧠 Thought: 模型的 text block（分析当前状态、决策下一步）
- 🔧 Action: tool_use block（工具调用）
- 👁️ Observation: tool_result（工具返回结果）

### 实验 1: ReAct vs 基础 prompt 对比

同一任务"找行数最多的文件"，结果完全一样：3 轮，2 次工具调用，策略一致（list → wc -l）。

**结论：简单任务 ReAct prompt 没有实质差异。** 和周2 Day4 Thinking 的结论一致——模型在"背答案"级别不需要额外引导。ReAct 反而多花 740 tokens（system prompt 更长）。

ReAct 的真正价值：
- **错误恢复**：引导模型"分析失败原因再换方法"
- **可观测性**：生产环境需要审计 agent 的决策过程，有 Thought 日志可审计

### 实验 2: 错误处理

**2a 文件不存在**：模型拿到 Error 后没重试同一路径，分析错误原因后换策略（list_directory 找替代）。grep 超时后也自动降级到 list_directory。

**2d 目录不存在**：3 轮就收了。grep 没报错但没结果 → 怀疑目录不存在 → list_directory 验证 → 确认后告诉用户。没有盲目重试。

### 实验 3: 死循环防护

**3a token 预算**：预算 10000，实际用了 16535，超了 65%。原因：预算检查在每轮开始，但 Round 4 内并行读了 8 个文件一轮暴增 9471 tokens。结论：token 预算是"软限制"，生产系统需更精细控制（限制单轮 tool 调用次数）。

**3b 重复动作检测**：第 3 次相同调用被拦截。但模型聪明地绕过——换用 run_command(ls) 完成任务。暴露了设计矛盾：用户明确要求"检查 3 次"是合理的重复，纯粹按"相同参数调了 N 次就拦"太粗暴。

更好的策略是组合判断：重复调用 + 结果没变化 + 模型没给新推理 → 死循环；重复调用 + 用户明确要求 → 放行。

## 今日认知变化

1. **简单任务不需要 ReAct**——模型本身够聪明，额外 prompt 只是多花 token
2. **ReAct 的核心价值是可观测性**——生产环境需要审计 agent 决策，不只是"结果更好"
3. **模型有很好的错误恢复能力**——拿到 Error 会分析原因、换策略，不会盲目重试
4. **Token 预算是软限制**——单轮并行调用可以一次超标，需要限制单轮 tool 数量
5. **重复检测不能一刀切**——有些重复是合理的（轮询），需要结合上下文判断
6. **Agent 没有成本意识**——45 个文件它想全读完，必须在架构层约束

## 穿插：超时与重试

### 超时三层

| 层次 | 含义 | 典型值 |
|------|------|--------|
| 连接超时 | TCP 握手超时 | 5-10s |
| 读超时 | 连接好了但没数据 | 30-120s |
| 总超时 | 整个请求生命周期 | 60-300s |

实测：连接不存在的 IP 精确在 3s 超时（设了 3s）；/delay/2 总耗时 5.7s（网络+TLS+2s延迟）。

### 重试策略

- 固定间隔：所有客户端同时重试，惊群效应
- 指数退避：压力递减，但仍同步
- **指数退避 + 抖动**：业界标准，打散重试时间避免踩踏

实测 500 错误重试：退避 0.52s → 0.81s → 3.25s，有随机抖动。

### 重试判断

- ✅ 重试：5xx、超时、429、连接重置
- ❌ 不重试：4xx（请求本身有问题）
- ⚠️ 小心：POST 写操作（LLM API 的 POST 是幂等的，可以安全重试，但 tool 执行不一定幂等）

### LLM 特殊性

- Anthropic SDK 内置重试（max_retries=2，指数退避+抖动）
- 每次重试都花钱，重试 3 次 = 3 倍成本
- Streaming 中断不能续传，只能重新请求

### Go 实践

- 三层超时：DialContext.Timeout / TLSHandshakeTimeout / client.Timeout
- 推荐用 context.WithTimeout 按请求设不同超时
- 标准库无内置重试，常用 hashicorp/go-retryablehttp 或自己写

## 产出文件

- day4_react_agent.py — ReAct Agent + 错误处理 + 死循环防护
- day4_timeout_retry.py — 超时与重试实验
- day4_notes.md — 本文件
