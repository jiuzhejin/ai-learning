# Day 1：工具与协议边界

**一句话：** 周11第一步不是读产品源码，而是查“工具调用和确认边界到底落在哪一层”。这一天拿到的证据比预期扎实：TRAE CLI 本机配置里，**工具生命周期和确认审批都是显式的、独立于模型的协议层机制**，不是 prompt 里临时约定的。

> 证据来源：本机 `~/.trae/traecli.toml`、`~/.trae/traecli.yaml`、`~/.trae/hooks.json`（2026-07-13 实际读取）。凡标“证据”的，均可在这些文件里直接核对；凡标“假设”的，是行为推断，未在配置里证实。

---

## 一、待验证的问题（来自 week11_questions.md）

- **Q2**：agent 的工具调用边界在哪里？读文件、搜索、执行命令、改文件是否分成不同工具？失败重试、超时、确认边界在哪一层实现？
- **Q7**：确认边界是在工具层，还是产品策略层？危险命令确认由谁触发？文件写入 / 删除 / 运行命令的确认逻辑是否一致？

---

## 二、证据：确认边界是配置驱动的独立协议层

`traecli.toml` 顶部有两行全局策略：

```
approval_policy = "on-request"
approvals_reviewer = "auto_review"
```

**能直接写的结论：**

1. 确认边界**不是**模型每次临时决定的，而是有一个**全局审批策略开关**（`approval_policy`）。当前值 `on-request` 表示“按需请求确认”，说明存在一个统一的、可配置的确认闸门。
2. `approvals_reviewer = "auto_review"` 说明审批环节本身还能被一个 reviewer 组件接管，即“确认”这件事有独立的处理角色，而不是纯 UI 弹窗。

这直接回答了 **Q7 的一半**：确认边界**首先是产品/策略层的机制**（一个全局 policy），而不是每个工具各自实现。

---

## 三、证据：工具调用有独立的生命周期事件层

`hooks.json`（version 1）里注册了 6 类事件；`traecli.yaml` 里注册的 Flux Island hook 覆盖了更完整的一组：

| 事件 | 含义（可核对） |
|---|---|
| `session_start` / `session_end` | 会话生命周期 |
| `user_prompt_submit` | 用户输入进入系统的钩子点 |
| `pre_tool_use` | **工具调用前** |
| `post_tool_use` | **工具调用后** |
| `post_tool_use_failure` | **工具调用失败** |
| `permission_request`（`timeout: 86400`） | **确认/授权请求**，独立事件 |
| `stop` | 一轮结束 |
| `subagent_start` / `subagent_stop` | 子 agent 生命周期 |
| `notification` | 通知 |

**能直接写的结论：**

1. **工具调用是被“框住”的**：存在明确的 `pre_tool_use` / `post_tool_use` / `post_tool_use_failure` 三段式钩子。这说明“调用工具”在系统里是一个有边界、有前后拦截点的动作，而不是模型输出的自由文本。→ 回答 **Q2**：工具调用确实有统一的中间层，失败也有专门的 `post_tool_use_failure` 事件通道。
2. **确认是独立事件，且超时极长**：`permission_request` 是和工具事件并列的一等事件，`timeout: 86400`（24 小时）——说明系统会真的停下来等人确认，确认不是走一次普通工具调用糊弄过去的。→ 补上 **Q7 的另一半**：确认闸门在工具生命周期里有专门的事件位。
3. **子 agent 有独立生命周期**：`subagent_start` / `subagent_stop` 存在，说明“派生子任务”也是被显式管理的一层，而非隐式递归。

---

## 四、证据：钩子/生命周期是跨插件共享的同一套接口

`traecli.toml` 的 `[hooks.state.*]` 段里，来自三个不同来源的 hook 都挂在**同一批事件名**上：

- 本机 `~/.trae/hooks.json` 与 `~/.trae/traecli.toml`
- 插件 `ai-contribution@traex-bd-plugins`（挂 `pre_tool_use` / `stop` / `user_prompt_submit`）
- 插件 `lark-cli-harness@...`（挂 `pre_tool_use` / `session_start` / `stop`）

**能直接写的结论：** 工具生命周期事件是一套**对外开放的、多来源共享的协议**。不同插件不是各写各的拦截逻辑，而是复用同一批事件名接入。这是周10“同底座 + 不同外壳”假设的一个**正向证据点**：至少在 hook 协议这一层，底座是统一且共享的。

---

## 四点五、跨 CLI 对比：事件是作者设计的，不是通用标准

延伸问题：这些事件是所有 CLI 固定统一的吗？实测本机 `~/.claude/settings.json` 与 TRAE `traecli.toml` 并排对比：

| 事件 | .claude | TRAE CLI |
|---|---|---|
| SessionStart / SessionEnd | ✅ | ✅ |
| UserPromptSubmit | ✅ | ✅ |
| PreToolUse / PostToolUse | ✅ | ✅ |
| PostToolUseFailure | ✅ | ✅ |
| PermissionRequest | ✅ | ✅ |
| Stop | ✅ | ✅ |
| SubagentStart / SubagentStop | ✅ | ✅ |
| Notification | ✅ | ✅ |
| PreCompact | ✅ | ✅ |
| **StopFailure** | ✅ | ❌ |
| **PostCompact** | ❌ | ✅ |

**能直接写的结论：**

1. **事件在单个 CLI 内固定，由该 CLI 作者设计；跨 CLI 不同。** 使用者/插件作者只能挂到已暴露的事件名上，不能新增节点。
2. **血缘相近的 CLI 会高度趋同。** TRAE 与 Claude Code 事件重合度约 90%，坐实“TRAE 的 hook 模型对齐了 Claude Code”。趋同机制不是统一标准，而是**后来者兼容前者的协议**。
3. **差异恰好落在“边缘阶段切分”上**（`.claude` 有 `StopFailure`，TRAE 有 `PostCompact`），这正是“作者设计”的直接证据——同一协议家族，各家在失败处理 / 上下文压缩阶段的粒度上微调。

---

## 五、这一天回答了周10哪些问题

### 从假设升级为“有证据”的

- **确认边界在产品/策略层有明确落点**（`approval_policy` + `permission_request` 事件），不是每个工具各自拍脑袋。→ Q7 基本落地。
- **工具调用是被生命周期钩子框住的独立动作**，且失败有专门通道。→ Q2 的“边界”部分落地。
- **hook 协议是多来源共享的统一接口**，支持周10“统一底座”的方向。
- **工具是具名、细分的。** 实测 `~/.claude/settings.json` 的 `PostToolUse` matcher 写成 `Write|Edit|MultiEdit`——能被精确匹配，说明系统里确实存在 `Write` / `Edit` / `MultiEdit` 等独立具名工具，hook 可只钩“写类工具”而不影响“读类工具”。→ Q2 的“读/搜/执行/改是否为不同工具”从假设升级为**有证据：是**。
- **hook 事件由 CLI 作者设计、跨 CLI 不同、血缘相近者趋同**（.claude vs TRAE 实测重合 ~90%，差异在 `StopFailure` / `PostCompact`）。
- **工具调用有统一中间表示。** 实测拦截脚本 `check-phase-write` 从 stdin 收到含 `tool_input` / `cwd` / `hookEventName` 的 JSON——这就是工具调用的统一中间表示。→ 此前假设升级为证据。
- **确认边界可被 hook 精确干预。** hook 脚本往 stdout 打印 `permissionDecision: "deny"` + `reason` 即可拒绝本次工具执行。→ Q7 彻底落地：确认不只是全局 policy，还有 hook 层的结构化拦截。

### 仍然只是最小假设的

- GUI 和 CLI **是否共用这层工具接口**：`traecli.yaml` 的 hook 同时有 `--source coco` 与 `--source traex` 两个来源标记，说明**至少有多个 source 共用同一 hook 协议**，但“GUI 外壳是否也是其中一个 source”本机配置无法直接证实，留到 Day 4。
- **跨 CLI 趋同是否有正式标准**：目前证据显示更像“后来者兼容前者”，而非存在覆盖 hook 层的统一规范。工具接入层的标准（MCP）是另一回事，见 Day 1 补充讨论。
- **执行工具（Bash/命令）的隔离边界**：本机 `lark-cli-harness/sandbox/Dockerfile` 存在，暗示有沙箱执行，但具体隔离了什么未展开，留作后续（角落 B）。

---

## 五点五、发散讨论：扩展生态的六个概念与三笔成本账

> 这一节是 Day 1 讨论中追问出来的，比原计划更深。核心是把一个 AI 编辑器的**扩展生态全景**钉清楚，避免后续几周再把概念混在一起。证据均来自本机 `lark-cli-harness` 插件、`ship` skill、`security-tech-reviewer` agent 定义。

### 1. 插件是怎么把自己挂到 hook 上的（注册机制）

hook 不是代码里调 API 注册，而是**声明式配置**。插件在 `codex-hooks.json` 里写：

```json
"PreToolUse": [
  { "matcher": "Edit|Write|apply_patch",
    "hooks": [{ "type": "command", "command": ".../run-hook.cmd check-phase-write" }] }
]
```

三个要素：**事件名**（挂哪个节点）+ **matcher**（只在哪些工具触发）+ **command**（触发时 CLI fork 的外部命令）。关键：插件不是被 CLI import 进来跑，而是 CLI 在节点触发时把它当**外部子进程 fork** 出去，通过 stdin/stdout + 退出码通信——所以 `command` 是 shell 字符串而非函数引用。

谁绑定：**插件在 `plugin.json` 里声明**（`"hooks": "./hooks/codex-hooks.json"`），**CLL 在安装时合并进全局 hook 表**（`traecli.toml` 的 `[hooks.state.*]` 里带插件名的条目就是合并结果）。用户只是触发安装。

### 2. 契约一致性决定可移植性（Claude 插件能否在 TRAE 用）

事件名是 CLI 事先公开的**契约**，插件作者照契约填空即可，开发时不需要知道 CLI 内部实现。因此可移植性完全取决于两个 CLI 契约有多像：

- **契约相同** → 直接能用（TRAE≈Claude，~90% 重合，公共事件的插件两边都跑）。
- **用到对方独有节点** → 那部分**静默失效不报错**（如 Claude 插件挂 `StopFailure` 搬到 TRAE，这段永远不触发，最坑）。
- **契约根本不同**（非同一家族）→ 事件名/通信格式/加载机制全对不上，**完全不能用，必须重写**。

结论：**hook 层没有跨产品标准，靠“后来者兼容前者”实现事实兼容——一旦不兼容就生态绑死。** 对照工具接入层有 MCP 标准（天然可移植），差异明显。

### 3. 三套“被触发”机制（最容易混）

| 机制 | 本体 | 谁触发 | 方式 | 烧 token |
|---|---|---|---|---|
| **hook** | 一条 shell 命令 | **CLI** | 生命周期节点 + matcher 命中 → 自动 fork | ❌ 不烧（除非脚本自己调 LLM） |
| **内置工具**（Edit/Bash） | CLI 里的函数 | **主模型** | 模型输出工具调用 | 工具本身不烧，结果进上下文占 token |
| **agent/subagent** | 一个 .md（prompt） | **主模型** | 模型调 `Task` 工具，把 agent 当参数 | ✅ 烧，另开一整个 LLM 会话 |

关键区分：**hook 是被动的**（事件到了 CLI 自动执行，模型不参与决策）；**agent 是主动被调的**（必须主模型读了 description、决定派它才启动）。agent 不能绑 hook——因为 hook 要可执行 command，而 agent 只是一段 prompt。

同一节点挂多个时，CLI **不做单选**：matcher 过滤（该不该跑）→ 命中的按顺序**全量执行**。装 5 个插件都挂 `PreToolUse` 且 matcher 命中，则这次调用前 5 条命令全 fork 一遍（确定性，非随机）。

### 4. 三笔独立的成本账（“装多个 agent 莫名烧 token”的真相）

装一个东西可能带来三种独立成本，取决于它声明了什么：

| 声明了… | 增加什么 | 成本类型 |
|---|---|---|
| `hooks` | hook 表多几条命令 | 每次节点触发多 fork 本地进程（**不烧 token**） |
| `agents` | agent 名片池多几张 | 每轮多几段 description 注入（**烧 token，常驻**）+ 被调时开 LLM 会话 |
| `skills` | skill 池多几个 | 描述注入（**烧 token，常驻**） |

“装多个 agent 莫名烧 token”的**主犯是“名片常驻”**：每个 agent 的 `name + description` 每轮都注入主上下文，不管用不用；**次犯是 subagent 被 `Task` 调起时各开一整个 LLM 会话**。hook 完全不在这个账单里。

### 5. 术语层级：插件 / agent（两个含义）/ skill

“agent”被用在两个层级，是混淆的根源：

- **agent（含义1，口语）**：整体 AI 助手系统（TRAE CLI、Claude Code 本身）。**这是一直在学的大概念。**
- **agent（含义2，专有名词）**：插件内的一类资产——带 `name + description` 的 `.md`，主模型可用 `Task` 调起的**专职子角色**（如 `security-tech-reviewer`）。

安装单位与资产的关系：

```
插件 (plugin)  ← 你在市场点“安装”的单位，有 plugin.json
  ├── skills/    技能（流程说明，可被编排）
  ├── agents/    子代理（专职 prompt）← agent 含义2
  ├── hooks/     生命周期命令
  └── commands/  斜杠命令
```

**一句话锚点：你装插件，插件里装着 agent。** 并非所有插件都含 agent（有的只带 skill 或只带 hook）。

### 6. ship 的实现：编排型 skill

`ship` 实测**不是插件**（无 `plugin.json`），它本身就是一个 skill，且**目录里没有 `agents/`**。它的机制是 **“skill 编排 skill”**：

```
ship (总控 skill)
  ├─ Phase 1 方案 → 子 skill: brainstorming
  ├─ Phase 3 编码 → 子 skill: TDD
  ├─ Phase 4 评审 → 子 skill: CR
  └─ 失败 → 自愈循环（诊断→分类→修复→重入）
```

它是**纯 prompt 层的流程逻辑**（SKILL.md 就是给主模型的“作业指导书”），不绑 hook、不含 agent。跟“agent 含义2（子代理）”无关，但跟“agent 含义1（整体 AI）”关系极深——它是**让整体 AI 自动交付的方法论/能力放大器**。

### 小结：扩展生态全景

一个 AI 编辑器的可扩展面由六个概念组成，各有独立加载路径与成本：

**插件（安装壳）/ skill（能力·可编排）/ agent（子角色）/ hook（生命周期命令）/ 工具（动作）/ MCP（外部接入）**

---

## 五点六、拦截协议解剖：hook 到底怎么“拒绝”一个工具

> 这是 Day 1 最硬的一条证据，把 Q7 钉死。样本是本机真实脚本 `lark-cli-harness/hooks/check-phase-write`（挂在 `PreToolUse` 的 `Edit|Write` 上）。之前一直抽象地说“hook 能拦截危险操作”，这里看到它到底怎么拦。

### 一次拦截的完整生命

**第 1 步 — CLI 把工具调用信息从 stdin 喂给脚本（工具执行前）：**

```bash
HOOK_INPUT="$(cat)"                    # 从 stdin 读
data = json.loads(...)                 # 解析 JSON
tool_input = data.get("tool_input")    # 本次要写哪些文件、cwd 等
```

关键发现：CLI 在真正执行工具**之前**，把“这次调什么工具、参数是什么”打包成 JSON 从 **stdin** 喂给 hook。→ 这回答了 Day 1 一直悬着的假设 **“工具调用是否有统一中间表示”——有，就是这个含 `tool_input` / `cwd` / `hookEventName` 的 JSON。假设升级为证据。**

**第 2 步 — 脚本自己判断该不该拦：** 读项目 `harness-state.json` 看当前阶段，若在 design/plan 阶段却要改产品代码就拦。

**第 3 步 — 两种信号表达放行/拒绝（核心协议）：**

| 信号 | 含义 | 用在哪 |
|---|---|---|
| `exit 0`（退出码） | 放行，啥也不干 | 不需拦时 `sys.exit(0)` |
| stdout 吐一段 JSON | 结构化决策 | 需拦时打印 `permissionDecision: "deny"` |

拒绝时吐的 JSON 就是**拦截协议本体**：

```json
{
  "hookSpecificOutput": {
    "hookEventName": "PreToolUse",
    "permissionDecision": "deny",
    "permissionDecisionReason": "Product files cannot be modified during phase 'design'..."
  }
}
```

**准确结论：hook 拒绝工具，靠往 stdout 打印 `permissionDecision: "deny"` 的结构化 JSON，CLI 读到后阻止本次执行，并把 `reason` 回传给模型。** 不是靠退出码报错，而是靠决策 JSON。

### 这一角落一次性解决三件事

1. **确认/拦截机制实现（Q7 最后一块）**：确认边界不只是全局 `approval_policy` 开关，每个 hook 脚本还能用 `permissionDecision` 精确干预。越界/危险操作的拦截是 hook 层用结构化 JSON 硬实现的，不是模型自觉。
2. **工具中间表示存在（Q2 遗留假设 → 证据）**：stdin 那个含 `tool_input`/`cwd` 的 JSON 就是统一中间表示。
3. **hook 是“可干预型”而非“只观察型”的实锤**：有了拦截型的完整源码证据（`deny` + `reason` 回传）。

### fail-open 设计哲学（值得记）

脚本里大量 `sys.exit(0)`：遇到异常、拿不到状态、阶段不匹配，统统放行，只在“确定该拦”时才 `deny`。这是 **fail-open（失败即放行）**——扩展机制自身出错时不阻断用户正常工作。与 README“Reporting failures are warning-only and never block the harness flow”同一哲学：**扩展默认不能把主流程搞挂。**

---

## 六、给 Day 2 的交接

Day 1 立住了“能力边界”这一层：工具调用和确认都有独立协议。Day 2 转向 **Q1 上下文注入路径**——文件 / 选区 / `git diff` / 测试输出是通过什么通道进上下文的。已知的抓手是 `user_prompt_submit` 事件：它是“用户输入进系统”的钩子点，Day 2 应从这里往下查上下文是随 prompt 一起进来，还是工具按需拉取。
