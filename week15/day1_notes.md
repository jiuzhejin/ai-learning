# Week 15 Day 1：可观测性边界与指标设计

## 一、学习目标

Week 15 进入工程化阶段。本日先不追求看板或完整监控系统，而是回答三个问题：

1. Agent 的一次请求应该如何分层观察？
2. 哪些状态必须区分，不能用一个成功/失败字段混过去？
3. 失败请求、usage 缺失和成本不确定时，如何诚实记录？

## 二、观测分层

本项目采用三层模型：

```text
session：一次 REPL 进程，从启动到退出
  └── turn：一次用户输入到最终回答
       └── step：一次模型 API 调用
            └── tool_call：模型在某个 step 中请求的一个工具
```

几个容易混淆的概念：

- 一个 session 可以包含多个 turn。
- 一个 turn 可能需要多个 step，例如模型先调用工具，再根据工具结果生成最终回答。
- 一个 step 可能包含多个 tool call。
- `[OBS] model_call` 对应一次模型 API 请求，不是每个工具结果一次。
- 工具结果是协议消息和工具观测，不应该被误认为新的模型调用。

## 三、模型调用观测

每次模型 API 请求记录一个 `model_call` 事件，主要字段包括：

- `request_id`：本地为这次 API 请求生成的 ID；
- `session_id`、`turn`、`step`：定位调用所在的会话层级；
- `provider`、`model`：调用的模型信息；
- `status`：请求是否返回；
- `usage_status`：usage 完整、部分缺失或全部缺失；
- `billing_status`：成本已知或未知；
- `input_tokens`、`output_tokens`：缺失时记录 `null`；
- `estimated_cost`：无法确认时记录 `null`；
- `latency_ms`：请求耗时。

## 四、成本和失败语义

需要区分“请求是否成功”和“成本是否确定”：

```text
本地连接失败
  → 大概率没有 provider token 成本
  → 但客户端不能把它伪装成一次普通成功调用

请求已到 provider，但返回 500 / 超时
  → 可能产生 token 成本，也可能没有
  → 当前客户端无法确认，因此标记 unknown
```

因此：

- 失败模型请求仍计入 `model_call_count`；
- 失败模型请求计入 `failed_model_call_count`；
- usage 缺失计入 `unknown_cost_call_count`；
- 缺失 token 使用 `null`，不能使用 `0` 代替；
- 成本统计采用“已知成本 + 未知成本调用数”的表达，不把未知成本强行估算成确定金额。

## 五、工具调用观测

工具观测只记录摘要，不记录完整命令、文件内容或替换文本。核心字段包括：

- 工具名称；
- `tool_call_id`；
- 是否成功；
- 是否实际执行；
- hook 决策；
- exit code；
- 耗时；
- 输出字节数；
- 错误类型。

工具状态需要区分：

| 状态 | 含义 |
| --- | --- |
| `succeeded` | 工具实际执行并成功返回 |
| `failed` | 工具实际执行，但返回失败结果 |
| `blocked` | hook 拒绝，工具没有执行 |
| `hook_error` | hook 自身异常，按 fail-closed 处理 |
| `tool_error` | 参数解析或工具函数本身异常 |

特别是：

```text
rm 被 hook 拒绝 → status=blocked，executed=false，exit_code=null
pwd 执行后返回非 0 → status=failed，executed=true，exit_code=1
```

两者都可能导致任务失败，但责任边界不同，不能统一叫“hook 阻塞”。

## 六、架构讨论结论

当前版本的观测代码集中在模型调用和工具调度的编排层，没有把观测逻辑塞进 `read_file`、`edit_file`、`run_command` 的核心实现中。

成熟系统可以使用：

- `try/finally` 或 context manager 保证异常时也记录耗时；
- observer / telemetry 统一接收事件；
- sink 将事件输出到终端、JSONL 或指标系统。

但本学习阶段暂时不引入完整观察者框架。当前重点是先把边界和语义搞清楚，再决定是否抽象。

## 七、本日结论

可观测性首先是语义设计，不是多打印几行日志。必须先区分：

```text
发生了什么：model_call / tool_call
发生在哪：session / turn / step
结果如何：succeeded / failed / blocked / error
成本是否确定：known / unknown
耗时多少：latency_ms
```

Day 1 完成：观测边界和字段语义已确定。

## 八、后续实现边界

后续实现沿用本日确定的边界：

- 模型路由属于独立的 router `model_call`，不能和实际 task 调用混为一谈；
- Prompt Cache 只观测 provider 返回的 hit/miss token，不把它实现成业务语义缓存；
- JSONL 和 HTML 只展示聚合观测，不写入完整命令、文件内容、Prompt 或模型响应；
- 默认模型直接使用 `deepseek-chat`，只有用户输入 `/model auto` 时才增加一次 router 调用。

