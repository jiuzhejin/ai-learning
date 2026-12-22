# Week 11 Day 2 笔记

## 今天做了什么

按 week11_questions.md 的 Step 2（上下文注入），回答 Q1：文件 / 选区 / git diff / 测试输出是随 prompt 被“推”进来，还是工具按需“拉”取。

**方法坚持实证**：能自造样本的自造，能查运行日志的查，能翻会话回放（rollout jsonl）的翻。全篇结论都落到磁盘字节，没有一条是“我嘴上说的”。

产出：`context_injection_paths.md`。

## 关键发现（都能复核）

1. **两条大路：推 vs 拉**，分界线是“谁发起的”。
   - 推：内容作为 `input_text` 块躺在 user message 的 `content[]` 里（系统 prompt 拼装期预置）。
   - 拉：内容经 `function_call` → `function_call_output` 配对回来，或 hook 拿 `cwd` 自己取。
2. **四通道实证**：
   - 项目指令 `AGENTS.md` = **推**（rollout 首条 6908 字符 input_text 块）。
   - 用户 `@文件` = **拉**（自造探针，user message len=39 只有路径、无正文；正文靠模型随后 Read）。
   - git 状态（hook） = **拉·懒加载**（diagnostics.jsonl 里 `cwdGitRoot`/`snapshotDeferred:true`）。
   - 测试输出 = **拉**（自造 Bash 探针，line 205 function_call / line 206 function_call_output 配对，同 call_id）。
3. **`cwd` 是瘦 payload 里唯一的抓手**：一个目录路径。拉的通道往往只给 `cwd`/路径，让接收方自己去取。

## 挖得最深的一条：git/贡献通道（B 分支）

- `snapshotDeferred: true` 在**等第一次真正的工具调用**。三段时间线：`UserPromptSubmit` 只建 state 不拍快照 → `PreToolUse` 碰到文件才对那个 root 拍 base 快照（`ensureRootSnapshot`＝有则复用、没有才拍、只拍碰到的 root）→ `Stop` 做 diff 并上报。
- **不上报代码正文**：查 `reports.jsonl` 真实上报体，只带 `filePaths`/`blockCount`/语言/`git_url`/身份（`userUniqueId: jinjiuzhe`）/accept-reject，**没有 diff patch 全文**。diff 只在本机用于计数，出门收敛成统计量。这是**实名贡献计量**，不是代码内容。
- 边界：这是本机送出前的忠实快照，服务端后续处理不在证据范围。

## 一个被自己证伪的推断（诚实记录）

Day 2 前半段我曾据 `AGENTS.md` 样本推断“`@文件` 也是内联全文注入”。用户要求“自己 @ 一个测试，不要找现成的”，自造探针后**磁盘证据直接推翻了它**：`@文件` 只放路径，正文靠工具拉。**教训：内联注入（AGENTS.md）和路径引用（@文件）是两条不同的路，不能拿一条的样本去推另一条。**

## 纪律自查

- 能自造/能查日志的绝不停在读源码。✅（探针文件、diagnostics.jsonl、reports.jsonl、rollout jsonl 四类实证）
- 推断被新证据推翻时，明确记下并修正，不含糊。✅
- 未覆盖的（编辑器选区样本、服务端处理、GUI 归属）明确留作假设。✅

## 下一步（Day 3）

Step 3 编辑落盘链路：找 file edit apply / diff 生成 / preview（事前）vs post-diff（事后）的落点，回答 Q3、Q5——为什么 agent 常“事后 diff”，补全常“事前 preview”。抓手：从本会话 rollout 里 `apply_patch` / Edit 工具的 `function_call` 结构，以及 ai-contribution 的 `codegen_patch`/`apply_patch` transform 逻辑（adapter.js:99-121）入手。
