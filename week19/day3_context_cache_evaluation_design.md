# Week 19 Day 3：Ship 长流程 Agent 项目面试准备

> 本日目标：把 `ships` 从一个复杂的 Skill/脚本集合，整理成一段可验证、能经受追问的 AI 工程项目经历。
>
> 讨论边界：官方 Wiki 是业务定位与阶段性运行结果的参考；当前代码是实现事实；个人职责只讲自己实际参与、能深入解释和举证的部分。

## 1. 一句话定位

> Ship 是一套面向研发交付的 AI Agent 工作流系统：人确认需求边界和技术方案后，Agent 在受控边界内完成隔离开发、测试、代码审查、MR、CI/BOE 验证和提测报告。

它不只是“让模型写代码”，而是将 AI 接入完整研发交付链路。

```text
写代码
≠
研发交付

研发交付 =
需求理解 + 方案确认 + 开发 + 测试 + CR + MR + CI + 部署验证 + 报告
```

## 2. 背景：为什么需要 Ship

AI 可以提升代码编写速度，但研发人员仍要承担大量流程性工作：

```text
理解需求
→ 建分支 / 隔离环境
→ 跑测试
→ 看 CI
→ 部署验证
→ 创建 MR
→ 整理提测报告
```

真正的损耗常来自等待和上下文切换，而不是键入代码。

更难的是，不能把长交付流程简单交给一个长 Prompt：

- 对话上下文可能压缩、截断或因会话中断而丢失；
- LLM 对“当前处于哪个阶段、下一步是否允许执行”的判断不是确定性的；
- Git、MR、CI、部署、测试等工具调用会产生真实的外部副作用；
- 若重复执行或跳过步骤，风险不是回答质量差，而是错误交付。

因此，Ship 的目标不是让人完全退出，而是让人从重复流程操作者变为关键决策者：

```text
人：确认需求边界、技术方案、最终合入
Agent：在明确状态和质量门禁下推进执行
```

## 3. 项目全貌

### 3.1 六阶段交付流程

```text
Phase 1  需求分析、技术方案、人工确认
Phase 2  隔离 worktree 开发、TDD、验收矩阵
Phase 3  多角色 Code Review
Phase 4  Push、创建 MR
Phase 5  CI、BOE 部署、自动化测试、自愈
Phase 6  提测报告、通知、复盘、评测资产
```

```text
用户需求
  ↓
Phase 1：人确认方案
  ↓
Phase 2~6：Agent 自动推进
  ↓
MR / BOE 验证 / 提测报告
```

### 3.2 项目能力分层

```text
仓库认知层
  └── 仓库文档、规则、依赖与领域知识，供 Agent 按需理解

流程编排层
  └── Phase 状态机、任务依赖、恢复协议、子 Skill 返回路由

质量与安全层
  └── TDD、验收矩阵、CR、CI、覆盖率、MR、BOE 隔离

观测与改进层
  └── Dashboard、通知、Trace、复盘、Fornax 评测
```

### 3.3 当前代码的关键锚点

| 机制 | 代码 / 文档 |
|---|---|
| 主流程与 Phase 路由 | `/Users/bytedance/go/src/ships/ship/SKILL.md` |
| 状态字段权威定义 | `/Users/bytedance/go/src/ships/ship/common/references/state-schema.md` |
| 状态初始化 | `/Users/bytedance/go/src/ships/ship/common/scripts/state_init.py` |
| core/history 分层读取 | `/Users/bytedance/go/src/ships/ship/common/scripts/state_io.py` |
| 原子阶段切换 | `/Users/bytedance/go/src/ships/ship/common/scripts/phase-transition.py` |
| 任务与恢复协议 | `/Users/bytedance/go/src/ships/ship/common/references/task-protocol.md` |
| 阶段门禁 Hook | `/Users/bytedance/go/src/ships/ship/common/scripts/phase_gate.py` |
| Trace 与评测资产 | `/Users/bytedance/go/src/ships/ship/common/scripts/trace-report.py`、`fornax_eval_assets.py` |

## 4. 面试中的个人深挖主线

### 4.1 推荐归属

> 长流程 Agent 的可靠性层：持久化状态、阶段推进、中断恢复和流程门禁。

这是最适合作为个人贡献的模块，但只有确实参与设计或实现时才能用“我实现/我负责”；否则准确说“我参与设计/迭代”。

不将以下内容笼统归为个人全部贡献：完整 Ship、所有 CR 规则、所有部署系统、评测平台、团队整体运行数据。

### 4.2 核心问题

我们整个是一个多阶段长流程 Agent。

```text
方案 → 开发 → CR → MR → CI → 部署 → 测试 → 报告
```

如果只靠大模型从上下文或记忆里获取当前进度：

```text
上下文压缩 / 截断 / 会话中断
→ 关键流程信息丢失

模型对阶段的判断不确定
→ 状态错误或流程跳跃
```

典型后果：

```text
测试未完成就创建 MR
CI 已触发却再次触发
部署已有副作用却被当成未执行
子 Skill 返回后没有回到主流程
任务中断后重复执行或无法恢复
```

### 4.3 核心设计

> 将流程控制权从 LLM 中剥离，交给持久化状态机；LLM 只处理当前阶段中非确定性的理解、生成、诊断和修复。

```text
LLM
  └── 怎么完成当前步骤？

state machine + task protocol
  └── 当前在哪个阶段？下一步能做什么？是否允许推进？
```

一句话：

> LLM 负责“怎么做”，状态机负责“现在能不能做、该做哪一步”。

## 5. 深挖：状态模型与恢复机制

### 5.1 哪些信息必须是 durable facts

不把完整聊天记录当状态，而保存恢复与幂等判断所必需的事实：

```text
身份：shipping_id
流程：current_phase、phase_enter_ts
开发现场：worktree_path、branch_name
外部副作用：mr_number、push_head_sha、service_id、测试 run ID
失败与恢复：heal_history、retry_count、terminate_reason
本次运行偏好：部署、CI、自动化测试覆盖项
```

这些状态写入项目 worktree 下的 `.shipping-state.json`。

### 5.2 为什么不只用模型上下文

```text
模型上下文
  - 可被压缩、截断、切换
  - token 成本随任务增长
  - 不是事务性事实源
  - 不适合判断外部副作用是否已发生

持久化 state
  - 可跨会话恢复
  - 可由程序读取和校验
  - 保存 MR / CI / 部署等外部事实
  - 驱动确定性阶段路由
```

例如：是否创建过 MR 应读取 `mr_number` 与平台结果；不能让模型根据上一轮对话“回忆”。

### 5.3 core / history：上下文工程而非普通缓存

| 类型 | 示例 | 原因 |
|---|---|---|
| `core` | 当前 Phase、分支、MR、CI 状态、重试计数 | 决定当前能否执行及执行什么 |
| `history` | 历史决策、延期项、失败用例、部分复盘信息 | 当前步骤通常无需加载，仅在报告或诊断时读取 |

目标不是给 Agent 更多上下文，而是在每一步给足够且不过量的上下文。

### 5.4 原子写入与阶段门禁

状态更新：

```text
写入 state.tmp
→ rename 替换正式 state
→ 降低中断时读到半写 JSON 的风险
```

阶段推进：

```text
任务依赖链
→ checklist
→ Phase Gate Hook
→ 更新 current_phase
```

Phase Gate 使用 fail-open 的原因：它是流程完整性的保护层，不是安全授权边界。Hook 自身故障不应成为整个研发流程的单点故障；真正的高风险边界由工具权限、MR 审批、CI 和部署平台承担。

## 6. 质量、安全与自愈

### 6.1 质量不能只依赖生成 Agent 自己检查

Ship 用技术方案与验收矩阵作为外部参照：

```text
Phase 1 技术方案
→ Phase 2 开发 / TDD
→ Phase 3 CR 对照验证
→ CI / 测试作为可执行门禁
```

原因：生成代码的 Agent 与审查代码的 Agent 若只共享同一份代码上下文，可能共享同样的盲区。

### 6.2 自愈的边界

```text
可修复代码问题
→ 诊断、修复、验证

短暂外部失败
→ 有上限的重试

证据不足 / 不可修复 / 需求不清
→ 终止并保留原因，交还给人
```

目标不是无限自动化，而是安全地分流失败。

### 6.3 安全边界

```text
独立 worktree：不污染主工作区
MR：不直接推主分支，保留人工审批
BOE：验证不触碰线上
自愈上限：不无限循环
状态与 Trace：每一步可追溯
```

## 7. 观测与评测

评测不能只看“模型是否输出代码”，而应分层：

| 层级 | 关键问题 |
|---|---|
| 结果 | 是否完成、是否终止、MR / CI / 测试是否成功 |
| 过程 | 自愈次数、CR 回退次数、人工接管率、耗时 |
| 质量 | 覆盖率、自动化测试结果、失败类型 |
| 改进 | 失败能否回流为测试、CR 规则、仓库文档或工具约束 |

当前代码已经将完成状态、自愈次数、CR 循环、覆盖率、测试结果等构造成 Trace 与 Fornax 评测输入。

## 8. 官方参考中的项目级收益

官方 Wiki 的阶段性统计（团队级结果，不能直接说成个人结果）：

| 口径 | 结果 |
|---|---:|
| 运行周期 | 10 天 |
| 覆盖范围 | 6 个仓库、12 位参与者 |
| 需求数 | 72 个 |
| 成功率 | 94.4% |
| 产出 MR | 68 个 |
| 自愈次数 | 13 次 |
| 自主决策 | 57 次 |

材料还列举了测试覆盖提升与测试耗时优化案例。这些应被表述为“团队试运行观察到的阶段性结果”，并明确适用范围：更适合边界清晰的中小需求、Bug 修复和范围明确的重构；不适合作为线上紧急修复、需求尚未想清楚或跨团队协同很重的任务。

官方参考：<https://bytedance.larkoffice.com/wiki/K11ZwR3FGiYH6XkLYancOWhwn0b>

## 9. 三分钟项目介绍稿

> 我参与设计和实现过一个叫 Ship 的 AI 研发交付系统。它解决的不是让模型单次写代码，而是让 Agent 在受控条件下完成从需求到提测的长流程交付。
>
> 项目背景是，AI 提升编码速度之后，研发瓶颈仍然在代码之外，例如方案澄清、测试、CR、MR、CI、部署验证与提测报告。更难的是，长流程如果只靠模型上下文，很容易因为压缩、中断或注意力漂移而跳步骤、重复执行外部操作。
>
> 我重点参与的是长流程 Agent 的可靠性层。我们把交付流程建模成状态机，每个任务都有持久化 state，记录当前阶段、worktree、分支、MR、CI、部署、测试和自愈历史。模型只处理当前阶段的理解、代码生成和诊断；是否允许进入下一阶段，由 state、任务依赖、checklist 和门禁机制决定。
>
> 这样任务中断后可以基于事实恢复，而不是让模型猜；对于 CI 或测试失败，系统区分可修复问题、短暂外部失败和需要人工判断的问题，并设定上限，避免无限自愈。
>
> 在质量与观测上，开发和 CR 都以技术方案、验收矩阵、测试为外部参照；系统记录完成状态、自愈次数、CR 循环、覆盖率和测试结果，供复盘和评测使用。这个项目让我认识到，Agent 工程的核心不是写更长的 Prompt，而是让模型运行在可恢复、可验证、可观测且边界清晰的系统中。

## 10. 高频追问

### 为什么不用完整历史上下文？

完整历史会不断增长、增加 token 成本且干扰当前判断；更重要的是，它不是事务性事实存储。外部副作用必须持久化并可查询。

### 为什么不用数据库？

当前执行在本地 worktree，状态与代码现场同域，接入轻、恢复路径短。若演进到多用户云端调度，应迁移为数据库状态、租约/锁、租户隔离与集中审计。

### state 能保证不重复部署吗？

它降低重复风险，但不等于跨系统 exactly-once。当前会记录服务、MR、CI、测试等结果；下一步应引入 action journal、幂等键与外部结果对账。

### Ship 和普通 CI/CD 的差别？

CI/CD 对已经确定的代码做确定性执行；Ship 在其之前处理自然语言需求、方案、代码实现、失败诊断等不确定决策，并把确定性的执行交给状态机与既有工具链。

## 11. 后续优化方向

1. **外部副作用账本**：为 MR、部署、测试增加显式 action journal、幂等键和结果对账。
2. **更细的上下文压缩**：在 core/history 之外，引入阶段摘要、证据索引与按需回取，防止长任务状态继续膨胀。
3. **评测回流闭环**：把失败按根因分类，回流为测试、CR 规则、仓库文档和工具约束，而不止记录指标。
4. **云端演进边界**：多用户场景下，将本地 state 演进为中心化状态与租约；worktree 变为本地执行缓存，不再是唯一事实源。

## 12. 状态机、TaskList 与 Checklist

### 12.1 三者不是一个文件

```text
TaskList
    ↓ 当前调度任务

.shipping-tasks-checklist.json
    ↓ 持久化阶段完成记录

.shipping-state.json
    ↓ 全局阶段、外部副作用与恢复事实
```

| 对象 | 主要职责 | 生命周期 |
|---|---|---|
| TaskList | 当前任务的 pending / in_progress / completed、依赖和调度 | 当前 Phase 使用，完成后可清理 |
| Checklist | 本次任务每个阶段步骤是否完成的持久化证据 | 任务结束前保留 |
| State | `current_phase`、MR、CI、部署、测试、自愈等全局事实 | 整个任务生命周期 |

TaskList 是执行器的调度视图；Checklist 是 `.shipping-tasks-checklist.json` 文件；State 是 `.shipping-state.json` 文件。它们不能互相替代。

### 12.2 状态机如何运行

主循环可以抽象为：

```python
while True:
    state = read_state()
    phase = state["current_phase"]

    tasks = task_list(prefix=f"P{phase}-")
    if not tasks:
        tasks = create_tasks_from_phase_definition(phase)
        checklist_init(phase, tasks)

    task = find_first_unblocked_pending_task(tasks)
    if task:
        task_update(task, status="in_progress")
        execute_task(task, state)
        verify_task_result(task, state)
        task_update(task, status="completed")
        checklist_done(task.subject_id)
        continue

    if all_tasks_completed(tasks):
        assert checklist_all_done(phase)
        phase_gate_check(state, phase)
        phase_transition(state, next_phase(phase))
        delete_current_phase_tasks()
        continue

    resume_in_progress_or_fail()
```

核心约束是：

```text
一次只执行一个当前 Phase 下未完成且依赖满足的任务
→ 完成并验证后才回写 done=true
→ 当前 Phase 全部完成后才能转阶段
```

### 12.3 Agent 能不能知道自己在哪个阶段

能，但它是从持久化 state 中读取，而不是依赖自己的记忆：

```text
.shipping-state.json
    ↓ current_phase = 2
加载 Phase 2 定义
    ↓
读取 P2-* TaskList 和 checklist
    ↓
确定当前可执行任务
```

要区分：

```text
Agent 能读取当前阶段
≠
Agent 可以自行修改当前阶段
```

Agent 是阶段信息的消费者，不是阶段迁移的最终裁判。阶段迁移必须经过 Task 完成、Checklist 回写、Phase Gate 和统一的 `phase-transition.py`。

面试表达：

> LLM 负责“怎么做”，状态机负责“现在能不能做、该做哪一步”。

## 13. Checklist 的写入时机

### 13.1 初始化阶段

进入 Phase 时，根据 Phase 文件中的步骤创建任务：

```text
P2-2.1 创建隔离 worktree
P2-2.2 执行代码修改
P2-2.3 运行测试和质量门禁
```

对应调用逻辑由 `checklist_write.py init` 维护，初始所有步骤：

```json
{"done": false}
```

### 13.2 单个任务完成后

正常顺序是：

```text
Task: pending → in_progress
    ↓
执行实际工作
    ↓
验证代码、测试和任务产物
    ↓
Task: in_progress → completed
    ↓
checklist_write.py done P2-2.1
    ↓
Checklist: done=false → done=true
```

任务刚开始时不能把 checklist 标为完成。

```text
in_progress + done=false
```

表示“做过但不能证明做完”，恢复时必须继续或重新验证。

### 13.3 Phase 完成时

只有同时满足以下条件，才允许进入下一阶段：

```text
当前 Phase 的 TaskList 全部 completed
Checklist 中当前 Phase 全部 done=true
Phase Gate 校验通过
```

然后：

```text
phase-transition.py --to <next_phase>
```

TaskList 中的临时任务可以清理；Checklist 作为持久化执行证据保留。

## 14. 原子更新与恢复边界

### 14.1 单个文件如何原子更新

State 和 Checklist 都采用 `tmp + rename`：

```python
target = ".shipping-tasks-checklist.json"
tmp = target + ".tmp"

with open(tmp, "w") as f:
    json.dump(data, f, ensure_ascii=False, indent=2)

os.rename(tmp, target)
```

阶段切换同理：读取 state，更新 `current_phase` 和 `phase_enter_ts`，写入临时文件后 rename 替换正式 state。

这样可以避免进程在 JSON 写入中途退出，留下半个或损坏的正式文件。

### 14.2 三份记录不是一个跨文件事务

TaskList 更新和 Checklist 更新可能出现窗口不一致：

```text
TaskList 已 completed
→ 进程在 checklist_write.py 之前崩溃
→ Checklist 仍 done=false
```

也可能反过来：

```text
Checklist 已 done=true
→ TaskList 更新失败
→ TaskList 仍 in_progress
```

因此恢复时不能盲信单份记录，而要联合检查：

```text
TaskList + Checklist + State + 实际产物 / 外部平台结果
```

典型恢复规则：

| 不一致情况 | 恢复动作 |
|---|---|
| Task completed，Checklist false | 重新验证结果，验证通过后补写 checklist |
| Task in_progress，Checklist false | 继续或重新执行该 Task |
| Task pending，Checklist true | 检查实际产物，确认后修正记录 |
| Phase 已切换但上一阶段 Checklist 未完成 | 拒绝继续或进入异常恢复 |

因此要准确表述：

> 单文件更新是原子的，但 TaskList、Checklist 和 State 之间不是跨文件原子事务；一致性需要通过恢复检查和外部结果对账来保证。

## 15. 面试总结答案

> 我们把状态机、TaskList、Checklist 和全局 State 分开。状态机通过 `current_phase` 决定当前处于方案、开发、CR、MR 还是交付阶段；TaskList 负责当前阶段任务的调度、依赖和执行状态；Checklist 以 `.shipping-tasks-checklist.json` 的形式持久化每个步骤是否完成；`.shipping-state.json` 保存 MR、CI、部署和测试等外部事实。
>
> 进入 Phase 时根据 Phase 定义创建 TaskList 和 Checklist。任务开始时只标为 `in_progress`，实际工作和验证通过后标为 `completed`，再原子回写 checklist 的 `done=true`。当前 Phase 的所有任务完成后，Phase Gate 校验 checklist，最后由统一的 `phase-transition.py` 原子更新 `current_phase`。
>
> Agent 每轮能从 state 感知自己处于哪个阶段，但不能自行决定跳阶段。由于三份记录不是跨文件事务，恢复时还要联合 TaskList、Checklist、State 和实际外部结果进行对账，不能把“执行过”直接当成“完成过”。

## 16. 下一轮讨论起点

重点继续深挖：

1. `current_phase`、Task 状态、Checklist `done` 三者冲突时，谁优先、如何修复？
2. MR 创建请求发出后进程崩溃，如何通过幂等键、动作日志和 MR API 对账避免重复创建？
3. 为什么 Phase Gate 可以 fail-open，而 MR、部署和线上权限不能只靠它保护？

## 17. 外部副作用恢复：MR 创建请求崩溃场景

这是长流程 Agent 中比普通状态恢复更难的问题：本地状态和外部平台不是一个事务。

### 17.1 故障窗口

```text
Agent 发起创建 MR 请求
  ↓
平台可能已经创建 MR
  ↓
响应尚未返回 / mr_number 尚未写回 state
  ↓
进程崩溃
```

重启后可能看到：

```text
state.mr_number = ""
current_phase = 4
Task = in_progress
Checklist.done = false
```

但这不代表 MR 不存在。此时存在两个可能：

```text
请求根本没有到达平台
请求已到达平台，但响应或本地回写失败
```

这两种情况在本地状态上看起来一样。

### 17.2 正确的查询边界

Git 只能查询：

```text
branch、remote、commit、提交历史
```

MR 是代码托管平台对象，必须调用代码托管平台 API。对账条件至少包括：

```text
repo
source_branch
target_branch
push_head_sha
```

最好在创建 MR 时把 `shipping_id` 写入标题、描述、标签或自定义字段：

```text
title: [ship-20261118-a1b2] 修复权限校验
source_branch: ship/fix-auth
target_branch: main
head_sha: abc123
```

只按 source branch 查询不够，因为一个 branch 可能被复用，或者创建 MR 后 branch 又追加了新 commit。

### 17.3 恢复流程

```text
读取 state
  ↓
mr_number 已存在？
  ├── 是：查询该 MR 是否仍匹配 repo / branch / head_sha
  └── 否：进入平台侧 MR 对账
          ↓
      找到唯一匹配 MR
          → 回写 mr_number / mr_link
          → 标记动作成功
      找到多个匹配 MR
          → 暂停，人工判断
      暂时没找到
          → 退避重试，考虑平台索引延迟
      超过窗口仍没找到
          → 进入 UNKNOWN，不直接盲目创建
```

### 17.4 为什么“时间窗口过了就重新创建”不安全

错误推理是：

```text
查询不到
→ 等了一段时间
→ 认为创建失败
→ 创建新的 MR
```

但查询不到可能只是：

```text
平台已创建，但查询索引尚未更新
平台接口暂时异常
查询条件不完整
权限导致查询结果不完整
```

所以：

> 查询窗口可以决定继续重试还是进入人工处理，但不能单独证明之前的创建请求没有成功。

### 17.5 动作日志与幂等键

在发起外部请求前，先写入动作意图：

```json
{
  "action": "create_mr",
  "action_key": "ship-20261118-a1b2:create-mr:abc123",
  "repo": "paas_integration",
  "source_branch": "ship/fix-auth",
  "target_branch": "main",
  "head_sha": "abc123",
  "status": "prepared"
}
```

然后执行：

```text
写 action intent
  ↓
查询已有 MR
  ↓
没有则使用 action_key 发起创建
  ↓
收到结果后写 mr_number
  ↓
action status = succeeded
```

如果平台支持幂等键，恢复时使用同一个 `action_key` 重试，平台应返回同一个创建结果，而不是再创建一个 MR。

### 17.6 平台不支持幂等键怎么办

不能声称本地 state 能提供跨系统 exactly-once。更保守的处理是：

```text
多次平台查询 / 退避重试
  ↓
仍无法确定
  ↓
标记 CREATE_MR_UNKNOWN
  ↓
暂停自动创建，交给人工确认或专门对账流程
```

可以根据业务风险制定“允许极低概率重复”的策略，但不能把“时间过去了”当成技术证明。

### 17.7 面试回答

> 我会先读本地 state，但不会把 `mr_number` 为空当成 MR 不存在，因为创建请求可能已经到达平台，只是在响应和回写 state 前进程崩溃。Git 不能查询 MR，我会调用代码托管平台 API，根据 repo、源分支、目标分支、push 后的 head commit，以及最好写入 MR 描述或标签的 shipping_id 做结果对账。
>
> 如果找到唯一匹配的 MR，就把编号和链接回写 state，继续当前流程。如果暂时查不到，会先按退避策略重试，因为平台可能有索引延迟。但超过查询窗口后，仍然不能直接判断创建失败；平台支持幂等键时，用相同 action key 重试，否则将任务标记为外部结果未知，暂停自动创建并交给人工或对账流程。
>
> 这个问题本质上是跨系统一致性问题。本地 state 的原子写入只能保证本地文件不损坏，不能保证本地 state 和 MR 平台原子一致，因此需要动作日志、幂等键和结果对账。

关键原则：

```text
概率判断可以用于告警优先级
不能直接用于外部副作用决策
```
