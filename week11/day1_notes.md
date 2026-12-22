# Week 11 Day 1 笔记

## 今天做了什么

按 week11_questions.md 的 Step 1（先查工具与协议），实测了本机 TRAE CLI 配置，把“确认边界 / 工具调用边界”从周10的假设推进到有证据。

产出：`tool_protocol_boundary.md`。

## 关键发现（都能在配置里核对）

1. `traecli.toml` 顶部 `approval_policy = "on-request"` + `approvals_reviewer = "auto_review"`：确认边界是**全局可配置的策略层机制**，不是模型临时决定。
2. `hooks.json` / `traecli.yaml` 注册了 `pre_tool_use` / `post_tool_use` / `post_tool_use_failure`：工具调用是**被生命周期钩子框住的独立动作**，失败有专门通道。
3. `permission_request` 是**独立一等事件**，`timeout: 86400`：系统会真的停下等人确认。
4. 三个不同来源（本机 + ai-contribution + lark-cli-harness）的 hook 挂在**同一批事件名**上：hook 协议是**多来源共享的统一接口**，支持周10“同底座”方向。

## 仍是假设，没写死

- 读/搜/执行/改是否为四个独立工具（配置用 `matcher="*"`，未细分）。
- 工具结果是否有统一中间表示（配置未暴露）。
- GUI 是否也是共享该 hook 协议的一个 source（见到 `--source coco` / `--source traex` 两个 source，但 GUI 归属需 Day 4 验证）。

## 纪律自查

- 有证据的写结论，其余明确标“假设”。✅
- 没有把行为直接当内部实现。✅
- 每条结论都指到具体文件/字段，可复核。✅

## 下一步（Day 2）

从 `user_prompt_submit` 事件入手，查 Q1：文件 / 选区 / git diff / 测试输出是随 prompt 进来，还是工具按需拉取。

## 发散讨论沉淀（本日追问出来的，见 tool_protocol_boundary 五点五节）

不是写完就翻篇，而是一层层追问出来的：

1. **hook 注册机制**：声明式配置，插件在 `plugin.json` 声明 `hooks`，CLI 安装时合并；命令是被 fork 的外部子进程，不是 import。
2. **可移植性 = 契约一致性**：TRAE≈Claude ~90% 重合能直接用；用到对方独有节点会静默失效；契约不同则完全不能用。hook 层无标准，靠“后来者兼容前者”。
3. **三套触发机制**：hook（CLI 被动触发，不烧 token）/ 内置工具（主模型调）/ agent（主模型用 `Task` 主动调，烧 token 另开会话）。
4. **三笔成本账**：hooks=进程开销不烧 token；agents/skills=description 常驻注入，每轮烧 token；subagent 被调时各开一整个 LLM 会话。“装多个 agent 烧 token”主犯是名片常驻。
5. **术语层级**：插件（安装单位）/ agent 含义1（整体 AI）/ agent 含义2（子代理资产）/ skill。锚点：你装插件，插件里装着 agent。
6. **ship 是编排型 skill**：不是插件、不含 agent，靠“skill 编排 skill”驱动全流程。
7. **拦截协议解剖（Day 1 最硬证据）**：实测 `check-phase-write` 脚本——CLI 把工具调用打包成 JSON 从 stdin 喂给 hook（=工具的统一中间表示，含 `tool_input`/`cwd`）；hook 用 `exit 0` 放行 / 打印 `permissionDecision:"deny"`+reason 拒绝。fail-open 哲学：脚本自身出错一律放行，不阻断主流程。→ Q2、Q7 彻底钉死。

学习方式确认：**每天要讨论和发散，不是写一堆看不懂就进入下一天。**

## stdin/stdout/stderr 与退出码语义（手动实验 + 认知锚点）

手动跑了最小实验复刻 hook 通信（`echo JSON | 脚本`）：

- **三根管子有编号**：`0`=stdin（进料口）/ `1`=stdout（出货口）/ `2`=stderr（错误口）。重定向 `2>/dev/null`、`1>out.txt 2>err.txt` 能证明它们物理独立。
- **hook 通信模型**：CLI 把工具调用 JSON 写进 hook 的 **stdin** → hook 处理 → 把决策 JSON 写回 **stdout**。两个独立进程纯靠管道传文本，无共享变量/函数调用，所以 hook 任何语言可写。
- **stdout vs stderr 分工**：stdout 放给 CLI 解析的**结构化决策**（必须干净）；stderr 放**给人看的日志**（不影响决策）。

### 认知锚点：成功 ≠ 放行（两层正交）

```python
print(json.dumps({"decision": "block", ...}))   # 业务层：拦截
sys.exit(0)                                      # 进程层：成功跑完
```

- `exit 0` ≈ HTTP `200`：**传输/进程层**——这次判断本身成功、可信。
- stdout 的 `decision:"block"` ≈ `response.data` 里的业务字段：**业务层**——成功之上得出的结论。
- 二者正交：`exit 0` 不代表放行（可能 block）；要让拦截**生效**，进程必须先"成功"（exit 0），CLI 才敢采信其 stdout 决策。
- `exit 非0` ≈ HTTP `500`：脚本崩了 → fail-open 放行，不采信输出。

### 写 hook 脚本的设计原则

1. 决策走 stdout，只吐结构化 JSON，别混杂音。
2. 日志走 stderr（`>&2`），随便打。
3. 退出码做 fail-open：自己出错 `exit 0` 放行，别卡死用户（除非 CLI 明确约定 exit 2=阻塞）。
4. 默认放行：拿不到判断依据就 `exit 0`，只在确定该拦时吐 block。
5. 要快：hook 在每次工具调用的关键路径上，别做慢 IO/网络。

> 注：skill（SKILL.md 纯 prompt）没有 stdout/stderr/退出码语义——要设计 out/err 的是 **hook 脚本 / MCP server**，不是 skill。

## Day 1 收口

Q2（工具调用边界）与 Q7（确认边界在哪层）已查到底，均有源码/配置证据。剩余边缘角落留作后续：B sandbox 执行隔离、C 失败重试层、D 确认粒度一致性、E commands 资产。
