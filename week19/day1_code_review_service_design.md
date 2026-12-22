# Week 19 Day 1：在线 AI Code Review 服务设计

## 题目

> 设计一个企业级 AI Code Review 服务。

它是 Week 17 本地快照审查器的在线化推演，不是重新实现本地 CLI。

~~~text
PR / MR 事件
→ 异步审查任务
→ 上下文与风险分析
→ LLM 审查
→ finding 校验
→ 写回 PR summary / inline comment
~~~

## 阅读约定：中文含义优先

本文首次出现概念时使用：

```text
中文含义（英文术语 / 字段名）
```

| 中文含义 | 英文术语 / 字段 | 这份设计里具体指什么 |
|---|---|---|
| 审查批次 | review run | 针对某个仓库、某个 PR、某个 commit 发起的一次完整 AI 审查 |
| 审查单元 | review unit | 一个可独立交给模型审查的最小代码变更块，例如一个变更函数及其上下文 |
| 审查任务 | review task | 后台 Worker 执行一个审查单元的异步任务 |
| 审查证据 | evidence | 模型判断问题时可引用的真实代码、调用方、入口或 guard 定义 |
| 证据位置 | evidence locations | 一条问题报告关联的文件和行号，例如 `handler.py:42`，用于证明问题不是模型编造 |
| 覆盖状态 | coverage status | 本次 PR 哪些审查单元已审、哪些因预算或超时没有审 |
| 被新版本取代 | superseded | 任务审的是旧 commit，PR 已 push 新 commit，因此结果只留历史、不写回 PR |
| 风险信号 | risk signal | 本地规则识别出的“值得加深审查”的原因，不等于已经发现 bug |
| 硬信号 | hard signal | 命中即升级跨文件审查的明确高风险变化，例如权限、数据库 schema、公开接口 |
| 软信号 | soft signal | 文件多、调用方多、控制流变化等可累计的复杂度提示 |

## 产品定位

V1 是 non-blocking reviewer：

```text
AI 给开发者提供高置信度建议
≠
AI 自动阻塞 merge
```

原因：模型可能误报、漏报、超时或不可用。V1 的价值是提高 review 信号质量，不是替代 CI 或审批。

## 核心需求

### 功能

- 接收 PR created / updated 事件；
- 获取 diff 与当前 commit 对应的代码快照；
- 选择审查层级、创建异步任务；
- 产生并校验 finding；
- 将最新 commit 的结果写回 PR；
- 保存历史审查、模型版本、成本和状态。

### 非功能

```text
高 precision：宁可少报，不制造大量评论噪声
不阻塞：模型故障不影响原有 CI / merge
可追溯：结果必须绑定 commit、配置和模型版本
幂等：重复 webhook 不重复评论
成本受控：大 PR / 重复 push 不能无限扩张
安全隔离：代码和 review 配置按 repo / tenant 边界处理
```

## 审查任务身份

一次审查不是只用 PR 编号，而是：

```text
repo_id
+ pr_id
+ head_commit_sha
+ review_config_version
= review run
```

原因：同一个 PR 会持续 push；不同 commit 的 finding 不能混在一起。

## 最新版本优先（latest-wins）策略

```text
commit A → task A
commit B → task B
commit C → task C
```

策略：

- 旧任务允许收尾，保留成本、失败和评估记录；
- 只有 `head_commit_sha` 仍等于任务创建时 commit 的结果，才允许写回 PR；
- 旧任务结果标记为“被新版本取代”（`superseded`），不新增过期评论。

这比强制取消更现实：provider 请求可能已经发出，取消未必能消除成本；历史记录也有助于排障和模型评估。

## 任务状态机

```text
CREATED
→ CONTEXT_COLLECTING
→ RISK_ANALYZING
→ REVIEWING
→ VALIDATING
→ COMPLETED

任意尚未完成状态
→ SUPERSEDED（发现 PR head 已更新）

任意调用 / 解析失败
→ FAILED
```

写回动作额外检查：

```text
task.head_commit_sha == current_pr.head_commit_sha
```

不满足则不写回。

## 三层审查策略

```text
第 0 层（Layer 0）：本地确定性风险分析
第 1 层（Layer 1）：默认的文件 / 函数级 LLM 审查
第 2 层（Layer 2）：条件触发的跨文件 LLM 审查
```

### Layer 0：默认必做

本地解析 diff、AST、直接 consumers、入口、变更规模和风险信号，不调用模型。

### Layer 1：默认必做

复用 Week 17 的证据驱动模式：

```text
changed symbol
+ consumers / entry / guard contract
→ LLM finding
→ 本地坐标和证据校验
```

### Layer 2：条件触发

只在硬信号或软信号阈值满足时增加跨文件审查。普通小 PR 不因为“成本低”而默认多跑一次模型；多一层模型也会增加重复 finding（问题报告）、误报和等待时间。

## 高风险跨契约变更

硬信号（Hard signal），命中任一个即触发第 2 层：

```text
HTTP / RPC / webhook / CLI 接口变化
DB schema / migration / 消息 schema 变化
auth / permission / tenant / middleware 变化
删除 / 资金 / 敏感数据域变化
feature flag、默认值、timeout、retry、限流等运行配置变化
高扇出公共函数的契约变化
```

这些不是“文件路径多”，而是生产者、消费者、权限、数据或运行环境之间的约定发生变化。

## 软信号

软信号只决定是否值得多跑第 2 层，不直接判定 bug（程序错误）。

| 信号 | 本地判断 | 分值 |
|---|---|---:|
| 文件规模 | changed files ≥ 5 | +1 |
| 行数规模 | changed lines ≥ 200 | +1 |
| 变更单元 | changed symbols ≥ 5 | +1 |
| 模块扩散 | 前两级目录模块 ≥ 3 | +1 |
| 依赖扇出 | changed symbol 有 2～4 个 consumers | +1 |
| 调用链耦合 | 多个 changed symbols 存在直接调用边 | +1 |
| 控制流变化 | if / try / except / raise / return 结构变化 | +1 |

策略：

```text
任一硬信号（Hard signal）→ 第 2 层
否则软信号分数（soft_score）≥ 2 → 第 2 层
否则 → 第 0 层 + 第 1 层
```

每个信号都必须记录原因，例如：

```json
{
  "name": "many_consumers",
  "value": 3,
  "score": 1,
  "reason": "service.find_user 被 3 个当前函数直接调用"
}
```

风险触发器可偏 recall；最终 finding 必须偏 precision。

## 大 PR：审查单元、预算与覆盖状态

大 PR 不能把所有 diff 一次塞给模型。系统先将 PR 拆成审查单元（review unit）：

```text
文件
→ 变更函数 / diff hunk
→ 一个审查单元
```

每个审查单元默认携带：

```text
变更函数的 before / after
直接调用方
入口证据
必要 guard / contract 证据
```

按优先级调度：

| 优先级 | 中文含义 | 典型内容 |
|---|---|---|
| P0 | 必须优先审 | 硬信号、权限、schema、公开接口、高扇出函数 |
| P1 | 正常审 | 普通业务逻辑变更、有直接调用方的函数 |
| P2 | 低优先级 | 文档、格式化、lockfile、生成文件、纯测试变更 |

每个 PR 有明确预算，例如：

```text
最多 40 个审查单元
最多 80k 输入 token
最多 20 次模型调用
最多 5 分钟墙钟时间
```

预算不足时按 P0 → P1 → P2 截断，但不能静默漏审。结果必须包含覆盖状态（coverage status）：

```json
{
  "coverage_status": "partial",
  "reviewed_units": 32,
  "skipped_units": 18,
  "skip_reason": "review_budget_exhausted"
}
```

## 上下文不足：上下文阶梯

证据不足时不直接把整个仓库交给模型，而是按最小必要上下文逐级补充：

```text
第 1 级：diff hunk + 变更函数
第 2 级：同函数完整源码 + 直接调用方 + 入口证据
第 3 级：直接 dependency contract，例如被删除 guard 的定义
第 4 级：仅对高风险单元补有限跨文件调用方 / schema / config
```

每次升级必须能回答：

```text
为什么需要补这个上下文？
它和当前 finding 假设的因果关系是什么？
```

若补足直接证据后仍无法证明影响：

```text
不报 finding
```

## 延迟与并发

Webhook（回调入口）只做：

```text
验签
记录事件
创建审查批次
投递队列
快速返回 2xx
```

模型调用在后台 Worker 中并行执行。系统按 tenant / repo 设置并发上限，避免一个仓库的大 PR 占满全部模型容量。

达到 deadline（例如 5 分钟）时：

```text
先输出已完成的 P0 / P1 结果
标记 coverage=partial 或 timed_out
不让尾部慢任务拖住整个 PR
```

## 仓库配置

通用平台不硬编码所有仓库目录含义。每个仓库可声明：

```yaml
risk_paths:
  auth: ["auth/**", "permission/**", "middleware/**"]
  schema: ["migrations/**", "schema/**", "models/**"]
  config: ["config/**", "flags/**"]

public_contracts:
  - "api/**"
  - "idl/**"
  - "openapi/**"
```

配置提供业务语义；通用规则提供规模、扩散和依赖关系判断。

## Day 1 结论

在线 Code Review 服务的关键不是“收到 webhook 后调模型”，而是：

```text
以 commit 为身份
以 latest-wins 处理重复 push
以异步任务隔离模型延迟
以 Layer 0 风险信号决定审查深度
以本地证据校验控制最终 finding
```

Day 2 将切换到 Reliable Coding Agent 平台设计，练习 session、工具安全、模型路由和成本控制的在线化。
