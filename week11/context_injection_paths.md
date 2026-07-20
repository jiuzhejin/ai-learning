# Week 11 Day 2：上下文注入路径（Context Injection Paths）

> **回答 Q1：** 文件 / 选区 / git diff / 测试输出，是随 prompt 一起被“推”进来，还是工具按需“拉”取？
> **本日方法：** 不靠读源码下结论。凡是能自造样本、能查真实运行日志、能翻会话回放（rollout jsonl）的，都落到磁盘字节上再写。

---

## 一句话结论

上下文注入分两条大路，**看它在 rollout 里长成什么结构就能判断是推还是拉**：

- **推（eager / 系统预置）**：内容作为 `input_text` 块，直接躺在 user message 的 `content[]` 数组里。
- **拉（lazy / 模型或 hook 主动发起）**：内容通过 `function_call` → `function_call_output` 这对配对记录回来，或由 hook 拿着 `cwd` 自己去取。

**分界线 = 谁发起的**：系统在 prompt 拼装期塞进去的 → 推；模型/hook 事后主动去取的 → 拉。

---

## 四条通道（每条都有实测证据）

### 1. 项目指令 `AGENTS.md`　——　推（内联全文）

- **证据**：一条真实会话（`rollout-2026-07-03T00-15-38-...jsonl`）的首条 user message，`content` 是数组，第 0 块 `input_text` **长度 6908 字符，正文是 `AGENTS.md` 全文**——这不是用户手打的，是 CLI 在提交 prompt 时拼进去的。
- **机制**：系统在 prompt 拼装期，把项目指令**全文内联**成 content 数组里的一个文本块。不管模型用不用，先塞给它。
- **推/拉**：**推**（eager，预取）。

### 2. 用户 `@文件`　——　拉（prompt 里只放路径，正文靠工具取）

- **自造实验**：造 `_at_probe.txt`（内含唯一标记 `PROBE_MAGIC: ZXCV-8842-QWER`），用户用 `@week11/_at_probe.txt ...` 提交。
- **磁盘真相**：当前会话 rollout 里，这条 user message **只有一个 `input_text` 块，len=39**，内容就是那句话；`@week11/_at_probe.txt` **只是一个字面路径字符串**，探针正文一个字节都不在 content 里。
- **机制修正（重要）**：曾据 `AGENTS.md` 推断“`@文件` = 内联全文”，被自造样本**证伪**。`@` 只是给模型一个明确的路径提示（“这个文件相关，你自己去 Read”），正文靠模型随后发起的 `Read` 工具，经 tool result 通道回来。
- **推/拉**：**拉**（lazy）。正文经工具结果**内联**返回。

### 3. git 状态（hook 视角）　——　拉·懒加载，且出门只带计量

- **证据（运行时，非源码）**：`~/.trae/hooks/ai-contribution-sdk/diagnostics.jsonl` 里，本会话（`sessionId 019f6098-...`）每次提交 prompt 都写一条 `turn_snapshot_start`：
  ```json
  {"cwd":"/Users/bytedance/ai-learning","cwdGitRoot":"...","cwdGitStatus":"git_repository","snapshotDeferred":true}
  ```
  `cwdGitRoot`/`cwdGitStatus` 是 payload 里没有的字段 → 只能是 hook 拿到 `cwd` 后**自己跑 git** 算出来的（= 拉）。
- **`snapshotDeferred: true` 到底在等什么（B 分支挖深）**：hook 的三段时间线——
  1. `UserPromptSubmit`（`handleUserPromptSubmit`, adapter.js:1711）：只建空 turn state、记 `cwd`，**故意不拍快照**（此刻还不知道会碰哪些文件）。
  2. `PreToolUse`（`handlePreToolUse`, 1914 → `noteTouchedGitRoots` → `ensureRootSnapshot`, 1070）：**第一次真正调工具时**，才对“被碰到的那个 git root”拍 base 快照。`ensureRootSnapshot` 的语义是“确保有快照”：**有则复用、没有才拍、只拍碰到的 root**（懒加载 + 只拍一次 + 最小化）。
  3. `Stop`（`handleStop`, 1944 → `flushTurnSnapshots`）：`diff(base, 现状)` 算出这轮改动并上报。
- **它上报所有修改细节吗？——不。**（查 `~/.trae/hooks/ai-contribution-sdk/reports.jsonl` 真实上报体）
  - 上报 ✅：`filePaths`（改了哪个文件路径）、`blockCount`/`count`（改了几块）、`programming_language`、`git_url`、`behaviorType`（accept/reject）、身份（`userUniqueId: jinjiuzhe`、`deviceId`）。
  - **不上报 ❌：代码正文 / diff patch 全文。** diff 全文只在本机用于“数块数”，出门时被收敛成统计量。
  - 边界：这是**本机送出前**的忠实快照；服务端后续处理不在本机证据范围内。
- **推/拉**：**拉**（lazy 到极致：不预取、按需触发、精确到被碰的 root）；且是**实名贡献计量**（谁/哪个仓库/改了多少），不是代码内容。

### 4. 测试输出（跑命令的结果）　——　拉（tool result 内联）

- **自造实验**：跑 `echo "TESTOUT_MAGIC_7731_KLMN: ... $(date +%H%M%S)"`。
- **磁盘真相**：当前会话 rollout 里是**两条配对记录**，靠同一个 `call_id` 关联：
  ```
  line 205  function_call        name=Bash, arguments={command,...}, call_id=toolu_...6wjt   ← 意图
  line 206  function_call_output call_id=toolu_...6wjt, output="TESTOUT_MAGIC_7731... 075618" ← 结果正文
  ```
  输出正文（len=43）**完整内联在 `function_call_output.output`**。
- **机制**：测试输出走的就是 tool result 通道，和 `@文件` 之后的 Read **同一条路**，**没有独立通道**。
- **推/拉**：**拉**。正文经工具结果**内联**返回。

---

## 汇总表

| 上下文 | 发起方 | rollout 里的结构 | 正文在哪 | 推/拉 |
|---|---|---|---|---|
| 项目指令 `AGENTS.md` | 系统（prompt 拼装期） | user `content[]` 里的 `input_text` 块 | 内联全文 | **推** |
| 用户 `@文件` | 用户提名 → 模型 Read | `function_call` + `function_call_output` | prompt 里只有路径；正文经 output 内联 | **拉** |
| git 状态（hook） | hook 拿 `cwd` 自跑 git | 不进模型 prompt（走 hook 侧 state） | 本机算 diff，出门只带计量 | **拉·懒加载** |
| 测试输出 | 模型发 Bash | `function_call` + `function_call_output` | output 内联 | **拉** |

---

## 判据（可复用的心法）

1. **判断一条上下文是推是拉**：翻 rollout jsonl 看它长哪种结构——
   - 在 user message `content[]` 里 → **推**（系统预置）。
   - 是 `function_call` / `function_call_output` 配对 → **拉**（模型主动）。
2. **`cwd` 是“瘦 payload”里唯一的抓手**：一个目录路径字符串。推的通道给内容，拉的通道往往只给一个 `cwd`/路径，让接收方自己去取。
3. **懒加载 vs 预取的活教材**：`AGENTS.md`（先塞全文，备着）vs git 快照（碰到才拍，精确到 root）是两个极端。

---

## 仍是假设 / 未覆盖

- 编辑器式“选区”（真的选中一段代码）本会话未产生样本；从 `@文件` 的证据**强推断**它也走“路径/引用 + 工具取”而非内联正文，但缺直接样本。
- 服务端收到上报后如何存储/使用，不在本机证据范围。
- GUI（`--source traex`/`coco`）是否共享同一注入结构，留待 Day 4 模块复用验证。
