# Week 20 Day 1：aPaaS Data Oncall 诊断助手模拟面试

## 项目定位

> 面向 aPaaS Data Oncall 的证据驱动诊断助手。

它不是泛泛的聊天机器人，也不以“自动回答所有问题”为目标。核心是把资深 Oncall 在日志、代码、元数据、数据库、配置和历史案例之间的排障方法，沉淀为可路由、可执行、可验证、可回归的 Agent 流程。

## 90 秒项目介绍

> 我做的是一个面向 aPaaS Data Oncall 的证据驱动诊断助手。背景是 Data 平台的用户问题输入非常碎，可能只有一句“保存失败”、一个 LogID、工作流实例、截图、录屏链接或一段原始日志；而人工排障又需要在日志、代码、元数据、数据库、配置和历史案例之间切换，比较依赖资深 Oncall 的经验。  
>  
> 我把这个助手拆成分诊、取证、验证和交付四个阶段。分诊阶段根据输入路由：产品机制问题走知识库和最小代码验证；有 LogID、实例 ID 或日志线索的问题进入请求链追踪；慢 SQL、锁、连接超时等信号才调用数据库性能诊断；对象、字段、namespace 等事实问题再查元数据；数据库 Schema 发布问题则走专用发布诊断。  
>  
> 项目最核心的设计是同请求证据链约束。模型不能拿历史工单、相似错误或代码命中直接当根因结论；根因必须来自当前请求的原始日志，或者从当前请求恢复出的 request_id、subrequest、trace ID。如果链路断了，系统只能输出 blocker 和下一步需要的最小证据。代码和历史案例只能辅助解释，不能代替当前请求事实。  
>  
> 工程上，我把确定性的动作封装为脚本和专项 Skill，例如鉴权预检和无头登录恢复、LogID 查询、录屏网络请求解析、元数据查询和性能诊断；模型负责分诊、选择下一步证据和组织结论。对非 Data 域问题，系统会输出可转交的下游服务、handler、实例线索和失败类型。  
>  
> 这个项目的价值不是自动回答所有问题，而是把 Data Oncall 的经验做成可复用、可测试的流程，降低首诊和跨团队转交中的误归因风险。

## 项目中已核对的真实机制

| 能力 | 项目中的真实机制 |
|---|---|
| 分诊 | 语义快路径、tracing 路径、blocker 路径 |
| 同请求证据 | 没有同请求 evidence 不允许输出 root cause |
| 断链处理 | LogID / x-tt-logid 断链必须输出 blocker |
| wrapper 处理 | 有 downstream pivot 必须继续下钻 |
| 工作元组 | site、vregion、PSM、LogID、request_id、sub_request / xTraceID、tenant、namespace 等 |
| 专项路由 | 性能、元数据、Schema 发布、错误巡检等 Skill 分工 |
| 脚本化动作 | preflight、鉴权恢复、LogID 查询、录屏网络请求提取、历史检索 |
| 质量保障 | 有 LogID、instance_id、截图、wrapper、断链、非本域、语义快路径等 Eval |

## LogID 与请求链

面试主路径：

```text
用户 / 技术支持提供 x-tt-logid 或 request_id
→ 查询原始日志
→ 恢复 request_id / SUB_REQUEST_ID / xTraceID
→ 跨 PSM 沿同一请求链下钻
→ 定位真实失败服务和具体 handler
→ 用代码 / metadata / DB 按需验证
```

表达重点：

```text
LogID 是跨多个 PSM 串联同一请求链的主关联入口。
它不是根因本身；需要继续从当前日志恢复下游身份并下钻。
```

没有 LogID 时，不要在首次介绍中展开 instance_id、截图和录屏细节。只说明：

> 如果缺少 LogID，助手会尝试从其他 artifact 恢复可追踪请求身份；恢复不了就明确 blocker，而不是猜根因。

## 用户入口、Skill 与 OpenClaw 的边界

Data 诊断能力本身是一个可复用 Skill，不是单独的 Web 服务或飞书机器人：

```text
用户对话入口
→ Agent Runtime
→ Skill 路由
→ apaas-data-troubleshoot
→ 脚本 / CLI / 专项 Skill
→ 诊断结果回到原入口
```

当前源码可证实：

```text
- `apaas-data-troubleshoot` 有 Agent manifest，声明显示名、简介和默认触发 Prompt；
- `paas-skills` README 声明 Skill 可供 Claude Code、Codex、OpenClaw 等 Runtime 加载；
- 主 Skill、脚本、专项 Skill 和 Evals 都在当前仓库中。
```

当前源码不能单独证实：

```text
- Data Skill 已经部署到本机 OpenClaw；
- Data Skill 已经接通生产飞书机器人；
- 某个飞书消息一定会自动路由到该 Skill。
```

原因：当前 `master` 中 README 仍提到 OpenClaw 安装 / bootstrap，但对应 `openclaw/` 和安装器目录已不存在；本机也未发现 `~/.openclaw/` 安装目录。Git 历史里曾有：

```text
飞书外部入口
→ OpenClaw main agent
→ 自动路由到 miaoda-skill-dev
```

的研发专用 bootstrap，但该资产已从当前 master 删除，且目标是 `miaoda-skill-dev`，不是 Data Oncall 生产入口。

面试中安全表述：

> Data 诊断能力以 Skill 形式封装，可被 Agent Runtime 加载；用户通过接入 Runtime 的对话入口提交 LogID、错误描述或其他排障材料，Runtime 触发诊断流程。具体渠道可以是飞书机器人等消息适配层，但是否已接通生产渠道需要以实际部署证据为准。

## 高频追问与回答要点

### 1. 用户只说“保存失败”，没有 LogID

```text
走 blocker 路径。
阻断根因判断，不查历史、不做同时间窗相似日志搜索、不查 DB。
索要最小证据：x-tt-logid / request_id，或 instance_id、含响应头截图、录屏 bookmark。
```

### 2. wrapper error 和真实根因

```text
上游“保存失败 / 参数异常”是 wrapper，不能直接当根因。
存在 downstream SUB_REQUEST_ID 时必须继续下钻。
下游 PSM 属于 Data：查稳定 handler / validator，再按需查 metadata 或 DB。
下游 PSM 不属于 Data：带 PSM、handler / endpoint、错误行、failure class 等最小证据转交。
```

### 3. 为什么不每次都查数据库

```text
参数校验、业务 validator、权限问题，日志和代码已能解释时，DB 查询不会改变结论。
只有日志出现 SQL、sql_cost、慢查询、锁等待、连接池耗尽、DB 错误码等信号，才进入性能 / DB 专项。
API timeout 不等于数据库慢，必须先区分网关、RPC、下游和 DB 层。
```

### 4. 如何证明 Agent 没有乱猜

```text
Prompt 不是唯一保障。
把分诊、工具调用、同请求 evidence、blocker、最终输出做成可测试行为契约。
root_cause 输出必须带当前请求链上的 LogID / request_id / subrequest / PSM / 证据引用。
本地逻辑校验同请求身份；没有则降级为 blocker。
人工标注确认真实根因和归属，confirmed bad case 脱敏后加入 Eval。
```

## Eval 设计

每个 case 检查：

```text
输入 artifact
预期 route
必须 / 禁止工具调用
是否允许 root cause
最终回答必须包含 / 禁止包含的内容
```

最重要的负例：

```text
只有 wrapper symptom
LogID 断链
同时间窗相似日志
历史案例相似但非当前请求
有 downstream pivot 却停在上游
非 Data 下游
纯产品语义问题却乱查日志 / DB
```

关键指标：

| 指标 | 含义 |
|---|---|
| 无证据根因率 | 输出 root cause 但无同请求证据链，目标接近 0 |
| 断链 blocker 正确率 | 证据不足时是否正确停止、不乱猜 |
| wrapper 停止率 | 有 downstream pivot 却停在 wrapper 层的比例，越低越好 |
| 误归因率 | Agent 结论与人工 / 最终工单结论不一致的比例 |
| 转交打回率 | 下游因证据不完整而退回的比例 |
| 无效工具调用率 | 不会改变结论的 DB / TCC / 历史查询比例 |

## 面试表述注意事项

### 应该说

```text
技术支持 / 客户支持同学，不说 TS
同请求证据链，不说“模型根据经验判断”
LogID 是跨 PSM 请求链入口
历史案例和代码只辅助，不代替当前请求证据
以真实数据为准的人力收益
```

### 避免说

```text
所有请求都有 LogID
截图 / 录屏一定能恢复链路
所有 P0 都由模型自动阻塞
模型永远不会幻觉
提升了 X%，除非有统一、可复核的数据口径
```

## Day 1 总结

这个项目最有价值的表达不是“接了日志和知识库”，而是：

```text
把 Oncall 排障变成：
分诊
→ 同请求取证
→ 按需验证
→ 可归属、可转交、可回归的交付

当证据不足时，系统正确的能力是停止和索要最小证据，
而不是生成一个看似合理的根因。
```
