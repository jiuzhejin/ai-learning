# Week 19 收口：AI Agent 与 Code Review 系统设计

## 本周定位

Week 19 不开发新的线上产品，而是把已有两个项目推演为真实服务：

```text
Evidence-Grounded AI Code Review
Reliable Local Coding Agent
```

目标不是背云产品名词，而是能回答：

```text
需求是什么？
为什么这样拆架构？
大 PR、成本、安全、失败、租户和版本更新怎么处理？
哪些地方必须正确，哪些地方可以优化？
```

## 一、最重要的系统设计原则

```text
正确性优先于优化

commit 是结果发布的强边界
hash / AST 是计算复用的优化条件

模型给建议
本地策略决定是否执行、是否写回、是否影响 merge

确定性代码事实优先
RAG 只补业务背景，不替代 AST

失败不只有成功 / 失败
还要保存“结果未知”
```

## 二、在线 AI Code Review V1

### 产品边界

```text
支持：
- Python PR / MR
- 自动触发 + 手动触发
- correctness、security、regression
- P0 / P1 优先
- 异步审查、PR summary / inline comment

默认不支持：
- 多语言
- 完整调用图
- 全仓扫描
- 自动修复、自动合并
- 多 Git 平台
- 全仓 RAG
- 用 LLM finding 直接阻塞 merge
```

### 触发和版本

```text
自动：PR 创建 / 更新 webhook
手动：用户主动重新审查，可选择 standard / thorough

review_run 身份：
repo_id + pr_id + head_commit_sha + review_config_version
```

PR 连续 push 使用最新版本优先（latest-wins）：

```text
旧 commit 结果：保留历史、成本和审计
旧 commit finding：不能直接写回当前 PR
最新 commit：创建新的 review run
```

### 高层架构

```text
Git 平台
  ↓ webhook
Webhook 接收服务
  ↓ 验签、幂等、防抖
审查批次服务 + 数据库
  ↓
任务队列
  ↓
Review Worker
  ├── 上下文服务
  ├── 风险策略
  ├── 模型网关
  └── finding 校验
  ↓
评论发布服务
  ↓
Git PR / MR
```

### 数据模型

| 表 / 实体 | 中文含义 | 关键作用 |
|---|---|---|
| `review_run` | 审查批次 | 绑定 PR、commit、配置、整体状态和覆盖状态 |
| `review_task` | 审查任务 | 审一个函数 / 文件 / 跨文件 group，可独立重试、计费或复用 |
| `finding` | 问题报告 | 一条具体问题，有证据、优先级、评论和人工处理状态 |
| `review_result_cache` | 审查结果缓存 | 相同代码和上下文的模型结果复用 |

关系：

```text
review_run
→ 多个 review_task
→ 每个 task 多个 finding

task 通过 run_id 间接绑定 commit
```

### 大 PR、预算与覆盖状态

```text
PR
→ 拆为 review unit（审查单元）
→ P0 / P1 / P2 排序
→ 按 token、模型调用次数、deadline 调度
```

| 优先级 | 含义 | 处理 |
|---|---|---|
| P0 | 权限、schema、公开接口、高扇出等风险信号 | 必须优先审，可触发跨文件审查 |
| P1 | 普通业务逻辑、correctness / regression | 默认审查 |
| P2 | 文档、格式、低价值建议 | 默认跳过或低优先级 |

预算不足时不能静默漏审，应返回：

```text
coverage_status = partial
reviewed_units = 已审数量
skipped_units = 未审数量
skip_reason = 预算 / deadline / 策略原因
```

### P0 与 merge gate

```text
确定性 P0：
secret、明确危险 migration、禁止依赖
→ 可作为 merge gate

LLM P0：
证据完整的高风险 finding
→ 默认人工确认
→ 不直接阻塞 merge

人工 override：
记录用户、理由、时间
```

## 三、上下文、缓存与评估

### 上下文优先级

```text
1. AST / diff / 直接调用方 / route / guard
   → 代码确定性事实

2. API 契约、IDL、配置规范、测试
   → 契约证据

3. RAG：业务文档、历史事故、相似问题
   → 补充背景，不能单独定罪
```

Code Review MVP 默认不用 RAG。

### 三类缓存

| 缓存 | 缓存什么 | 何时失效 |
|---|---|---|
| 代码快照 / AST 缓存 | 文件、AST、import、调用关系 | commit 变化 |
| 审查上下文缓存 | before / after、caller、route、guard | commit 或上下文需求变化 |
| 模型 finding 缓存 | 某模型、Prompt、温度下的结果 | Prompt、模型、温度、策略变化 |

口诀：

```text
代码快照缓存事实
审查上下文缓存证据
模型 finding 缓存判断
```

### 评估

```text
上下文质量：应有 caller / guard 是否被收集？
finding 质量：正例命中、负例弃权是否正确？
系统质量：token、成本、延迟、失败率、coverage
用户价值：开发者确认、修复、误报反馈
```

升级 Prompt / 模型 / 上下文算法前：

```text
关键 security case 不退化
正例命中不下降
负例误报不上升
token 和 P95 延迟不超过预算
```

## 四、混合式 Coding Agent 平台

### 控制面和执行面

```text
云端控制面：
身份、session、run、Agent 编排、模型、预算、事件、审计

本地执行面：
workspace、文件、Git、shell、本地 hook、进程控制
```

关键原则：

```text
云端决定 Agent 流程
本地决定是否允许触碰本机资源
```

### session、run、后台 job

| 类型 | 上下文 | workspace | 规则 |
|---|---|---|---|
| 交互式 run | 当前 session | 可写 | 一个 session 同时只允许一个 active run |
| 后台 job | 创建时固定快照 | 默认只读 | 可并行，写操作必须进入独立 branch / sandbox |

### 实时交互

```text
POST 创建 run
POST cancel run
SSE 订阅 run 事件
```

关键 SSE 事件：

```text
run.started
step.started
model.delta
tool.started
tool.completed
run.usage
run.completed / run.failed / run.cancelled
```

取消不等于副作用回滚。

### 本地 runtime 失联

```text
工具未开始：
WAITING_FOR_LOCAL_RUNTIME
→ 短暂等待
→ FAILED_RUNTIME_UNAVAILABLE

工具可能已执行：
TOOL_RESULT_UNKNOWN
→ 不自动重试 edit / shell
→ 重连后查询真实 workspace 状态
```

## 五、多租户、认证与安全

```text
认证：用户是谁？
授权：用户能否访问这个 tenant / workspace / run？
隔离：tenant_id 贯穿数据库、缓存、队列、对象存储、模型上下文、SSE、sandbox
```

不能信任客户端自己传的 tenant_id。

缓存 key 必须带租户，例如：

```text
tenant:{tenant_id}:session:{session_id}
```

本地 runtime 使用受限设备身份，不直接复用网页登录 token。

## 六、可靠性、结果未知与幂等

### 模型结果未知

```text
模型请求超时
≠
模型一定没执行

状态：MODEL_RESULT_UNKNOWN
→ 不盲目重试
→ 预留额度不立即释放
→ 用户重试创建新 attempt
```

### 外部评论超时

```text
创建 Git comment 超时
→ COMMENT_DELIVERY_UNKNOWN
→ 按 finding_id 查询是否已创建
→ 找到则绑定 comment_id
→ 确认没有才重试
```

使用：

```text
本地唯一约束
+ Worker lease
+ finding 隐藏标记
```

避免重复评论。

## 七、队列调度与公平性

```text
全局任务队列
+ 每租户并发上限
+ 每仓库并发上限
+ 按租户轮询
+ 风险优先级
+ 预算准入
```

不能让一个租户的大 PR 或手动 thorough 审查占满所有 Worker。

排序原则：

```text
P0 风险信号
→ 手动 standard
→ 自动 P1
→ 手动 thorough（预算允许）
→ 自动 Layer 2 / P2
```

## 八、面试答题顺序

```text
1. 先澄清触发、规模、成本、数据敏感性、是否阻塞、语言范围
2. 定义 V1：Python、自动 + 手动、P0 / P1、默认非阻塞
3. 画 webhook → queue → worker → model → validate → PR 的主链路
4. 说明 review_run / task / finding / cache
5. 处理大 PR、上下文、成本和 coverage
6. 处理多租户、权限和敏感代码
7. 处理重复 webhook、超时、结果未知、评论幂等
8. 说明评估、灰度和回滚
```

## Week 19 最终结论

系统设计不是堆组件名，而是给每个不确定性一个明确边界：

```text
旧 commit 不能写回新 PR
模型建议不能直接决定 merge
RAG 不能替代代码事实
副作用未知不能自动重试
预算未知不能立即释放
找不到 caller 不等于安全
用户反馈不等于真实标签
```

这套设计可以直接用于 AI Engineer、AI Backend 和 Backend 系统设计面试。
