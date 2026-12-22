# Week 19 Day 2：混合式 Coding Agent 平台设计

## 题目

> 设计一个云端控制面加本地执行面的多租户 Coding Agent 平台。

它是 Week 13-16 本地 mini-agent 的在线化推演。

## 为什么不是纯云端 Agent

用户在浏览器、桌面端或 IDE 中“在线使用 Agent”，不等于代码一定在云端执行。

对于 Coding Agent，最贴近真实产品的 V1 是：

```text
云端控制面（Control Plane）
→ session、run、模型、成本、事件、策略

本地执行面（Execution Plane）
→ 用户 workspace、文件、Git、shell、本地 hook
```

核心原则：

```text
云端决定 Agent 流程
≠
云端可以直接决定触碰用户本地资源

本地 hook 仍是本地资源的最终放行边界。
```

## 中文术语表

| 中文含义 | 英文术语 / 字段 | 具体含义 |
|---|---|---|
| 登录会话 | login session | 用户身份是否有效的会话，不等于 Agent 对话 |
| Agent 会话 | agent session | 用户与 Agent 的连续对话容器 |
| 运行 | run | 用户提交的一次交互式 Agent 任务 |
| 后台任务 | job | 用户提交后可离开的异步任务，例如全仓扫描 |
| 工作区 | workspace | 一个 repo / 本地目录的逻辑身份 |
| 云端控制面 | control plane | 编排、模型、成本、状态、策略等服务端能力 |
| 本地执行面 | execution plane | 用户设备上操作文件、Git、shell 的 runtime |
| 本地运行时 | local runtime | 用户电脑上保持连接、执行工具的 Agent 进程 |
| 工具请求 | tool request | 云端要求本地 runtime 执行某个工具的消息 |
| 工具结果 | tool result | 本地 runtime 返回的执行结果 |
| 租户上下文 | tenant context | 当前用户、租户、角色、workspace、run 等可信身份信息 |
| 预留额度 | reservation | 模型调用前冻结的最大可能预算 |
| 实际结算 | settlement | provider usage 返回后按真实消耗扣费 |
| 结果未知 | tool result unknown | 工具执行中 runtime 失联，不能确认副作用是否发生 |

## 总体架构

```text
浏览器 / IDE UI
  ├── HTTP：创建 run、取消 run
  └── SSE：接收状态、模型输出、工具摘要、成本
          ↓
云端 Agent 控制面
  ├── 身份认证与授权
  ├── Session / Run 服务
  ├── Agent 编排器
  ├── 模型网关
  ├── 成本与预算服务
  ├── 事件存储与 SSE Gateway
  └── 工具请求中转（Tool Request Broker）
          ↕ 长连接
本地 Agent Runtime
  ├── workspace
  ├── read_file / edit_file / run_command
  ├── 本地 pre-tool hook
  ├── sandbox / 本地进程控制
  └── tool result 与本地摘要事件
```

## 交互式 run 与后台 job

| 类型 | 典型任务 | 上下文 | workspace 写入 | 生命周期 |
|---|---|---|---|---|
| 交互式运行（run） | 修改函数、诊断报错、读文件 | 使用当前 agent session | 可写，但持有独占锁 | 用户正在等待 |
| 后台任务（job） | 全仓扫描、PR review、架构图 | 创建时固定快照 | 默认只读 | 可脱离用户运行 |

规则：

```text
同一个 agent session
→ 同时只允许一个 active run

后台 job
→ 可以并行
→ 必须固定 workspace snapshot
→ 默认不写当前用户 workspace

后台 job 如需修改
→ 独立 clone / sandbox / branch
→ 输出 patch 或 commit
→ 用户审核后才 apply
```

## session 与 run 的关系

```text
tenant
  └── workspace
       └── agent session
            ├── messages
            ├── interactive run A
            └── interactive run B
```

同一 session 中：

```text
run A 还在运行
→ 用户提交 run B
→ 返回 session_busy
→ 用户先 cancel A 或等待 A 完成
```

不自动取消 A，也不悄悄将 B 排队追加到旧上下文，避免：

```text
文件写入冲突
模型并发编辑同一 workspace
消息顺序错乱
```

## 交互式 run 状态机

```text
QUEUED（排队）
→ RUNNING（运行中）
→ WAITING_FOR_LOCAL_RUNTIME（等待本地 runtime）
→ COMPLETED（完成）

RUNNING / WAITING
→ CANCEL_REQUESTED（收到取消）
→ CANCELLED（已停止）

RUNNING
→ BUDGET_EXHAUSTED（预算耗尽）
→ FAILED（模型、工具或系统失败）

工具执行中失联
→ TOOL_RESULT_UNKNOWN（工具结果未知）
→ 等待用户 / runtime 恢复后核对 workspace 状态
```

取消不会自动回滚已发生的副作用：

```text
edit_file 已成功
→ 用户取消
→ 后续步骤停止
→ 文件修改仍可能存在
```

## 实时事件：SSE

客户端：

```text
POST /sessions/{session_id}/runs
POST /runs/{run_id}/cancel
GET  /runs/{run_id}/events  （SSE）
```

SSE 事件：

| 事件 | 中文含义 | UI 行为 |
|---|---|---|
| `run.started` | 任务开始 | 显示“正在处理” |
| `step.started` | 新 Agent 步骤 | 显示当前步骤 |
| `model.delta` | 模型文本片段 | 流式展示文本 |
| `tool.started` | 工具开始 | 显示读取 / 编辑 / 执行状态 |
| `tool.completed` | 工具完成 | 显示成功、失败、拒绝摘要 |
| `run.usage` | 用量更新 | 显示 token、成本、耗时 |
| `run.cancel_requested` | 已收到取消 | UI 变为“正在取消” |
| `run.cancelled` | 已取消 | 显示部分结果和已执行副作用 |
| `run.completed` | 成功结束 | 显示最终答案与汇总 |
| `run.failed` | 失败 | 显示失败原因 |
| `heartbeat` | 保活 | 避免长连接被断开 |

事件需要有递增事件 ID，浏览器重连时带 `Last-Event-ID`，服务端从事件存储补发漏掉的事件。

## 登录、授权与多租户隔离

登录认证（authentication）回答：

```text
你是谁？
```

授权（authorization）回答：

```text
你能否访问这个 tenant / workspace / session / run？
```

每个请求从可信 token 得到租户上下文（tenant context）：

```text
tenant_id
user_id
roles / scopes
workspace_id
session_id / run_id
```

不能信任客户端自己传入的 `tenant_id`。

隔离必须贯穿：

```text
数据库：tenant_id + 自动查询过滤 / RLS
缓存：tenant:{tenant_id}:session:{session_id}
队列：任务携带 tenant context，Worker 显式校验
对象存储：tenant / workspace 前缀
模型上下文：不跨租户拼 Prompt 或语义缓存
向量检索：tenant / repo / commit namespace
SSE：订阅 run 前重新校验用户、tenant、workspace 权限
sandbox：按 workspace / tenant 隔离
```

共享服务进程不是天然泄露；真正危险的是全局 AgentState、漏 tenant 的缓存 key、Worker 残留上下文和未授权 SSE 订阅。

## 本地 runtime 协议

本地 runtime 主动连云端，原因是用户设备通常在 NAT / 防火墙后。

注册信息：

```text
device_id
tenant_id
user_id
workspace_id
受限设备凭证
runtime_version
capabilities
```

工具执行链路：

```text
云端模型产生 tool call
→ 云端检查 run、预算、workspace 锁、runtime 能力和云端策略
→ Tool Request 发给本地 runtime
→ 本地检查设备身份、workspace、本地 hook
→ 本地执行工具
→ Tool Result 回传云端
→ 云端继续 Agent 编排
```

云端策略和本地 hook 是两道不同边界：

```text
云端：这个 run 是否有资格请求工具
本地：这个工具是否能实际触碰本机资源
```

## runtime 失联

### 工具尚未开始

```text
RUNNING
→ WAITING_FOR_LOCAL_RUNTIME
→ 短暂等待重连，例如 30 秒
→ FAILED_RUNTIME_UNAVAILABLE
```

不允许偷偷改用云端 shell，因为这会改变 workspace、文件位置和安全语义。

### 工具可能已执行

```text
run_command 已在本机启动
→ runtime 断线
→ TOOL_RESULT_UNKNOWN
```

此时不自动重试可能有副作用的工具。恢复连接后，应由 runtime 查询真实 workspace / 进程状态，再由用户决定后续操作。

## 模型路由、预算和成本

每次模型调用前预检查：

```text
run 是否取消
workspace 锁是否有效
用户 / 租户配额是否足够
run 剩余 token / 成本预算是否足够
上下文是否超过模型限制
模型是否健康或限流
```

预算分层：

| 层级 | 中文含义 | 作用 |
|---|---|---|
| 单步预算 | 一次模型调用上限 | 防止单次异常膨胀 |
| 单次运行预算 | 一个 run 的总上限 | 防止一个任务失控 |
| 用户预算 | 用户日 / 月额度 | 防止单用户滥用 |
| 租户预算 | 企业整体额度 | 控制成本和资源公平性 |

流程：

```text
预算预检查
→ 原子预留最大可能成本
→ 调用模型
→ provider usage 返回
→ 按实际消耗结算
→ 释放未使用预留
```

预算耗尽不是普通失败：

```text
创建前不足 → REJECTED_BUDGET
运行中不足 → BUDGET_EXHAUSTED
→ 停止后续模型调用
→ 保留已执行工具、部分结果和已消耗成本
```

## Day 2 结论

在线 Coding Agent 平台的本质不是把本地 `agent.py` 放到服务器，而是把职责拆开：

```text
云端：身份、session、编排、模型、预算、事件、审计
本地：workspace、工具、hook、进程和最终资源执行
```

可靠性核心是：

```text
session 内顺序执行
后台任务快照隔离
取消不伪装为回滚
runtime 失联不自动重复副作用
预算在调用前控制
tenant context 贯穿所有存储和执行链路
```
