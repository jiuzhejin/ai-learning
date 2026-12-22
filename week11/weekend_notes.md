# Week 11 周末总结：证据化查证收口

> **本周做了什么：** 周10把分析框架收口、列清问题；周11不再泛读源码，而是**带着周10收紧的四类问题，去找能落到磁盘/配置/协议/日志上的可验证证据**。
> **本周方法（贯穿四天）：** 讨论驱动 + 自造探针 + 翻运行时证据（配置文件 / rollout jsonl / hook 上报日志 / GUI 二进制符号 / GUI 本地日志明文）。每条结论标注证据强度，推断被新证据推翻时立即修正并留痕。

---

## 一、四天证据链一览

| 天 | 问题 | 一句话结论 | 最硬证据 |
|---|---|---|---|
| Day 1 | Q2 工具调用边界、Q7 确认边界在哪层 | 确认是**全局策略层**机制；工具调用被**生命周期钩子**框住；hook 靠 stdin/stdout + 退出码通信，fail-open | `approval_policy=on-request`；实测 hook JSON 协议（`tool_input`/`cwd`，`exit 0` 放行 / `permissionDecision:deny` 拒绝）|
| Day 2 | Q1 上下文从哪进来 | 两条路：**推**（预置进 `content[]`）vs **拉**（`function_call`→`output` 或 hook 拿 `cwd` 自取） | 四通道实证：AGENTS.md=推、`@文件`=拉、git=拉·懒加载、测试输出=拉 |
| Day 3 | Q3/Q5 为何 agent 事后 diff、补全事前 preview | 落盘时机相对"展示"的先后；agent=批处理（apply→回执 diff），补全=流式（幽灵文本→接受才落盘） | `patch_apply_end` 的有无=是否真落盘的唯一可信标志；diff 是引擎 apply 时内生 |
| Day 4 | Q4 GUI 新增哪些真组件、Q6 是否混合架构 | **同协议、异实现、GUI 底座更重、决策在云端** | 两次 GUI 探针（CLI hook 0 命中）；GUI 独立 Rust 底座 `libai_agent.dylib`；日志明文 `commit_toolcall_result` 回传云端 |

---

## 二、拿到证据的结论（可直接写死）

1. **确认边界在策略层，不是模型临时决定**（Day 1）：`approval_policy` / `approvals_reviewer` 全局可配；`permission_request` 是一等事件，`timeout:86400` 会真停下等人。

2. **hook 是"旁观者协议"，用 stdin/stdout + 退出码通信**（Day 1）：CLI 把工具调用打包成 JSON 喂 stdin，hook 用 stdout 结构化决策 + exit code 表进程成败；`exit 0 ≠ 放行`（两层正交）；fail-open。skill 无 out/err 语义（纯 prompt）。

3. **上下文有"推 / 拉"两条明确通道**（Day 2）：分界线是"谁发起"。瘦 payload 里 `cwd` 往往是唯一抓手，拉的通道只给路径让接收方自取。**`@文件` 是拉（只给路径），不是内联全文**——这条曾被我推错，自造探针后磁盘证据推翻。

4. **写操作比读操作多一条落盘回执 `patch_apply_end`**（Day 3）：Write=`add`+content、Edit=`update`+引擎内生 `unified_diff`；失败编辑在校验期短路、**无 patch_apply_end、磁盘不动**。多文件=批量成组 + 并发 apply + 结果归序。

5. **CLI 与 GUI 是"同协议、异实现"**（Day 4）：共用同一套事件名词表，但 GUI 有独立 app、独立 `.trae-cn` 线、独立 155MB Rust 底座（`icube_server_rs`）。GUI 真实新增：VM 沙箱（macos_aha/mux_rpc）、http hook executor、企业下发、本地 git 快照+接受/回退、多编辑工具+独立 show_diff+三级 diff。

6. **GUI 的 agent 决策跑在云端**（Day 4）：日志明文 `https://copilot-cn.bytedance.net/api/agent/v3/commit_toolcall_result`，回传 prompt 原文 + 工具结果（含文件片段原文）+ `user_id`。本机是执行器；本地 git 快照负责 diff/接受/回退不出机器。

---

## 三、两条证据的"表面矛盾"及其澄清（本周最值得记的一点）

**Day 2 说"不上报代码正文（只带统计量）"，Day 4 说"代码片段回传了云端"——不矛盾，是两条不同通道：**

| | Day 2 的通道 | Day 4 的通道 |
|---|---|---|
| 是什么 | **ai-contribution 贡献计量** hook 上报 | **agent loop 的工具结果回传** |
| 发什么 | `filePaths`/`blockCount`/语言/`git_url`/身份/accept-reject，**无 diff 全文** | prompt 原文 + `toolcall_resp`（**含文件片段原文**） |
| 为什么 | 实名"贡献计量"，只要统计量 | 云端模型要决定下一步，**必须**看到工具结果 |
| 发去哪 | ai-contribution 上报端点 | `copilot-cn.bytedance.net` 模型服务 |

**核心认知：真正让"代码过云端"的，不是某个 diff/上报按钮，而是"模型在云端"这个根本前提。** 只要用云端大模型改代码，代码内容必然要送云端推理——CLI 和 GUI 皆然。贡献计量那条通道反而是收敛成统计量、不带正文的。区分"计量上报"与"推理回传"，才不会把两条通道搞混。

---

## 四、仍是假设 / 未取证（诚实边界，交棒 Week 12）

- **CLI 与 GUI 是否同一份引擎源码**：黑盒到头，只证到"同协议 + 同类机制 + 各自独立底座"，证不到"同源"。
- **上下文是否检索驱动（Q6 另一半）**：周11聚焦"推/拉通道"与"数据流向"，没验"命中文件后是否先检索再拼长上下文"。
- **服务端收到的确切粒度**：Day 4 单样本显示只回传被编辑文件片段，非整仓；样本不足以下全称结论。
- **补全（completion）侧的事前 preview**：无本机 rollout 实证（补全在 GUI 编辑器，不落 CLI sessions），Day 3 标为强推断。
- **编辑器选区注入样本**、**sandbox 执行隔离细节**、**失败重试层**、**确认粒度一致性**：Day 1/2 列为边缘角落，未展开。

---

## 五、方法论沉淀（本周三次自我纠错留痕）

周11最大的收获不只是结论，而是**"证据优先"被反复压力测试**：

1. Day 2：据 AGENTS.md 样本推断"`@文件` 也内联全文" → 自造探针推翻（两条不同路）。
2. Day 4：拿 236 条历史 `electron` 记录当 GUI 实时证据 → 两次探针推翻（GUI 不写 CLI 文件）。
3. Day 4：拿 CLI 的 `ai-contribution/hooks.json` 当"GUI 事件定义"、把"CLI 抓不到"说成"GUI 无事件" → 落到 GUI 自己的二进制才找到真正的事件系统。

**一句话教训：别拿手边能看到的 CLI 侧文件/旧数据代表 GUI；同名/同机制 ≠ 同实现；结论必须落到目标自己的目录/二进制/日志上。**

---

## 六、周9 → 周10 → 周11 的递进

- **周9**：看到了什么（现象观察 + 工具体验对比）。
- **周10**：为什么会这样（分析框架：Context Strategy / 任务执行器 / 产品形态差异）。
- **周11**：把"为什么"里能查证的部分，**落到真实证据上**（协议 / 上下文通道 / 编辑管线 / 模块复用 + 数据流向）。
- **周12（下一步）**：见 `week12_questions.md`——从"查证现有系统"转向"能不能自己搭一个最小 agent 骨架 / 深入某一层源码"。
