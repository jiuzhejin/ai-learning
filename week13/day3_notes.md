# Week13 Day3 —— 上下文观测与最小裁剪

> Day3 目标：观察多轮上下文增长，并实现一个最小、可解释的上下文裁剪策略。本日已完成并实测收口。

## 一、Day3 做了什么

Week13 Day2 已经实现了 REPL 和多轮 `messages`。Day3 在此基础上增加：

- step 级别 input/output token 观测
- turn/session 级别 token 汇总
- session 累计成本估算
- 保留 system + 最近 3 个完整 turn 的裁剪策略
- 裁剪前后 turn ID 和 message 数量观测

## 二、metrics 口径

当前日志分为两层：

```text
[step-metrics]
    一次具体 API 请求的 input/output token

[metrics]
    当前 turn 内所有 step 的 token 总和，以及 session 累计值
```

示例：

```text
[step-metrics] turn=2 step=9 | input_tokens=2425 output_tokens=60
[step-metrics] turn=2 step=10 | input_tokens=2525 output_tokens=60
[metrics] turn=2 | messages=36 条 | steps=10 |
本轮 input_tokens=20676 output_tokens=628 |
session input_tokens=27637 output_tokens=1201 |
本 session 累计≈$0.0088
```

因此：

```text
step input_tokens：一次模型请求看到的上下文大小
turn input_tokens：当前 turn 内所有 step input 的总和
session input_tokens：整个 session 所有 turn input 的总和
```

不能把 `turn input_tokens` 直接当成单次上下文大小。

## 三、最小裁剪策略

当前配置：

```python
KEEP_TURNS = 3
```

每个 turn 完成后：

1. system 永远保留。
2. 根据 `role == "user"` 找到每个 turn 的起点。
3. 如果完整 turn 数不超过 3，不裁剪。
4. 超过 3 个时，从倒数第 3 个 user 开始保留到末尾。
5. 使用 `messages[:] = trimmed` 原地修改原列表。

裁剪不发生在 step 中间，也不按最近 N 条 message 硬切，因此不会拆开：

```text
assistant(tool_call)
tool(result)
assistant(final)
```

## 四、turn ID 观测

为了看到具体删除了哪个 turn，增加了本地并行列表：

```python
turn_ids = []
```

它只用于观测，不会放进 `messages`，也不会发送给模型。日志示例：

```text
[context] turns=[1, 2, 3, 4]->[2, 3, 4] |
messages=9->7 |
removed_turns=[1] removed_messages=2
```

这比只打印 `turns=4->3` 更准确，因为可以直接看到保留和删除的是哪些 turn。

## 五、普通对话裁剪实验

连续输入 4 个短语：

```text
alpha-741
bravo-852
charlie-963
delta-074
```

第 4 轮后观察到：

```text
[context] turns=[1, 2, 3, 4]->[2, 3, 4] |
messages=9->7 |
removed_turns=[1] removed_messages=2
```

这证明：

- 第 1 个 turn 被删除。
- 最近 3 个 turn 被保留。
- 普通 turn 通常包含 user + assistant 两条 message。
- 下一轮会基于裁剪后的历史继续请求。

同时发现：如果后续 assistant 回复重复了早期内容，旧事实可能通过后续消息继续存在。这是符合预期的，因为裁剪删除的是消息，不是对事实做语义去重。

## 六、工具 turn 裁剪完整性实验

工具调用 turn 的完整结构是：

```text
user
assistant(tool_call)
tool(result)
assistant(final)
```

实际测试中，第 1 轮触发了 `run_command`，因此该 turn 包含 4 条 message。第 4 轮完成后观察到：

```text
[context] turns=[1, 2, 3, 4]->[2, 3, 4] |
messages=13->9 |
removed_turns=[1] removed_messages=4
```

随后另一个 `read_file` 工具 turn 被删除时观察到：

```text
[context] turns=[3, 4, 5, 6]->[4, 5, 6] |
messages=11->7 |
removed_turns=[3] removed_messages=4
```

这证明：

- 工具 turn 被当成完整单元保留或删除。
- 裁剪从 user message 的位置开始。
- 不会留下孤立的 tool result。
- 不会留下没有对应 result 的 assistant tool call。
- 裁剪后的下一次 API 请求可以正常执行。

## 七、关于早期信息消失的结论

裁剪后的 Agent 只能使用当前保留 `messages` 中存在的内容。

如果早期事实没有被后续 assistant 回复重复：

```text
原始 turn 被裁剪
→ 当前上下文中没有该事实
→ Agent 无法可靠回答
```

如果后续回复重复了早期事实：

```text
早期事实被复制进最近 turn
→ 原始 turn 虽然被删除
→ 事实仍可能被模型推断出来
```

这不是模型拥有永久记忆，而是文本证据仍存在于当前上下文。

## 八、Day3 完成状态

| 内容 | 状态 |
|---|---|
| step-level token 观测 | 已完成并实测 |
| turn/session token 汇总 | 已完成并实测 |
| session 成本估算 | 已完成并实测 |
| messages 增长观察 | 已完成并实测 |
| KEEP_TURNS=3 | 已完成并实测 |
| 裁剪前后 message 数量 | 已完成并实测 |
| 裁剪前后具体 turn ID | 已完成并实测 |
| 普通 turn 裁剪 | 已完成并实测 |
| 工具 turn 完整性 | 已完成并实测 |
| 早期信息丢失与后续传播 | 已完成并实测 |

## 九、Day3 最终结论

最小裁剪策略实现了一个明确取舍：

```text
system + 最近 3 个完整 turn
```

它可以控制上下文规模，降低后续请求的输入量增长速度，但会丢失更早的对话和工具结果。后续 assistant 如果重复旧内容，旧事实可能继续存活。

Day3 正式结束。下一步进入 Week13 Day4：补齐 API/工具错误处理、安全边界和使用体验，让 MVP 达到“自己敢用”。
