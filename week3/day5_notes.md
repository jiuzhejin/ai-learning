# Week3 Day5: 对话记忆 + Thinking Agent + 周3 复习

## 实验1：对话记忆 — 三种方案对比

### 方案 A: 完整历史（messages 跨轮保持）
- 第 2 轮 0 次工具调用——模型直接说"根据上一步已获取的信息"
- 第 3 轮直接推断文件名调 read_file，没有重复 list_directory
- 总计 2 次工具调用，12923 tokens
- 优点：信息完整、不会丢失、模型自然不重复调用
- 缺点：input tokens 线性增长（第 3 轮 7242 因为历史里有 200 行代码）

### 方案 B: 无记忆基线（每轮独立）
- 每轮从头来，第 2 轮重新查目录，第 3 轮又查一次
- 总计 4 次工具调用，13756 tokens
- 比方案 A 多 2 次工具调用

### 方案 C: 摘要记忆（压缩到 system prompt）
- token 最少（10189），但**答错了**
- 手动摘要漏了 day3-day5 文件大小 → 模型以为 day2_http2_push.py 最大（实际是 day3_server_tools.py）
- 摘要丢了绝对路径 → 第 3 轮用 ~ 和 /root/ 都找不到文件
- 结论：摘要是有损压缩，丢什么信息是工程决策

### 对比总结

| | A 完整历史 | B 无记忆 | C 摘要记忆 |
|---|---|---|---|
| 工具调用 | 2 次 | 4 次 | 4 次（含失败） |
| tokens | 12923 | 13756 | 10189 |
| 准确性 | ✅ | ✅ | ❌ |

生产环境推荐 A+C 混合：最近几轮保留完整历史，早期轮次用模型压缩成摘要。摘要应该让模型生成（不要手动写），且需保留关键细节（路径、数值）。

## 实验2：Extended Thinking + Agent

### 简单任务
- 无差异：都是 2 轮、1 次工具调用，结果完全一样
- Thinking 选了 run_command(find+ls -lS) 而普通用 list_directory，策略不同但结果一样
- 和周2 Day4 结论一致：简单问题别开 thinking

### 复杂任务（跨文件代码复用分析）
- Thinking 多了 4 次工具调用（grep + run_command 交叉验证）
- Token 消耗 1.7 倍（107151 vs 63636）
- 分析更彻底（4 个维度 vs 直接给结论）
- 但核心结论一样：read_file/list_directory/grep_search 重复 5 次

### 结论
- Thinking 让 Agent 更"较真"——会多做验证步骤
- 代价是成本更高，Agent 本来就没成本意识，加 thinking 雪上加霜
- 适用场景：需要高准确性且不在乎成本的分析任务

## 今日认知变化

1. **完整历史是最可靠的记忆方案**——模型自然不重复调用，代价是 token 线性增长
2. **摘要记忆很危险**——遗漏关键信息会导致错误回答，比无记忆还糟
3. **生产环境用混合策略**——近期完整历史 + 早期摘要压缩
4. **Thinking + Agent 更彻底但更贵**——1.7 倍 token，多了验证步骤
5. **Agent 没有成本意识是反复验证的结论**——无论加 ReAct、Thinking 还是记忆，模型追求完整性的倾向不变

## 周3 总复习

### 周3 知识主线：Tool Use → Agent → 工程化

```
Day1: 理解 tool use 机制
  → schema 定义 + agentic loop + tool_choice
  → 核心认知：loop 和 tool 解耦，description 最重要

Day2: 丰富工具集
  → 5 个 tool 联合，安全问题浮现
  → 核心认知：description 是行为指令，安全在代码层做

Day3: Server-side tools
  → client tool vs server-side tool 的控制权取舍
  → 核心认知：便利换控制权，encrypted_content 不可审计

Day4: 健壮性
  → ReAct 推理可见、错误恢复、死循环防护
  → 核心认知：ReAct 核心价值是可观测性，防护不能一刀切

Day5: 记忆与推理
  → 对话记忆三方案对比、Thinking 对 Agent 决策影响
  → 核心认知：完整历史最可靠，摘要有风险，Thinking 让 Agent 更贵
```

### 周3 贯穿的核心认知

1. **Agent 没有成本意识** — 从 Day2 的"读完 11 个文件"到 Day5 的"107k tokens"，反复验证
2. **API 无状态是一切的根** — 记忆方案本质是在 messages 里做文章
3. **Prompt 是建议，代码是约束** — ReAct prompt 引导推理，但 token budget/重复检测才是硬限制
4. **简单问题不要加机制** — ReAct/Thinking/记忆，简单任务下都是多花钱

### 穿插网络知识串联

```
TCP → TLS → HTTP(Keep-Alive/Chunked/HTTP2) → SSE/WebSocket
              ↑今天回顾    ↑Day3        ↑Day2      ↑周1-2
```

加上今天的超时与重试，网络层基础在 Agent 场景的应用已经贯通。

## 产出文件

- day5_memory_agent.py — 对话记忆三方案对比
- day5_thinking_agent.py — Thinking + Agent 对比
- day5_notes.md — 本文件
