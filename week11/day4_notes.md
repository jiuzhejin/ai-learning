# Week 11 Day 4 笔记

## 今天做了什么

按 week11_questions.md 的 Step 4（模块复用关系），回答 Q4+Q6：CLI / GUI 是共享底层还是各自独立、GUI 新增哪些真实组件、是否混合架构。

**方法坚持实证**：两次 GUI 编辑探针（受控变量 = git 追踪状态）+ 翻 GUI 独立 app 的二进制底座 + 读 GUI 本地日志。全程被用户连续纠正三次早期误判（拿旧数据/拿 CLI 文件冒充 GUI 证据），逐次拨回到 GUI 自己的目录/二进制/日志。

产出：`module_reuse_analysis.md`。

## 关键发现（都能复核）

1. **两次探针实验**：GUI 编辑 README（untracked / tracked 各一次），CLI 的 `~/.trae/hooks/ai-contribution-sdk/` 上报文件**两次都 0 命中**。→ CLI hook 抓不到 GUI，且与 git 状态无关。GUI 落盘也不依赖 git（untracked 文件照样能改能显示）。

2. **GUI 是独立 app、独立底座**：`~/Library/Application Support/TRAE SOLO CN/`，走 `.trae-cn` 线（CLI 是 `.trae`），有自己的 `database.db`（加密）、`snapshot/.../v2/.git`、`vm/tools`。

3. **三种 hooks.json 别混**：CLI 插件配置 / GUI 沙箱权限清单（`permission`）/ GUI 原生事件表（在 `libai_agent.dylib` 的 `src/domain/hooks/`）。用户第三轮追问"app 的事件注册表在哪"直接逼出第三个——真正的事件系统在 155MB 的 Rust 原生库里。

4. **同协议、异实现**：CLI 与 GUI 共用同一套事件名（PreToolUse/PostToolUse/UserPromptSubmit/Stop…），但各是独立底座。GUI 新增真实组件：VM 沙箱（macos_aha/mux_rpc）、http hook executor、enterprise 下发、本地 git 快照+接受/回退、多编辑工具+独立 show_diff+三级 diff 汇总。

5. **编辑/diff 对比**：GUI 不是"不 diff 直接存"，反而 diff 得更细——落盘（edit_file）和展示（show_diff）分两步，diff 分 toolcall/turn/stage 三级。Day 3 的 `turn_git_diff` = 这里的 `list_chat_turn_diff`。

6. **决定性证据（B 路线，读本地日志非抓包）**：GUI 底座日志明文记录出站请求
   `url=https://copilot-cn.bytedance.net/api/agent/v3/commit_toolcall_result`，
   payload 的 `toolcall_resp` 带**被编辑文件片段原文 + 探针标记**，`query` 带 **prompt 原文**，含 `user_id: jinjiuzhe`。
   → GUI 的 agent loop 跑在**云端**（`solo_agent_lite` / `do_create_cloud_agent_task`），本机是执行器；工具结果（含代码片段）回传服务端是 agent 架构的**固有前提**，CLI 同理（模型在云端，代码必然过云端）。

## Q4/Q6 收口

- **Q4**：GUI 真实新增了底层组件（独立 Rust 底座 + VM 沙箱 + 云端编排 + 本地快照 + diff 子系统），不只是交互包装。
- **Q6**：更贴切的"混合"是**执行层混合**——本地执行 + 本地快照 + 云端决策（"本地干活、云端拿主意"）。上下文是否检索驱动本日未取证。

## 一句话

**同协议、异实现、GUI 底座更重、决策在云端。** CLI 与 GUI 不是套壳关系。

## 纪律自查

- 关键结论全部落到 GUI 自己的目录 / 二进制符号 / 本地日志明文，无"嘴上说"。✅
- "代码上报"这种敏感结论没有凭 `upload` 词名就下判，而是拿到明文 payload 才坐实，并区分"架构必然 vs 额外泄露"、"内部服务端 vs 隐私风险"。✅
- 未证项（是否同源代码、上报确切粒度、上下文是否检索驱动）明确留作假设。✅
- 本日三次早期误判在 `module_reuse_analysis.md` 附录留痕。✅

## 探针清理

`week11/README.md` 的两个探针标记已删除；Day4 测试提交已 `git reset --soft` 撤销，README 回到实验前 untracked 干净状态。

## 下一步（Weekend）

收口周11：哪些问题拿到证据、哪些仍是假设、Week 12 从哪进入。产出 `weekend_notes.md`、`week12_questions.md`。
