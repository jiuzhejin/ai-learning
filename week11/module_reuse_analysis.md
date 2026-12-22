# Week 11 Day 4：模块复用关系（Module Reuse）

> **回答 Q4 + Q6：** CLI / GUI / completion / chat 是共享同一套底层，还是各做各的、只复用部分组件？GUI 外壳新增了哪些**可验证的真实组件**（而非交互包装）？是否存在混合架构？
> **本日方法：** 延续 Day 1–3，讨论驱动 + 自造证据。核心手段：两次 GUI 编辑探针实验（受控变量 = git 追踪状态）+ 翻 GUI 独立 app 的二进制底座与本地日志。所有结论标注证据强度。

---

## 一句话结论

**同协议、异实现、GUI 底座更重、决策在云端。**

- CLI 与 GUI **不是"套壳"关系**：GUI 有一套**独立、更重的原生 agent 底座**（Rust `icube_server_rs`，`libai_agent.dylib` 155MB）。
- 两者**共用同一套 hook 事件协议**（同名事件词表），但这是**协议同名，不是同一份代码**。
- GUI 的 agent **决策循环跑在云端**（`copilot-cn.bytedance.net`），本机是执行器；**工具结果（含代码片段）必然回传服务端**。
- GUI 的 diff 展示 / 接受 / 回退**主体是本地** git 快照。

---

## 一、关键实验：两次 GUI 编辑探针（受控变量法）

为避免"拿旧数据/拿 CLI 侧文件冒充 GUI 证据"，本日在 GUI 里做真实编辑，再回本机验证。

### 实验设计

- 让 GUI 在 `week11/README.md` 末尾写入唯一标记串，事后精确定位。
- **实验1**：文件 `??` untracked 时编辑，标记 `DAY4_GUI_PROBE_20260721_ZXCV`。
- **实验2**：把文件 commit 进 git（tracked & clean）后再编辑，标记 `..._TRACKED_..._MNBV`。
- 唯一变量 = git 追踪状态，其余一致。

### 结果对照

| 检查项 | 实验1 (untracked) | 实验2 (tracked) | 结论 |
|---|---|---|---|
| GUI 改盘成功 | ✅ | ✅ | GUI 落盘正常 |
| CLI hook 上报捕获（`~/.trae/hooks/ai-contribution-sdk/`） | **0** | **0** | CLI hook 抓不到 GUI |
| `git diff` 能否算出改动 | ❌(untracked 无从比) | ✅ | git 侧符合预期 |

### 两条硬结论

1. **【已证】CLI 本地 hook 观测不到 GUI 编辑，且与 git 状态无关。** 两次实验 CLI 上报文件 0 命中——不是因为文件 untracked 才没上报，而是 GUI **根本不走 CLI 这套本地 hook 通路**。git 状态这个变量被干净排除。
2. **【已证】GUI 落盘不依赖 git。** 实验1 中对一个 **untracked 文件**，GUI 仍能成功编辑并回显"已添加"——若它依赖 `git diff` 展示，untracked 文件就无 diff 可算。说明 GUI 的**落盘**与 git 无关。

---

## 二、GUI 是独立 app，有独立底座与配置

### 证据 H：GUI 的独立地盘

GUI（`TRAE SOLO CN`）不读 CLI 的 `~/.trae/`，它有自己完整的目录：

```
~/Library/Application Support/TRAE SOLO CN/
├── User/settings.json                        ← 自己的设置
├── ModularData/ai-agent/
│   ├── database.db                           ← 自己的库（加密，非明文 SQLite）
│   ├── sandbox/*-hooks.json                  ← 沙箱【文件权限清单】，非事件表
│   ├── snapshot/.../v2/.git                  ← 本地编辑快照（git 实现）
│   └── vm/tools/
└── logs/...                                   ← 自己的日志
```

- 路径里出现 `.trae-cn/memory`、`.trae-cn/builtin/work` —— GUI 走 **`.trae-cn`** 线，与 CLI 的 `.trae` **是两套目录**。这解释了为什么两次探针 CLI hook 文件 0 命中。
- `coco-migration-report.txt` 曾显示 coco 与 traex 的 hook 配置同名被合并 —— 那是 **CLI 侧**来源合并，不能代表 GUI（本日纠正的一处早期误判）。

### 证据 I：三种 `hooks.json` 是三个不同的东西（易混，务必区分）

| 文件 | 是什么 | 不是什么 |
|---|---|---|
| CLI `.trae/plugins/.../ai-contribution/hooks.json` | **CLI 插件**声明监听哪些事件 | 不是 GUI 的 |
| GUI `sandbox/*-hooks.json` | **单次会话的沙箱文件权限清单**（`permission: [{file_inherit_user}]`） | 不是事件注册表 |
| GUI `libai_agent.dylib` 内 `src/domain/hooks/` | **GUI 真正的事件注册 + 执行子系统** | —— |

---

## 三、GUI 的真正事件系统在原生底座里

### 证据 J：GUI 底座 = 155MB Rust 原生库 `libai_agent.dylib`（`icube_server_rs`）

它内部有一套**独立、完整的 hooks 子系统**（模块路径来自二进制符号）：

```
modules/ai-agent/src/domain/hooks/
├── config/parser.rs           hook 配置解析
├── executor/event.rs          事件执行
├── executor/executor.rs
├── executor/http_executor.rs  ← 还能【HTTP 方式】执行 hook（比 CLI 的本地进程多一种）
├── executor/input_builder.rs
├── instance/trigger.rs        事件触发
├── manager.rs                 hook 管理器
├── stop_hook.rs / goal_stop_hook.rs / ralph_loop_stop_hook.rs
└── enterprise/{api_client,config_fetcher,env_resolver}.rs  ← 企业版 hook 下发链路
```

### 证据 K：CLI 与 GUI 的事件名是同一套词表

二进制里可见：`PreToolUse / PostToolUse / UserPromptSubmit / Notification / Stop / SubagentStop / PreCompact / hook_event_name / hook_stage / hook_status ...`

→ **协议层同名（可写结论）**，但同名 ≠ 同一份代码（Day 4 开场立的刀：同名/同机制都只是必要条件，非同一实现的充分条件）。

### GUI 新增的真实底层组件（回答 Q4：哪些是真组件而非包装）

`libai_agent.dylib` 暴露出 CLI 没有的重组件：

- `macos_aha` / `mux_rpc` / `vm/tools` → **agent 跑在一个轻量 VM/沙箱**里（CLI 无）。
- `http_executor.rs` → hook 可走 HTTP 执行（CLI 是本地进程 stdin/stdout）。
- `enterprise/` → 企业版 hook 配置下发。
- `schedule` / `automation_task` / `todo_list` → GUI 侧任务编排。
- 编辑工具族远比 CLI 多：`edit / edit_file_fast_apply / edit_file_update / edit_file_update_fc / multi_edit / show_diff / show_diff_fc / write_to_file / edit_product_document_*`。

**这些是真实新增的底层能力，不是交互皮肤。**

---

## 四、编辑与 diff：CLI 与 GUI 是不同粒度的两套实现

承接 Day 3（CLI 编辑 = `apply_patch` → `patch_apply_end`，内生 `unified_diff`，stdout `A/M`）。

| 维度 | CLI | GUI |
|---|---|---|
| 编辑工具 | 少（`apply_patch`/`write`/`edit`） | **多**（edit/multi_edit/fast_apply/update_fc/show_diff…） |
| diff 生成 | apply 时内生**单个** `unified_diff` | **分层**：`toolcall_diff`→`chat_turn_diff`→`stage_diff` |
| A/M 标记 | stdout 文本 `A`/`M` | 结构化 `diff_added`/`diff_deleted`/`diff_stats`（前端画红绿行，无需 A/M 文本） |
| 展示与落盘 | 编辑即回执（一步） | 落盘（`edit_file`）与展示（`show_diff`）**分为两步** |
| 接受/回退 | 无 | **本地 git 快照**（`crates/snapshot/v2/`：`BeforeChatTurn`/`AfterChatTurn`/`revert_to_version`/`AcceptAll`/`RejectAll`） |

**纠正一个直觉：** GUI 不是"不 diff 直接存"，而是**比 CLI diff 得更细**——编辑、展示、接受/回退是分开的组件。Day 3 看到的 `turn_git_diff` 对应这里的 `list_chat_turn_diff`（回合级 diff 汇总）。

---

## 五、决定性发现：GUI 的 agent 决策在云端，代码片段会回传服务端

### 证据（GUI 底座本地日志明文记录，非抓包）

`ModularData/ai-agent/.../ai-agent_0_*_stdout.log` 明文记录了出站请求：

```
endpoint = api/agent/v3/commit_toolcall_result
url      = https://copilot-cn.bytedance.net/api/agent/v3/commit_toolcall_result
payload  = {
  "conversation_id": "...", "task_id": "...", "user_id": "jinjiuzhe",
  "toolcall_results": [{
    "toolcall_name": "Edit",
    "toolcall_resp": "The file .../week11/README.md has been updated...
                      75→DAY4_GUI_PROBE_TRACKED_20260721_MNBV",   ← 文件内容原文（含探针）
    "toolcall_status": "success"
  }]
}
```

同一会话的 `start_chat` 请求里，`query` 字段也带着**用户 prompt 原文**（"修改目录下README.md…帮我添加…"）。

### 判读（严格分层）

- **【已证】** GUI 把 **prompt 原文 + 工具结果（含被编辑文件片段原文）** 发往 `copilot-cn.bytedance.net`，带 `user_id`。
- **【已证·架构必然】** 端点 `commit_toolcall_result` + `agent_type: solo_agent_lite` + `do_create_cloud_agent_task` 表明 **GUI 的 agent loop 跑在云端**，本机是执行器。云端模型要决定下一步，就**必须**看到上一步工具结果 → 代码片段回传是 agent 架构的固有前提，**非额外泄露**。
- **【对比】** CLI 本质相同：工具结果同样要回传云端模型推理。区别仅在 GUI 的 loop 更明确地由服务端编排（`cloud_agent_task`），CLI 是本地 loop 调云端模型 API。**两者代码内容都会过云端**，因为模型在云端。
- **【范围/边界】** 这是**公司内部自研工具 → 公司内部服务端**（`bytedance.net`）；在企业合规语境下属正常数据流，是否算隐私风险取决于数据合规策略，非技术能定论。本次样本显示只回传**被编辑文件的相关片段**，非整仓上传——但单样本不足以下全称结论。
- **【本地不出机器的部分】** diff 展示、接受/拒绝、回退到上一轮，靠**本地 git 快照**（`crates/snapshot`），这部分不依赖上传。

---

## 六、Q4 / Q6 收口

**Q4：GUI 相比 CLI 到底新增了哪些真实组件？**
- 真实新增（可验证）：独立 Rust 原生底座、VM/沙箱（`macos_aha`/`mux_rpc`）、HTTP hook executor、企业 hook 下发、本地 git 快照与接受/回退、多编辑工具 + 独立 `show_diff` + 三级 diff 汇总、云端 agent 编排（`cloud_agent_task`）。
- 只是包装的：把同一套 hook 事件协议、同名工具语义（Edit/Read/…）用更明确的 UI 工作流呈现。

**Q6：是否存在"检索 + 长上下文"的混合架构？**
- 从本日证据看，更贴切的"混合"是**执行层的混合**：**本地执行 + 本地快照 + 云端决策**。即"本地干活、云端拿主意"。上下文装配是否检索/长上下文混合，本日未直接取证，留待后续。

---

## 七、仍是假设 / 未覆盖（诚实边界）

- **CLI 与 GUI 是否同一份引擎代码**：本机黑盒到头。证据只能到"同协议、同类机制、各自独立底座实现"，证不到"同源代码"。
- **服务端收到的确切粒度**（片段 vs 更多）：仅一次样本，未做多场景取证。
- **上下文注入是否检索驱动**（Q6 的另一半）：本日聚焦模块复用与数据流向，未展开。
- **`database.db` 加密**：GUI 的结构化事件表读不到，本日靠日志明文 + 二进制符号侧证。

---

## 附：本日纠正的早期误判（方法论留痕）

1. 用"236 条历史 `platform=electron` 记录"当 GUI 实时证据 → 被两次探针推翻（GUI 不写 CLI 文件）。
2. 用 CLI 的 `ai-contribution/hooks.json` 当"GUI 事件定义" → 路径属 CLI 插件缓存，与 GUI 无关。
3. 一度让"CLI 抓不到"听起来像"GUI 无事件" → 实为 GUI 有独立完整事件系统（证据 J）。

教训：**别拿手边能看到的 CLI 侧文件代表 GUI；同名/同机制 ≠ 同实现；结论必须落到 GUI 自己的目录 / 二进制 / 日志上。**
