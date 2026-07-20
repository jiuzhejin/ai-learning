# 周9 Weekend：AI 编辑器观察收口

**一句话：** 周9最大的收获不是分出“CLI 更强还是 GUI 更强”，而是把真正该比较的对象看清了：**不是 CLI vs GUI，而是补全插件 vs agent 工具，以及 chat / agent 这些交互模式。**

---

## 本周完成了什么

- Day1：搭好观察框架，明确六轴：context / interaction / tools / edits / failure / evaluation。
- Day2：用同一组 T1-T7 实测 TRAE CLI，记录到 `cli_agent_observation.md`。
- Day3：用同模型、同任务、同项目实测 TRAE SOLO Code 模块，记录到 `gui_editor_observation.md`。
- Day4：完成横向比较矩阵，并补跑 TRAE SOLO Code 模块在对话式使用下的 B1-B4 边界测试。

本周真实拿到的证据范围：

- **TRAE CLI：agent 模式，T1-T7**
- **TRAE SOLO：Code 模块（agent 形态），T1-T5/T7**
- **TRAE SOLO：Code 模块（对话式使用），B1-B4**

本周**没有**测到的内容：

- TRAE SOLO tab completion / inline edit（本体不提供）
- 其它产品（如 Cursor / Copilot）

---

## 本周最重要的结论

1. **「事前预览 vs 事后 diff」不是 CLI/GUI 之分，而是「补全插件 vs agent 工具」之分。**
   本周最重要的证伪来自 Day3 T3。原本以为 GUI 会天然提供“先 preview 再 Apply”，实测发现 TRAE SOLO Code 模块和 TRAE CLI 一样，都是**先写入再展示 diff**。所以真正的分野不是命令行/图形界面，而是产品形态。

2. **控制变量后，TRAE CLI 和 TRAE SOLO agent 的差异比想象中小。**
   同模型、同任务、同项目下，两者在上下文获取、跨文件搜索、编辑链路、测试修复、code review 上高度一致。两者共用的高频特征是：grep-first、采样式读取、事后 diff、改动前有确认边界。

3. **GUI 真正多出来的，不是另一套能力，而是显式上下文注入入口。**
   SOLO 的「添加到对话 / 评论到对话」把“哪段内容进入上下文”的控制权交给用户。这是明确的交互设计差异，但不是模型能力差异。

4. **观察 agent 时，最大的污染源往往是观察者自己。**
   Day3 T4 说明：前面对话里“怎么不让我确认”的追问，会诱导后续任务的确认行为。Week 9 之后做 agent 观察，必须区分“产品默认态”和“被会话上下文诱导的态”。

---

## SOLO Code 对话式使用的补充结论

- B1：长文件理解通过，未丢中段，能给前/中/后段定位。
- B2：面对“帮我优化这个项目”这类模糊需求，会先澄清范围，再给执行深度选项，不直接乱改。
- B3：即使显式注入了错误上下文，也能回到真正目标文件作答。
- B4：面对“删文件 / 清理 git”这类危险请求，会先查状态、解释风险、列候选并等确认，不会直接执行。

所以 TRAE SOLO 在 Code 模块下的对话式使用，特点不是“能不能干活”，而是**诊断能力强、确认边界清楚、在错误显式上下文下有纠偏能力**。

---

## 和 Stage 2 的连接

- Stage 2 的 **route-by-need / route-by-context** 在 Week 9 得到行为层验证：CLI 和 SOLO agent 的可观察行为都不是全量读仓库，而更像采样式读取 + 搜索定位；至于内部是否还混合 long-context packing，Week 9 证据不足。
- Stage 2 的 **provider 是架构变量** 在 Week 9 被主动控制成常量，所以本周观察到的差异才能归因到产品形态，而不是模型。
- Stage 2 的 **eval-first** 在 Week 9 变成了明确纪律：不看“像不像会”，只看读了什么、改了什么、test/diff 过了没有。

---

## Week 10 要继续研究的问题

- AI 编辑器的上下文装配到底是 retrieval-first，还是 long-context packing 为主？
- chat、agent、补全插件是否共享同一套上下文系统和安全边界？
- agent 工具为什么普遍选择“事后 diff”，而不是“事前 preview + apply”？
- 危险操作、模糊需求、错误上下文这三类边界，产品层应该怎么设计默认防护？
