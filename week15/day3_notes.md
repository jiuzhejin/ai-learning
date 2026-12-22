# Week 15 Day 3：结构化观测事件本地持久化

## 一、本日目标

Day 1 和 Day 2 已经完成单次观测事件以及 turn/session 汇总。本日继续讨论这些事件在正常业务中的出口，并实现一个适合学习和本地验证的持久化版本。

本日目标：

1. 终端继续输出结构化事件，方便人观察；
2. 同一份事件追加写入本地 JSONL，方便脚本消费；
3. 验证 JSONL 能被重新读取和统计；
4. 不把本地 JSONL 误认为线上生产日志架构。

## 二、生产环境和学习环境的区别

正常线上服务一般不会让业务代码无限追加本地文件作为最终日志出口。更常见的结构是：

```text
业务代码
  ↓
结构化日志 SDK / logger
  ↓
stdout 或日志采集 agent
  ↓
日志平台
```

不同类型的数据通常有不同出口：

```text
单次调用详情       → 日志 / Trace
数量、耗时、成功率 → Metrics
需要异步消费的事件 → MQ / Kafka / RocketMQ
```

本项目当前使用 JSONL，是为了学习事件落盘和重放：

```text
学习环境：emit_observation → 终端 + 本地 JSONL
生产环境：结构化日志       → stdout + 采集系统
```

如果事件未来需要被成本系统、审计系统或面板数据处理服务可靠消费，才进一步考虑 MQ；MQ 不是普通日志的默认替代品。

## 三、终端和 JSONL 的数据关系

终端和 JSONL 使用同一个 event 对象序列化，因此字段和字段值一致。区别只有终端多了 `[OBS] ` 前缀；`[STEP]`、`[MODEL_WANTS]`、`[TOOL_RESULT]`、`[FINAL]`、`[metrics]`、`[context]` 等人类调试日志不写入 JSONL。

例如 JSONL 中的一行：

```json
{"event":"tool_call","tool":"run_command","status":"blocked","executed":false}
```

## 四、本地 JSONL 设计

每个 REPL session 创建一个文件：

```text
week15/runs/session_<session_id>.jsonl
```

一行对应一个完整 JSON 事件：

```json
{"event":"model_call", ...}
{"event":"tool_call", ...}
{"event":"turn_summary", ...}
{"event":"session_summary", ...}
```

写入策略：

- session 启动时创建目录并以追加模式打开文件；
- 每个事件产生后立即写入；
- 写入后 flush，减少异常退出造成的日志丢失；
- session summary 写入后再关闭文件；
- 文件写入失败只打印 warning，不阻塞 agent 主流程；
- 不保存所有事件到内存列表，避免随 session 长度线性增长。

## 五、实现边界

当前实现增加的是一个很小的本地 sink：

```text
emit_observation(event)
  ├── json.dumps(event) → 终端
  └── json.dumps(event) → JSONL 文件
```

没有引入 MQ、Metrics 服务、Web 看板、完整 OpenTelemetry 或复杂 observer 框架。这样可以先学习事件格式、文件落盘和离线重放，而不把学习重点扩展到消息投递、消费确认、重试和指标平台。

## 六、真实验证

实际运行生成文件：

```text
/Users/bytedance/ai-learning/week15/runs/session_9412310a2fac.jsonl
```

验证结果：

```text
文件行数：9
JSON 解析：通过
session turns：2
model_calls：4
tool_calls：2
successful_tools：2
failed_model_calls：0
unknown_cost_calls：0
known_input_tokens：3575
known_output_tokens：166
known_cost：0.00114785
```

事件顺序为：

```text
model_call
tool_call
model_call
turn_summary
model_call
tool_call
model_call
turn_summary
session_summary
```

最后一条是 `session_summary`，说明 session 退出前的汇总也成功写入文件。

## 七、耗时语义

本次 session 的 `session_summary.latency_ms` 大于所有模型和工具调用耗时之和，这是正常的：

- `model_call.latency_ms`：一次模型 API 请求耗时；
- `tool_call.latency_ms`：一次工具执行耗时；
- `turn_summary.latency_ms`：一轮任务处理耗时；
- `session_summary.latency_ms`：从 REPL 启动到退出的墙钟时间，包括用户阅读输出和输入下一条任务的等待时间。

因此 session 总耗时不能直接用来判断 provider 或工具性能。

## 八、与后续消费工具的衔接

JSONL 落盘后增加了两个轻量消费入口：

```bash
python3 week15/summarize_jsonl.py week15/runs/session_<id>.jsonl
python3 week15/generate_dashboard.py week15/runs
```

前者输出命令行摘要并做基础对账；后者读取一个 session 文件或整个 runs 目录，重新生成离线 `dashboard.html`。HTML 是完整重建并覆盖输出文件，不是向旧页面追加内容。

## 九、本日结论

Day 3 完成了从“事件只打印在终端”到“事件可以被机器重新读取”的闭环：

```text
结构化事件
  ↓
终端展示 + 本地 JSONL
  ↓
JSON 解析
  ↓
按 event 类型重新统计
```

当前 Week 15 进度：

```text
Day 1：观测边界和指标设计 —— 完成
Day 2：汇总观测和真实验证 —— 完成
Day 3：结构化事件本地 JSONL 持久化 —— 完成
Day 4：成本核算 —— 后续已完成并接入主链路
Day 5：消费统计、离线 HTML 面板和本周收口 —— 完成
```

