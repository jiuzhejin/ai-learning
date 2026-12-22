# Week 15 收口总结：Agent 工程化观测、路由与离线报告

## 一、本周主题

Week 15 从 Week 14 的 Prompt 调优进入工程化阶段，围绕本地交互式 coding agent，完成了：

```text
运行过程观测
  → 结构化事件
  → turn/session 汇总
  → JSONL 持久化
  → 模型路由与成本观测
  → Prompt Cache 观测
  → 摘要对账
  → 离线 HTML 报告
```

本周重点不是搭建生产级监控平台，而是理解 agent 的运行事实如何被记录、汇总、持久化、重新消费和展示。

## 二、每日完成情况

### Day 1：观测边界与指标设计

- 建立 `session / turn / step / tool_call` 分层；
- 设计 `model_call` 和 `tool_call` 事件；
- 区分 `succeeded`、`failed`、`blocked`、`hook_error`、`tool_error`；
- 区分 usage 缺失、成本未知和数值 0；
- 确定不把完整命令、文件内容、Prompt 和模型响应写入观测 JSONL。

核心结论：

```text
可观测性首先是语义设计，不是多打印几行日志。
```

### Day 2：turn/session 汇总与真实验证

- 增加 `turn_summary` 和 `session_summary`；
- 汇总模型调用、工具调用、token、耗时和成本状态；
- 使用固定大小的计数器，不保存所有历史事件；
- 通过真实多轮 session 验证计数和 token 加总；
- 明确单次调用耗时、turn 耗时和 session 墙钟时间的区别。

### Day 3：结构化事件本地 JSONL 持久化

- 终端继续输出 `[OBS]` 事件；
- 同一份事件写入 `week15/runs/session_<session_id>.jsonl`；
- 每行一个完整 JSON 事件，写入后 flush；
- session 退出前写入 `session_summary`；
- 文件写入失败只告警，不阻塞 agent 主流程。

### Day 4：模型选择、成本与 Prompt Cache 观测

模型选择采用明确的三种模式：

```text
default：直接调用 deepseek-chat，不额外调用 router
user：/model deepseek-chat 或 /model deepseek-reasoner，跳过 router
auto：/model auto，先由 deepseek-chat router 判断，再调用任务模型
```

设计原则：

- 用户显式选择模型优先级最高；
- 默认路径不为了判断复杂度而额外增加一次模型调用；
- auto router 只返回模型、复杂度和理由，不调用工具；
- router 调用和 task 调用分别记录 `purpose=router/task`；
- reasoner 价格未知时，成本记录为 `null`，不套用 chat 价格；
- Prompt Cache 只记录 provider 返回的 `cache_hit_tokens` / `cache_miss_tokens`；
- 没有 provider cache 字段时记录 `cache_status=unknown`。

成本公式：

```text
estimated_cost
  = input_tokens / 1,000,000 × input_price
  + output_tokens / 1,000,000 × output_price
```

当前已配置的 chat 参考价格：输入 `$0.27/1M`，输出 `$1.10/1M`。这只是本地估算，不等同于 provider 最终账单。

### Day 5：JSONL 消费与离线 HTML 面板

`summarize_jsonl.py` 支持：

- 读取一个 session JSONL；
- 输出 session、模型、工具、token 和成本摘要；
- 重算 `model_call`、`tool_call`、token 和已知成本；
- 和 `session_summary` 做基础对账。

`generate_dashboard.py` 支持：

- 输入一个 JSONL 文件或整个 `week15/runs` 目录；
- 生成 self-contained、无外部依赖的 HTML；
- 展示 sessions、turns、model calls、tool calls、成本、未知成本调用和 cache hit；
- 展示模型分布、路由来源分布、事件类型统计和 session 明细；
- 只展示聚合字段，不展示命令、文件内容、Prompt 或模型响应；
- 每次重新生成并覆盖 HTML，不向旧页面追加内容。

示例：

```bash
python3 week15/summarize_jsonl.py \
  week15/runs/session_<session_id>.jsonl

python3 week15/generate_dashboard.py \
  week15/runs/session_<session_id>.jsonl \
  --output week15/session_<session_id>.html
```

## 三、真实验证结论

已验证以下路径：

- 默认模式：只有 task `model_call`，不调用 router；
- 显式 `/model deepseek-chat`：只调用指定模型；
- 显式 `/model deepseek-reasoner`：调用 reasoner，未知成本保持 unknown；
- `/model auto`：先 router，再 task；
- 简单任务：router 选择 chat；
- 跨文件理解和架构分析：router 可以选择 reasoner；
- provider 调用失败：记录失败调用、未知成本和回滚行为；
- JSONL：可以解析、重算并对账；
- HTML：可以生成全量报告，也可以生成单 session 报告。

## 四、当前代码和文件产物

核心实现：

- `week13/mini_agent/agent.py`：模型、路由、工具、turn/session 观测、成本汇总和 JSONL sink；
- `week13/mini_agent/hooks/pre_tool_use.py`：工具执行前安全边界；
- `week15/summarize_jsonl.py`：JSONL 摘要和基础对账；
- `week15/generate_dashboard.py`：离线 HTML 报告生成器。

Week 15 笔记：

- `day1_notes.md`：观测边界和指标语义；
- `day2_notes.md`：turn/session 汇总和阶段验证；
- `day3_notes.md`：JSONL 本地持久化；
- `weekend_notes.md`：最终收口和后续边界。

运行产物：

- `week15/runs/session_<session_id>.jsonl`：每个 session 的结构化观测事件；
- `week15/dashboard.html`：根据 runs 目录生成的离线总览报告；
- `week15/session_<session_id>.html`：可按需生成的单 session 报告。

## 五、架构取舍

本周没有引入完整 observer 框架、OpenTelemetry、MQ、Metrics 服务或实时 Web 服务，因为当前学习目标是先理解：

```text
事件定义
  → 状态语义
  → 汇总口径
  → 持久化格式
  → 消费、对账和展示
```

当前实现属于轻量观测：观测代码集中在模型调用和工具调度的编排层，没有修改工具本身的核心业务语义。

## 六、明确暂缓的内容

以下内容不属于本周未完成，而是有意留到后续：

- 业务语义缓存或 embedding 语义缓存；
- provider 真实账单对接；
- 多 provider 价格配置中心；
- reasoning token、折扣和套餐价格；
- 实时 Web 服务、Metrics 平台和告警；
- MQ 投递、重试和消费幂等；
- 完整 Trace 系统。

特别注意：当前的 Prompt Cache 是 provider usage 的观测，不是业务缓存，也不会根据命中字段擅自修改成本公式。

## 七、方法论收获

1. 先定义事件语义，再决定存储和展示方式。
2. `blocked`、`failed` 和 `hook_error` 必须分开，否则无法判断责任边界。
3. `null`、未知和 0 代表不同事实，不能互相替换。
4. 本地估算成本和 provider 真实账单不是一回事。
5. session、turn、step 是不同层级，不能因为字段相似就混用。
6. 失败路径最容易暴露观测字段定义问题，因此必须主动测试失败请求。
7. 默认路径不应为了“智能”而无端增加一次模型调用。
8. 简单 JSONL 和离线 HTML 足以验证工程设计，不必过早引入生产基础设施。

## 八、Week 15 结论

Week 15 目标完成：已经从一个只能运行的本地 agent，建立了可解释、可持久化、可重算、可离线展示的运行观测闭环。

最终闭环：

```text
用户任务
  ↓
模型路由 / 模型调用 / 工具调用
  ↓
结构化事件
  ↓
turn/session 汇总
  ↓
JSONL 持久化
  ↓
成本与 Prompt Cache 观测
  ↓
命令行摘要、对账与 HTML 报告
```

Week 15 收尾，进入下一周学习。
