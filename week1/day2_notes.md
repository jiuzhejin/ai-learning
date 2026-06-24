# Day2：核心参数实验 + HTTP Chunked Transfer

> AI 基础学习计划 · 阶段一 · 周1 · Day2
> 2026-04-23

## 今天做了什么

针对 Anthropic API 的三个核心参数（max_tokens、stop_sequences、output_config.effort）逐个做实验，观察实际行为。穿插学习了 SSE 底层的 HTTP Chunked Transfer Encoding。

## max_tokens

对比了 10/20/1024 三个值，同一个 prompt（"用一句话解释什么是 API"）。

**发现：** Claude 会感知 max_tokens 限制并主动收尾。即使 max_tokens=10 输出被迫很短，stop_reason 仍然是 `end_turn` 而非 `max_tokens`。模型不是被粗暴截断，而是在限制内尽量给出完整回答。

**实用结论：**
- 设大一点不亏钱（按实际输出计费）
- 设小了可能拿到不完整的回答
- max_tokens=1024 时实际只用了 893 tokens，按 893 计费

## stop_sequences

这个参数花了最多时间，做了几轮实验。

### 基本行为

- 字符串数组，模型生成到其中任何一个时立即停止
- 触发词本身**不出现在输出里**
- 多个 stop_sequences 时，先命中的那个生效

### 子串匹配陷阱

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

### 核心价值：省钱

这是今天最重要的认知。做了一个对照实验：

让模型生成 5 种水果，用 `###NEXT###` 分隔。设 `stop_sequences=["###NEXT###"]` 时只返回第一种（11 tokens），不设时返回全部 5 种（60 tokens）。

**stop_sequences 的价值不是"标记结束"，而是"不需要的部分直接不生成，省 output token 的钱"。** output token 单价是 input 的 5 倍，能少生成就少生成。

### 需要配合 prompt

stop_sequences 里的标记不会凭空出现在模型输出里，需要在 prompt 里指示模型用对应的格式。prompt 告诉模型"怎么输出"，stop_sequences 负责"在哪停"。

## output_config.effort

替代了已废弃的 temperature/top_p，三个级别：low / medium / high。

用两个场景测试：
- **简单分类**（判断文本情感）：三个级别差异极小（194/195/203 tokens）
- **找 Bug**（二分查找越界）：差异稍大但不显著（689/658/621 tokens）

**结论：** 这两个任务对模型来说都是"背答案"级别，不需要深度推理。effort 的差异在真正需要推理的场景才会明显——多步数学推导、模糊需求取舍、隐蔽并发 bug 等。

**effort vs temperature：**
- temperature 控制随机性（"更有创意"）
- effort 控制思考深度（"更认真"）
- 这是更高层的抽象，从调参数变成调意图

## HTTP Chunked Transfer Encoding（穿插）

### 解决什么问题

普通 HTTP 用 `Content-Length` 告诉客户端总共多少字节。LLM streaming 时服务端不知道要输出多少 token，没法提前算总长度。

Chunked 的解法：不告诉总长度，一块一块发，最后发个空块表示结束。

### 协议格式

```
大小（十六进制）\r\n
数据\r\n

大小\r\n
数据\r\n

0\r\n          ← 空块，表示结束
\r\n
```

### 实验验证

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

### 分层关系

```
TCP 字节流
  → Chunked 编码（httpx 剥掉，你看不到大小前缀和空块）
    → SSE 事件（event: / data: 格式）
      → SDK 解析为 Python 对象（event.delta.text）
```

每往上一层，细节越少，用起来越方便。

## OFOX 代理的问题

今天发现 OFOX 代理会改写 `stop_reason` 字段——无论是 max_tokens 截断还是 stop_sequences 触发，都返回 `end_turn`。直连 Anthropic API 时 stop_reason 会正确返回 `max_tokens` 或 `stop_sequence`。

学习阶段知道这个差异就行，不影响理解参数行为。

## 今天的认知变化

1. **stop_sequences 是省钱利器** — 不是标记结束，而是"不需要的部分不生成"
2. **子串匹配的陷阱** — 选 stop sequence 要像选变量名一样谨慎
3. **effort 不等于 temperature** — 从调随机性变成调思考深度，是更高层的抽象
4. **Chunked 是 SSE 的快递箱** — 库帮你拆了箱子，你只看到里面的货物
5. **代理层会引入噪音** — OFOX 改写了 stop_reason，学习时要区分"代理行为"和"API 真实行为"

## 产出

- `day2_max_tokens.py` — max_tokens 截断实验
- `day2_stop_sequences.py` — stop_sequences 数数实验 + 子串匹配
- `day2_stop_practical.py` — stop_sequences 实际应用（截取第一条省 token）
- `day2_effort.py` — effort 三级别对比（简单 + 复杂场景）
- `day2_chunked.py` — HTTP Chunked 原始数据观察
