# Week13 Day2 —— REPL 交互层

> Day2 目标：把 Week12 的一次性 `mini_agent` 改成 session 级别的交互式 Agent。本日已完成并实测收口。

## 一、完成内容

Week12 是一次性任务；Week13 Day2 改成了 REPL：启动 Agent，连续输入多个任务，保留上下文，直到退出。

实现文件：`week13/mini_agent/agent.py`

三层结构：

| 层 | 含义 | 实现 |
|---|---|---|
| `session` | 整个 REPL，从启动到退出 | `main()` 的 `while True` |
| `turn` | 用户输入一次，到 Agent 回答 | `run_agent_turn()` |
| `step` | 一次 `call_model()` | `run_agent_turn()` 内的 `for` |

## 二、messages 生命周期

Session 开始时只放入一条 system message。每个 turn 追加 user message；每次模型返回追加 assistant message；工具执行后追加带 `tool_call_id` 的 tool result。

正常情况下：

```text
messages 只增不减
```

普通对话通常增加 `user + assistant`；工具对话还会增加 `assistant(tool_call) + tool(result)`。

实际运行观察到：

```text
turn=1 | messages=3 条
turn=2 | messages=5 条
turn=3 | messages=7 条
```

这证明 messages 跨 turn 保留，后续请求可以继续看到前面的对话。

## 三、工具调用验证

任务“查看两次的文件，我要对比”实际走过：

```text
[STEP] 1
[MODEL_WANTS] read_file note.txt
[TOOL_RESULT] note.txt 内容
[MODEL_WANTS] read_file note2.txt
[TOOL_RESULT] note2.txt 内容

[STEP] 2
[FINAL] 两个文件的对比结果
```

这验证了：一个 step 可以包含多个 tool call；每个 tool call 都有对应的 tool result；工具结果追加后，下一次模型调用才能生成最终回答；一个 turn 可以包含多个 step。

## 四、MAX_STEPS=10 验证

当前配置是 `MAX_STEPS = 10`。创建 11 个文件，并要求每个 step 只读取一个文件后，实际观察到：

```text
[STEP] 9
[step-metrics] turn=2 step=9 | input_tokens=2425 output_tokens=60
[MODEL_WANTS] read_file file_9
[TOOL_RESULT] file_9 内容

[STEP] 10
[step-metrics] turn=2 step=10 | input_tokens=2525 output_tokens=60
[MODEL_WANTS] read_file file_10
[TOOL_RESULT] file_10 内容
[STOP] 达到单轮最大步数 10，强制结束本轮
```

没有出现 `STEP 11`，也没有读取第 11 个文件或生成最终对比答案。因此 `MAX_STEPS=10` 已实测生效。

注意：`MAX_STEPS` 限制的是模型调用次数，不是工具调用次数；一个 step 可以同时调用多个工具。

## 五、step 级别 metrics

原来的 `本轮 in=...` 容易被误解成“当前上下文大小”。实际上它是当前 turn 内所有 step 的 input token 总和。

现在增加了：

```text
[step-metrics] turn=2 step=9 | input_tokens=2425 output_tokens=60
[step-metrics] turn=2 step=10 | input_tokens=2525 output_tokens=60
```

turn 结束时显示：

```text
[metrics] turn=2 | messages=36 条 | steps=10 |
本轮 input_tokens=20676 output_tokens=628 |
session input_tokens=27637 output_tokens=1201 |
本 session 累计≈$0.0088
```

准确口径：

```text
step input_tokens：一次具体 API 请求的输入 token
turn input_tokens：当前 turn 内所有 step input 的总和
session input_tokens：整个 session 所有 turn input 的总和
```

step 9 到 step 10 的 input 从 2425 增长到 2525，说明前一个 step 的 assistant tool call 和 tool result 已经进入下一次请求；当前没有上下文裁剪。

## 六、Ctrl+C 中断与回滚

开始一个 turn 前，代码记录 checkpoint。当前 turn 被 Ctrl+C 中断后，执行 `del messages[checkpoint:]`，删除本轮新增消息。

使用 `sleep 3 && echo slept` 实测后观察到：

```text
（已中断本轮，已回滚本轮消息，回到提示符）
```

这证明中断会删除本轮新增的 user、assistant tool_call 和 tool result；不增加 turn 编号；不计入 session token 和成本；保留之前已经完成的历史。这不是上下文压缩，而是未完成 turn 的原子回滚。

## 七、Day2 完成状态

| 内容 | 状态 |
|---|---|
| 启动 REPL | 已完成并实测 |
| 多轮输入 | 已完成并实测 |
| `messages` 跨 turn 保留 | 已完成并实测 |
| 复用 Week12 Agent Loop | 已完成并实测 |
| 工具调用与结果回传 | 已完成并实测 |
| `MAX_STEPS` 保险丝 | 已完成并实测 |
| Ctrl+C 中断与当前 turn 回滚 | 已完成并实测 |
| step / turn / session metrics | 已完成并实测 |
| `exit` / `quit` / `q` | 已完成并实测 |
| Ctrl+D | 已完成并实测 |

核心功能和退出边界均已满足 Day2 目标。

补充实测：

```text
[metrics] turn=2 | messages=36 条 | steps=10 |
本轮 input_tokens=20676 output_tokens=628 |
session input_tokens=27637 output_tokens=1201 |
本 session 累计≈$0.0088
>>> exit
再见。
```

重新启动后在 `>>>` 提示符直接按 Ctrl+D，也正常返回 shell，没有 traceback。

## 八、Day2 最终结论

Week13 Day2 把 Week12 的一次性 Agent 变成了 session 级交互 Agent：

```text
session
  └── turn
        └── step
              ├── call_model
              ├── tool call
              └── tool result
```

已实测确认：messages 正常持续追加；单次 step 的 input 随工具结果增长；一个 turn 可以包含多个 step；本轮 input 是多个 step 的总和；Ctrl+C 只回滚当前未完成 turn；MAX_STEPS 会在第 10 个模型调用后停止。

Day2 正式结束。下一步进入 Week13 Day3：继续观察上下文增长，并设计最小裁剪策略。
