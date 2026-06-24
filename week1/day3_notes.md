# Day3：Streaming 输出 + Token 计算与计费

> AI 基础学习计划 · 阶段一 · 周1 · Day3
> 2026-05-07

## 今天做了什么

三件事：用 SDK 实现 streaming 输出并测量 TTFT，用 curl 观察原始 SSE 数据流，通过实验理解 token 计算规则和成本结构。

## Streaming：不是更快，是体感更快

做了一个对照实验，同一个 prompt（"用 Python 写一个快速排序"），对比 streaming 和非 streaming：

| 指标 | 非 streaming | streaming |
|------|-------------|-----------|
| 总耗时 | 14.29s | 13.49s |
| TTFT（首 token 延迟）| 14.29s | **1.40s** |
| 输出 tokens | 1024 | 1024 |

**关键结论：总耗时几乎一样，但 TTFT 差了 10 倍。** 服务器的生成速度不变，streaming 只是边生成边推送给客户端。用户不用干等 14 秒看空白页，1.4 秒就能开始看到内容——这是 streaming 的全部价值。

### Streaming 截断是无声的

两次都输出了 1024 tokens（刚好撞到 max_tokens 上限）。非 streaming 模式下你拿到完整 response 再检查 stop_reason 就行；streaming 模式下文本一个字一个字蹦出来，截断时直接断在代码中间（`if __name__ == "__main__` 没写完），**不会帮你收尾。**

这和 Day2 学到的"Claude 会感知 max_tokens 并主动收尾"形成对比：

- **主动收尾**：max_tokens 相对宽裕，生成内容是散文/解释，模型在接近限制时找到收尾点
- **粗暴截断**：生成代码/结构化内容，惯性强，来不及收尾就撞上限

**生产环境必须检查 stop_reason，不能依赖模型收尾。**

## SSE 原始数据流：SDK 背后的真相

用 curl 直接请求 API（max_tokens=50），看到了 SDK 帮你隐藏的一切：

```
event: message_start
data: {"type":"message_start","message":{"id":"...","model":"...","usage":{"input_tokens":18,"output_tokens":1}}}

event: content_block_start
data: {"type":"content_block_start","index":0,"content_block":{"type":"text","text":""}}

event: content_block_delta
data: {"type":"content_block_delta","index":0,"delta":{"type":"text_delta","text":"API（应"}}

event: content_block_delta
data: {"type":"content_block_delta","index":0,"delta":{"type":"text_delta","text":"用程序编"}}

...（更多 delta）...

event: content_block_stop
data: {"type":"content_block_stop","index":0}

event: message_delta
data: {"type":"message_delta","delta":{"stop_reason":"end_turn"},"usage":{"output_tokens":48}}

event: message_stop
data: {"type":"message_stop"}
```

### SSE 事件生命周期

```
message_start           → 响应开始，携带 model + input_tokens
  content_block_start   → 内容块开始（index:0）
    content_block_delta → 增量文本 ×N
    content_block_delta
    ...
  content_block_stop    → 内容块结束
message_delta           → stop_reason + 最终 output_tokens
message_stop            → 响应结束
```

### 三个发现

1. **每个 delta 给的文本量不固定。** `"不"` 2 字、`"应用程序编"` 4 字——因为模型的 tokenizer 切分不均匀（常见中文词组会合并成一个 token），加上服务器和代理层可能攒批推送。**delta 次数 ≠ token 数。**

2. **usage 分两次给。** `message_start` 给 `input_tokens`，`message_delta` 给最终 `output_tokens`。SDK 帮你合并到 `stream.get_final_message()` 里了。

3. **stop_reason 在 `message_delta` 里，不在 `message_stop` 里。** `message_stop` 只是个结束信号，不带任何有用数据。

## Token 计算与计费

### 中文 vs 英文

同样意思的问题和回答：

| | 中文 | 英文 |
|---|---|---|
| Input tokens | 21 | 18 |
| Output tokens | 69 | 54 |

中文比英文多约 20-30% 的 token。原因是 tokenizer 基于英文语料训练（BPE），英文常见单词通常是 1 个 token，中文每个字大约 1-2 个 token。

**实际影响：同样的功能，中文场景比英文场景贵 20-30%。**

### System Prompt 不免费

| 场景 | Input tokens |
|------|-------------|
| 无 system | 8 |
| 短 system（"你是一个 Python 专家。"）| 19（+11）|
| 长 system（重复 3 遍）| 207（+199）|

System prompt 和 user message 共享 input token 计费，没有特殊待遇。而且因为 API 无状态，**每次请求都要重发 system prompt**。

假设 system prompt 200 tokens，对话 10 轮，仅 system prompt 就消耗 200 × 10 = 2000 input tokens。这就是后面要学 Prompt Caching 的原因——缓存重复的 system prompt，避免重复计费。

当下的实用结论：**system prompt 够用就行，别堆废话。**

### 多轮对话 Token 线性增长

| 轮数 | Input tokens | 增量 |
|------|-------------|------|
| 1轮 | 15 | — |
| 2轮 | 36 | +21 |
| 3轮 | 57 | +21 |

每增加一轮，input tokens 增加上一轮 user + assistant 消息的 token 数。因为 API 无状态，每次请求必须带完整对话历史。

**第 N 轮对话要为前 N-1 轮的所有历史付费。** 这是长对话成本失控的根本原因。

### 成本结构

以 Sonnet 4.6（input $3/MTok, output $15/MTok）估算一个 10 轮对话：

```
Input:  500 tokens × $3/MTok  = $0.0015
Output: 200 tokens × $15/MTok = $0.0030
总计:   $0.0045
Output 占比: 66.7%
```

Output 单价是 input 的 5 倍，占总成本的 2/3。**控制输出比控制输入更重要**——这和 Day2 学到的 stop_sequences 省 token 策略呼应。

## 今天的认知变化

1. **Streaming 的价值是 TTFT，不是总速度** — 总耗时不变，但用户 1.4s 就看到内容 vs 14s 干等
2. **SSE 事件有严格的生命周期** — start → delta×N → stop，usage 和 stop_reason 分散在不同事件里
3. **delta 次数 ≠ token 数** — tokenizer 切分不均匀 + 传输层攒批
4. **中文比英文贵 20-30%** — tokenizer 对中文编码效率低
5. **System prompt 是每轮的固定税** — 不免费，每次请求重发，是成本优化重点
6. **多轮对话 input 线性增长** — API 无状态，第 N 轮为前 N-1 轮的历史买单
7. **Output 成本占大头** — 单价 5 倍 + 占总成本 2/3，控制输出是第一优先级

## 产出

- `day3_streaming.py` — streaming vs 非 streaming 对比（TTFT 测量）
- `day3_token_counting.py` — token 计算实验（中英文 / system prompt / 多轮累积 / 成本估算）
- `day3_notes.md` — 本文
