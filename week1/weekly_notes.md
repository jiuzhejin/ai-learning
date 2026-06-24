# Week1 学习笔记：API 基础 + 成本意识

> 2026-04-22 ~ 2026-05-07

---

## Day1：跑通第一次 LLM API 调用

> 2026-04-22

### 今天做了什么

通过 OFOX 代理，分别跑通了 Anthropic（Claude）和 OpenAI（GPT-4o）的 API 调用，并用 curl 实测了 SSE streaming。然后花了大量时间阅读 Anthropic Messages API 的完整文档。

### 两家 API 的核心差异

#### 请求结构

| | Anthropic | OpenAI |
|---|---|---|
| 端点 | `/v1/messages` | `/v1/chat/completions` |
| 认证 | `x-api-key` header | `Authorization: Bearer` header |
| system prompt | **独立的 `system` 参数** | 放在 messages 里 `role: "system"` |
| max_tokens | **必填** | 可选 |

Anthropic 把 system prompt 从 messages 里拎出来做顶级参数，语义上更清晰。max_tokens 强制必填则是在逼你主动思考成本。

#### 响应结构

```
Anthropic: message.content[0].text
OpenAI:    response.choices[0].message.content
```

同样一句中文 prompt，两家的 token 数不一样（Anthropic 19 vs OpenAI 14），因为 tokenizer 不同。

### messages 里的 role

| role | 谁 | 用途 |
|------|---|------|
| user | 用户 | 你的提问 |
| assistant | 模型 | 模型之前的回复 |
| system | 系统 | 设定行为规则（Anthropic 不用这个 role，用独立参数） |

**关键认知：API 是无状态的。** 模型没有记忆，每次请求都要把完整对话历史塞进 messages 数组。这意味着随着对话变长，input token 会越来越多，成本也越来越高。

### SSE（Server-Sent Events）

SSE 是 LLM streaming 的基础协议。普通请求是等全部生成完一次性返回，streaming 是边生成边推送。

用 curl 实测后看到的数据流结构：
1. `message_start` → 消息 ID、模型名
2. `content_block_delta` → **核心**，每个 delta 带一小段文本，逐步推送
3. `content_block_stop` → 内容结束
4. `message_delta` → stop_reason + 最终 token 用量
5. `message_stop` → 连接关闭

每条消息格式是 `event:` + `data:`，用 `\n\n` 分隔。

### Messages API 文档阅读笔记

#### 请求参数分层

**必填：** model、messages、max_tokens

**控制输出质量（新参数体系）：**
- `output_config.effort` — low/medium/high/xhigh/max，控制模型"用力程度"
- `output_config.format` — structured outputs，用 json_schema 强制输出格式
- `thinking` — extended thinking，让模型先深度思考再回答，有 enabled/disabled/adaptive 三种模式

**控制输出行为：**
- `stop_sequences` — 遇到指定文本立刻停止生成
- `stream` — 开启 SSE 流式输出

#### temperature 已经 Deprecated

这是今天最大的发现。Anthropic 在 Opus 4.6 之后的模型废弃了 temperature 参数，只接受 1.0（默认值），其他值返回 400。

取代它的是 `output_config.effort`。从"调随机性"变成"调思考力度"，是更高层的抽象。

#### 响应里的 stop_reason

6 种值，重点关注：
- `end_turn` — 正常说完
- `max_tokens` — **被截断了**，说明 max_tokens 设小了
- `tool_use` — 模型要调工具（Week 3 再学）
- `pause_turn` — 长任务暂停，可以续传

#### max_tokens 和成本

- max_tokens 只控制 output，是上限不是固定消耗
- 模型说完就停，**按实际输出计费**
- output 单价是 input 的 5 倍（Opus: $5 vs $25 / MTok）
- 所以控制输出长度比控制输入更重要

#### 两个实用技巧

**1. 用 assistant 前缀约束输出格式：**
```json
[
  {"role": "user", "content": "答案选哪个？(A) Sol (B) Helios (C) Sun"},
  {"role": "assistant", "content": "答案是 ("}
]
```
模型会接着 `(` 往下生成，直接输出 `B)`。

**2. content 可以是数组，支持多模态：**
```json
{"role": "user", "content": [
  {"type": "text", "text": "这张图是什么？"},
  {"type": "image", "source": {"type": "url", "url": "..."}}
]}
```

### 当前模型格局

| 模型 | 定位 | 上下文 | 最大输出 | 价格 (input/output per MTok) |
|------|------|--------|---------|-----|
| Opus 4.7 | 最强，复杂推理+agentic coding | 1M | 128k | $5 / $25 |
| Sonnet 4.6 | 性价比，速度+智能平衡 | 1M | 64k | $3 / $15 |
| Haiku 4.5 | 最快最便宜 | 200k | 64k | $1 / $5 |

Sonnet 4.0 和 Opus 4.0 已 deprecated，2026-06-15 下线。

### 今天的认知变化

1. **API 在快速进化** — temperature 都能 deprecated，学习必须对着最新文档，不能看过时教程
2. **无状态设计的成本代价** — 多轮对话每次都要发完整历史，input token 线性增长
3. **Output 比 Input 贵 5 倍** — 这解释了为什么 max_tokens 是必填参数
4. **1M 上下文窗口** — 这改变了 RAG 的必要性，很多场景直接塞原文就行了

### 产出

- `day1_first_call.py` — Anthropic + OpenAI 双 API 调用
- `day1_sse_test.sh` — curl 观察 SSE streaming 数据流

---

## Day2：核心参数实验 + HTTP Chunked Transfer

> 2026-04-23

### 今天做了什么

针对 Anthropic API 的三个核心参数（max_tokens、stop_sequences、output_config.effort）逐个做实验，观察实际行为。穿插学习了 SSE 底层的 HTTP Chunked Transfer Encoding。

### max_tokens

对比了 10/20/1024 三个值，同一个 prompt（"用一句话解释什么是 API"）。

**发现：** Claude 会感知 max_tokens 限制并主动收尾。即使 max_tokens=10 输出被迫很短，stop_reason 仍然是 `end_turn` 而非 `max_tokens`。模型不是被粗暴截断，而是在限制内尽量给出完整回答。

**实用结论：**
- 设大一点不亏钱（按实际输出计费）
- 设小了可能拿到不完整的回答
- max_tokens=1024 时实际只用了 893 tokens，按 893 计费

### stop_sequences

这个参数花了最多时间，做了几轮实验。

#### 基本行为

- 字符串数组，模型生成到其中任何一个时立即停止
- 触发词本身**不出现在输出里**
- 多个 stop_sequences 时，先命中的那个生效

#### 子串匹配陷阱

让模型从 9 数到 20，设 `stop_sequences=["1"]`，结果只输出了 `9`——因为 `10` 里面包含 `1`，模型刚要输出 `1` 就被截了。

**这说明 stop_sequences 是纯文本子串匹配，不管语义，不管位置。** 所以要用不易误命中的标记：

```python
# 危险 — 单个常见字符
stop_sequences=["1"]          # "10" "11" 都会被误截

# 安全 — 明确的分隔符
stop_sequences=["###END###"]  # 正常文本不会出现
stop_sequences=["```"]        # 截取代码块
stop_sequences=["Human:"]     # 防止模型编造用户对话
```

#### 核心价值：省钱

这是今天最重要的认知。做了一个对照实验：

让模型生成 5 种水果，用 `###NEXT###` 分隔。设 `stop_sequences=["###NEXT###"]` 时只返回第一种（11 tokens），不设时返回全部 5 种（60 tokens）。

**stop_sequences 的价值不是"标记结束"，而是"不需要的部分直接不生成，省 output token 的钱"。** output token 单价是 input 的 5 倍，能少生成就少生成。

#### 需要配合 prompt

stop_sequences 里的标记不会凭空出现在模型输出里，需要在 prompt 里指示模型用对应的格式。prompt 告诉模型"怎么输出"，stop_sequences 负责"在哪停"。

### output_config.effort

替代了已废弃的 temperature/top_p，三个级别：low / medium / high。

用两个场景测试：
- **简单分类**（判断文本情感）：三个级别差异极小（194/195/203 tokens）
- **找 Bug**（二分查找越界）：差异稍大但不显著（689/658/621 tokens）

**结论：** 这两个任务对模型来说都是"背答案"级别，不需要深度推理。effort 的差异在真正需要推理的场景才会明显——多步数学推导、模糊需求取舍、隐蔽并发 bug 等。

**effort vs temperature：**
- temperature 控制随机性（"更有创意"）
- effort 控制思考深度（"更认真"）
- 这是更高层的抽象，从调参数变成调意图

### HTTP Chunked Transfer Encoding（穿插）

#### 解决什么问题

普通 HTTP 用 `Content-Length` 告诉客户端总共多少字节。LLM streaming 时服务端不知道要输出多少 token，没法提前算总长度。

Chunked 的解法：不告诉总长度，一块一块发，最后发个空块表示结束。

#### 协议格式

```
大小（十六进制）\r\n
数据\r\n

大小\r\n
数据\r\n

0\r\n          ← 空块，表示结束
\r\n
```

#### 实验验证

用 httpx 的 `iter_raw()` 逐 chunk 读取 API 响应：

```
响应头:
  content-type: text/event-stream
  transfer-encoding: chunked
  content-length: （没有这个头）    ← 关键：chunked 和 Content-Length 互斥

chunk #1 (632 bytes) → message_start
chunk #2 (142 bytes) → content_block_delta "there"
chunk #3 (141 bytes) → content_block_delta "! How"
...
chunk #13 (51 bytes) → message_stop
```

看不到 `0\r\n` 结束标记，因为 httpx 已经把 chunked 编码层剥掉了——那个空 chunk 里面没有数据，所以不会传给你。

#### 分层关系

```
TCP 字节流
  → Chunked 编码（httpx 剥掉，你看不到大小前缀和空块）
    → SSE 事件（event: / data: 格式）
      → SDK 解析为 Python 对象（event.delta.text）
```

每往上一层，细节越少，用起来越方便。

### OFOX 代理的问题

今天发现 OFOX 代理会改写 `stop_reason` 字段——无论是 max_tokens 截断还是 stop_sequences 触发，都返回 `end_turn`。直连 Anthropic API 时 stop_reason 会正确返回 `max_tokens` 或 `stop_sequence`。

学习阶段知道这个差异就行，不影响理解参数行为。

### 今天的认知变化

1. **stop_sequences 是省钱利器** — 不是标记结束，而是"不需要的部分不生成"
2. **子串匹配的陷阱** — 选 stop sequence 要像选变量名一样谨慎
3. **effort 不等于 temperature** — 从调随机性变成调思考深度，是更高层的抽象
4. **Chunked 是 SSE 的快递箱** — 库帮你拆了箱子，你只看到里面的货物
5. **代理层会引入噪音** — OFOX 改写了 stop_reason，学习时要区分"代理行为"和"API 真实行为"

### 产出

- `day2_max_tokens.py` — max_tokens 截断实验
- `day2_stop_sequences.py` — stop_sequences 数数实验 + 子串匹配
- `day2_stop_practical.py` — stop_sequences 实际应用（截取第一条省 token）
- `day2_effort.py` — effort 三级别对比（简单 + 复杂场景）
- `day2_chunked.py` — HTTP Chunked 原始数据观察

---

## Day3：Streaming 输出 + Token 计算与计费

> 2026-05-07

### 今天做了什么

三件事：用 SDK 实现 streaming 输出并测量 TTFT，用 curl 观察原始 SSE 数据流，通过实验理解 token 计算规则和成本结构。

### Streaming：不是更快，是体感更快

做了一个对照实验，同一个 prompt（"用 Python 写一个快速排序"），对比 streaming 和非 streaming：

| 指标 | 非 streaming | streaming |
|------|-------------|-----------|
| 总耗时 | 14.29s | 13.49s |
| TTFT（首 token 延迟）| 14.29s | **1.40s** |
| 输出 tokens | 1024 | 1024 |

**关键结论：总耗时几乎一样，但 TTFT 差了 10 倍。** 服务器的生成速度不变，streaming 只是边生成边推送给客户端。用户不用干等 14 秒看空白页，1.4 秒就能开始看到内容——这是 streaming 的全部价值。

#### Streaming 截断是无声的

两次都输出了 1024 tokens（刚好撞到 max_tokens 上限）。非 streaming 模式下你拿到完整 response 再检查 stop_reason 就行；streaming 模式下文本一个字一个字蹦出来，截断时直接断在代码中间（`if __name__ == "__main__` 没写完），**不会帮你收尾。**

这和 Day2 学到的"Claude 会感知 max_tokens 并主动收尾"形成对比：

- **主动收尾**：max_tokens 相对宽裕，生成内容是散文/解释，模型在接近限制时找到收尾点
- **粗暴截断**：生成代码/结构化内容，惯性强，来不及收尾就撞上限

**生产环境必须检查 stop_reason，不能依赖模型收尾。**

### SSE 原始数据流：SDK 背后的真相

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

#### SSE 事件生命周期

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

#### 三个发现

1. **每个 delta 给的文本量不固定。** `"不"` 2 字、`"应用程序编"` 4 字——因为模型的 tokenizer 切分不均匀（常见中文词组会合并成一个 token），加上服务器和代理层可能攒批推送。**delta 次数 ≠ token 数。**

2. **usage 分两次给。** `message_start` 给 `input_tokens`，`message_delta` 给最终 `output_tokens`。SDK 帮你合并到 `stream.get_final_message()` 里了。

3. **stop_reason 在 `message_delta` 里，不在 `message_stop` 里。** `message_stop` 只是个结束信号，不带任何有用数据。

### Token 计算与计费

#### 中文 vs 英文

同样意思的问题和回答：

| | 中文 | 英文 |
|---|---|---|
| Input tokens | 21 | 18 |
| Output tokens | 69 | 54 |

中文比英文多约 20-30% 的 token。原因是 tokenizer 基于英文语料训练（BPE），英文常见单词通常是 1 个 token，中文每个字大约 1-2 个 token。

**实际影响：同样的功能，中文场景比英文场景贵 20-30%。**

#### System Prompt 不免费

| 场景 | Input tokens |
|------|-------------|
| 无 system | 8 |
| 短 system（"你是一个 Python 专家。"）| 19（+11）|
| 长 system（重复 3 遍）| 207（+199）|

System prompt 和 user message 共享 input token 计费，没有特殊待遇。而且因为 API 无状态，**每次请求都要重发 system prompt**。

假设 system prompt 200 tokens，对话 10 轮，仅 system prompt 就消耗 200 × 10 = 2000 input tokens。这就是后面要学 Prompt Caching 的原因——缓存重复的 system prompt，避免重复计费。

当下的实用结论：**system prompt 够用就行，别堆废话。**

#### 多轮对话 Token 线性增长

| 轮数 | Input tokens | 增量 |
|------|-------------|------|
| 1轮 | 15 | — |
| 2轮 | 36 | +21 |
| 3轮 | 57 | +21 |

每增加一轮，input tokens 增加上一轮 user + assistant 消息的 token 数。因为 API 无状态，每次请求必须带完整对话历史。

**第 N 轮对话要为前 N-1 轮的所有历史付费。** 这是长对话成本失控的根本原因。

#### 成本结构

以 Sonnet 4.6（input $3/MTok, output $15/MTok）估算一个 10 轮对话：

```
Input:  500 tokens × $3/MTok  = $0.0015
Output: 200 tokens × $15/MTok = $0.0030
总计:   $0.0045
Output 占比: 66.7%
```

Output 单价是 input 的 5 倍，占总成本的 2/3。**控制输出比控制输入更重要**——这和 Day2 学到的 stop_sequences 省 token 策略呼应。

### 今天的认知变化

1. **Streaming 的价值是 TTFT，不是总速度** — 总耗时不变，但用户 1.4s 就看到内容 vs 14s 干等
2. **SSE 事件有严格的生命周期** — start → delta×N → stop，usage 和 stop_reason 分散在不同事件里
3. **delta 次数 ≠ token 数** — tokenizer 切分不均匀 + 传输层攒批
4. **中文比英文贵 20-30%** — tokenizer 对中文编码效率低
5. **System prompt 是每轮的固定税** — 不免费，每次请求重发，是成本优化重点
6. **多轮对话 input 线性增长** — API 无状态，第 N 轮为前 N-1 轮的历史买单
7. **Output 成本占大头** — 单价 5 倍 + 占总成本 2/3，控制输出是第一优先级

### 产出

- `day3_streaming.py` — streaming vs 非 streaming 对比（TTFT 测量）
- `day3_token_counting.py` — token 计算实验（中英文 / system prompt / 多轮累积 / 成本估算）

---

## Day4：多轮对话管理 + 上下文截断策略

> 2026-05-07

### 今天做了什么

三件事：实现多轮对话并观察 token 线性增长的根因，对比三种上下文截断策略（纯截断 / 摘要压缩 / 全量保留），学习 EventSource API 及其在 LLM 场景的局限。

### 多轮对话的本质：全量重发

API 没有记忆，每次调用都是独立的 HTTP 请求。"多轮对话"完全是客户端在做——把历史消息拼成数组，每次全量发过去。

5 轮对话的 input token 增长：

| 轮次 | input tokens | 增量 | 增量来源 |
|------|-------------|------|---------|
| 1 | 47 | - | system + Q1 |
| 2 | 265 | +218 | A1 + Q2 |
| 3 | 495 | +230 | A2 + Q3 |
| 4 | 763 | +268 | A3 + Q4 |
| 5 | 1046 | +283 | A4 + Q5 |

每轮新增 = 上一轮的 output + 新问题。但总 input 包含了所有历史的 Q 和 A，只是早期的已经在之前的轮次被"带上车"了。

**第5轮的 1046 tokens 里，真正新的只有"总结一下"几个 token，其余全是重复传输的成本。**

#### 增长是加速的

每轮增量不固定，取决于上一轮 output 的长度。助手回答越长，下一轮增量越大。对话越深入，回答越详细，增长越快——不是匀速线性，是加速的。

### 上下文截断策略

#### 策略1：滑动窗口（保留最近 N 轮）

实现很简单：`messages = history[-(N*2+1):]`

用不同窗口大小问同一个问题"我是谁"：

| 策略 | input tokens | 信息完整度 |
|------|-------------|-----------|
| 全部保留 | 541 | 名字✅ 公司✅ Go 5年✅ 目标✅ |
| 最近3轮 | 371 | 名字❌ Go 5年❌ 目标✅ |
| 最近1轮 | 168 | 全❌ |

**窗口外的信息直接丢失。** 但有个有趣的现象：保留3轮时回答里仍提到了"Go后端开发经验"——不是模型"记住"了，而是第3轮助手回复里间接提到过 Go，恰好在保留范围内。这是间接残留，不可靠。

#### 策略2：摘要压缩 + 滑动窗口

思路：把早期历史让 LLM 压缩成摘要，放进 system prompt，最近几轮保留原文。

```
System Prompt = 基础指令 + "以下是之前对话的摘要：{summary}"
Messages = 最近 N 轮原文 + 当前问题
```

三种策略对比（7轮对话后提问）：

| 策略 | input tokens | 信息完整度 |
|------|-------------|-----------|
| A 纯截断（最近2轮）| 268 | 只知道在学 LLM |
| B 摘要+最近2轮 | 374 | 名字✅ 公司✅ Go✅ 目标✅ |
| C 全量保留 | 766 | 名字✅ 公司✅ Go✅ 目标✅ |

**策略B 用了策略C 一半的 token（374 vs 766），回答质量几乎一样。**

#### 摘要的成本和取舍

摘要生成本身花了 605 input + 96 output = 701 tokens，是一次性成本。但这段摘要在后续每一轮都能省 token——轮次越多越划算，短对话反而不值得。

摘要会丢信息：寒暄和情感互动全被压掉，事实性信息基本保留。但**隐含的偏好**（如"我不喜欢太学术的解释"）容易被摘要丢掉。

#### 实际产品怎么选？

| 场景 | 常见策略 | 原因 |
|------|---------|------|
| ChatGPT / Claude.ai | 全量，接近上限才压缩 | 用户体验优先，1M 上下文够用 |
| 客服机器人 | 摘要+最近几轮 | 对话长但关键信息少 |
| 代码助手 | 全量或按 token 预算截断 | 丢上下文会生成错误代码 |
| 闲聊 | 滑动窗口 | 丢了也不影响 |

**核心判断：丢信息的代价有多大 × 对话会有多长。**

还有个因素：延迟。input 越多 TTFT 越慢，有些场景即使不在乎成本也要截断。

### 穿插：EventSource API

#### SSE 消费方式对比

| 天 | 方式 | 角色 |
|---|------|------|
| Day1 | curl 观察原始 SSE | 命令行直接看 |
| Day3 | Python SDK stream() | 后端/脚本消费 |
| Day4 | EventSource API | 浏览器消费 |

EventSource 是浏览器内置的 JavaScript API，专门消费 SSE 流：

```javascript
const es = new EventSource('https://xxx.com/stream');
es.onmessage = (event) => { console.log(event.data); };
es.close();
```

三个核心事件：`onopen`（连接建立）、`onmessage`（收到数据）、`onerror`（断连）。

最大特点：**断连后浏览器自动重连**，不需要写重连逻辑。

#### LLM 场景不用 EventSource

两个硬伤：

1. **只支持 GET 请求**，LLM API 是 POST（要带 messages 数组）
2. **自动重连有害**——LLM API 无状态，断连重连后服务端不知道上次生成到哪了，要么从头生成要么报错

实际方案是 `fetch` + `ReadableStream` 手动读取和解析 SSE 格式：

```javascript
const response = await fetch('/api/chat', { method: 'POST', body: ... });
const reader = response.body.getReader();
while (true) {
  const { done, value } = await reader.read();
  if (done) break;
  // 手动解析 "data: {...}\n\n" 格式
}
```

**SSE 在 LLM 场景里的角色：服务端用 SSE 格式输出数据，客户端用 fetch 手动解析。只借用了数据格式，没用 EventSource API。**

#### SSE vs WebSocket

| | SSE | WebSocket |
|---|---|---|
| 方向 | 服务端 → 客户端 | 双向 |
| 协议 | HTTP | ws:// 独立协议 |
| 自动重连 | 浏览器内置 | 需要自己写 |
| LLM 场景 | 主流（数据格式）| 很少用 |

LLM 选 SSE 格式的原因：只需要单向推送，基于 HTTP 兼容代理/CDN/负载均衡，简单。

### 今天的认知变化

1. **多轮对话没有"记忆"** — API 无状态，是客户端每次全量重发历史制造的幻觉
2. **截断是必须面对的工程问题** — 不截断成本和延迟都会失控
3. **摘要压缩是性价比最高的策略** — 半量 token 换来几乎同等的回答质量，轮次越多越划算
4. **EventSource 不适合 LLM** — GET only + 自动重连有害，实际用 fetch 手动解析 SSE 格式

### 产出

- `day4_multi_turn.py` — 基础多轮对话 + token 增长观察
- `day4_truncation.py` — 截断策略对比（全量 / 3轮 / 1轮）
- `day4_summary.py` — 摘要压缩策略（纯截断 vs 摘要+截断 vs 全量）
- `day4_eventsource.html` — EventSource API 实验（浏览器 SSE 消费）

---

## Day5：模型选择与成本优化 + 周1复习

> 2026-05-07

### 今天做了什么

两件事：用三个不同复杂度的任务对比 Sonnet/Haiku 的 token 消耗、成本和回答质量，做规模化成本估算；回顾周1 全部内容，串联知识脉络。

### 同一任务，不同模型

#### 实测数据

| 任务 | 模型 | input | output | 成本 | 耗时 |
|------|------|-------|--------|------|------|
| 简单分类 | Sonnet | 61 | 6 | $0.000273 | 3.71s |
| 简单分类 | Haiku | 60 | 6 | $0.000072 | 1.62s |
| 中等生成 | Sonnet | 63 | 420 | $0.006489 | 19.60s |
| 中等生成 | Haiku | 62 | 300 | $0.001250 | 3.70s |
| 复杂推理 | Sonnet | 93 | 1024 | $0.015639 | 21.58s |
| 复杂推理 | Haiku | 92 | 1024 | $0.004170 | 7.30s |

#### 关键发现

1. **简单分类：Haiku 完全够用。** 两个模型都答对"负面"，Haiku 更快更便宜，用 Sonnet 纯浪费。
2. **中等生成：Haiku 反而更省。** Haiku 回答更简洁（300 vs 420 output tokens），质量也够用，成本只有 Sonnet 的 1/5。
3. **复杂推理：两个都撞 max_tokens 上限。** 都输出了 1024 tokens，质量差异需要仔细对比内容才能判断。
4. **Haiku 速度优势明显。** 中等任务 3.70s vs 19.60s，快 5 倍。用户体验差异很大。

#### 模型定价（OFOX，$/MTok）

| | Opus 4.6 | Sonnet 4.6 | Haiku 4.5 |
|---|---|---|---|
| Input | $15 | $3 | $0.80 |
| Output | $75 | $15 | $4 |
| Cache Read | $6.3 | $1.5 | $1.2 |
| Cache Write (5m) | $6.25 | $1.75 | $1.05 |
| Cache Write (1h) | $18.75 | $3.75 | $1.05 |

Opus 是 Haiku 的约 19 倍（input 18.75x, output 18.75x）。

### 规模化成本估算

场景：AI 客服机器人，日均 10,000 对话，每次 5 轮，每轮 500 input + 200 output tokens。

| 模型 | 月成本 | 年成本 | 相对 Haiku |
|------|--------|--------|-----------|
| Opus | $33,750 | $405,000 | 18.8x |
| Sonnet | $6,750 | $81,000 | 3.75x |
| Haiku | $1,800 | $21,600 | 1x |

**全用 Opus 年 40 万美金，全用 Haiku 只要 2 万。** 模型选择是成本优化最大的杠杆。

### 降成本五板斧（周1 汇总）

| 手段 | 来源 | 原理 |
|------|------|------|
| 模型路由 | Day5 | 简单任务→Haiku，复杂→Sonnet，按需分发 |
| 控制 output 长度 | Day2+Day3 | output 单价 5 倍，少生成就少花钱 |
| stop_sequences | Day2 | 只取需要的部分，截停后面不生成 |
| 上下文截断/摘要 | Day4 | 控制多轮对话 input 线性增长 |
| Prompt Caching | 还没学 | system prompt 等重复内容缓存复用 |

### 周1 知识串联

#### 一条主线：成本

- Day1：API 无状态 → 每次重发历史 → 成本线性增长的根因
- Day2：stop_sequences → 不生成就不花钱
- Day3：output 单价 5 倍 → 控制输出是第一优先级
- Day4：摘要压缩 → 一次性压缩成本换持续节省
- Day5：模型路由 → 同样质量选最便宜的模型

#### 三个核心认知

1. **API 是无状态的** — 没有记忆，"多轮对话"是客户端全量重发制造的幻觉
2. **Token 是唯一的货币** — 所有决策最终都体现在 token 消耗上
3. **Output 比 Input 贵得多** — 控制输出长度、选对模型，比优化输入更有效

#### 穿插内容回顾

| 天 | 穿插 | 要点 |
|---|------|------|
| Day1 | SSE 协议原理 | 服务端单向推送，基于 HTTP |
| Day2 | HTTP Chunked Transfer | SSE 的底层传输机制，无 Content-Length |
| Day3 | curl 观察 SSE | 事件生命周期：start → delta×N → stop |
| Day4 | EventSource API | 浏览器原生 SSE 消费，但不适合 LLM（GET only + 自动重连有害） |
| Day5 | 复习整理 | — |

分层关系：TCP 字节流 → Chunked 编码 → SSE 事件 → SDK/fetch 解析为应用对象

#### 埋下的伏笔

| 伏笔 | 埋在 | 后续 |
|------|------|------|
| Prompt Caching | Day3 system prompt 每轮重发 | 阶段二 |
| 模型路由 | Day5 Haiku vs Sonnet | 周15 |
| 长上下文 vs RAG | Day4 上下文管理 | 阶段二 |
| Extended Thinking | Day2 effort 参数 | 周2 |

### 产出

- `day5_model_test.py` — 测试 OFOX 可用模型
- `day5_cost_compare.py` — 模型成本对比 + 规模化估算
