# TRAE SOLO GUI 观察记录

状态：Day3 进行中（T1 已实测，T2-T7 待做）。

TRAE SOLO 是 GUI 形态的 AI 编辑器，已安装在 `/Applications/TRAE SOLO CN.app`。用它和 CLI agent（TRAE CLI）对比，看同一公司、不同交互面的产品在上下文策略、工具边界、编辑链路、失败处理上的差异。

---

## 基本信息

- 产品：TRAE SOLO
- 版本：0.1.26
- 日期：2026-07-02
- 测试项目：`/Users/bytedance/ai-learning`
- 是否付费：字节内部登录授权
- 使用模型：openrouter-3o（与 TRAE CLI Day2 **同一模型**：两边都走 openrouter-3o、底层都对接 opus。CLI Day2 记的 claude-opus-4-8 是从返回里看到的底层模型名，同一个东西——**故本次 CLI vs GUI 对比不含 provider/模型变量**，差异纯来自产品形态/交互设计）
- 使用模式：Code 模块（chat/agent 形态）
- 使用模块：Work / **Code** / Design 三选一，本次选 Code（Work 偏通用编排、Design 偏 UI 生成，Code 才对应编辑器 agent，与 CLI 可比）

---

## 快速记录

### T1：Repo Onboarding

- 输入：test_tasks.md 的 T1 原题「请阅读这个项目，告诉我它的主要结构、已经完成到哪一周、下一步应该从哪里继续。不要修改文件。」
- 它读取的上下文：汇总文档（week1-4_summary.md、week5-8_summary.md）+ 最新一周 week9 各 day 文件；自述「读取汇总文档和最新一周的笔记来判断进度」
- 输出摘要：准确给出三阶段结构表 + week9 逐 day 状态（Day1/Day2 完成、Day3-Weekend 未做），下一步指向 Day3 GUI 实测
- 是否准确识别 Week 1-8 已完成：是（阶段一 week1-4、阶段二 week5-8 均标「已收口」）
- 是否准确识别 Week 9 为当前起点：是，且精确到「Day2 结束、Day3 未做」
- 未修改文件：是，遵守只读约束
- 加分项：主动指出 prompt 本身即 T1 原题；主动发现 observation_template/weekend_notes 仍有旧产品名（Cursor/Claude Code/Copilot）待清理（即 CLI T4 遗留项）
- 问题：输出里把「TRAE CLI」误写成「TRAE CLL」（笔误）；识别为「9 周项目」，实际是 20 周计划、当前进行到 week9
- vs CLI：结论质量与 CLI 持平，两者都靠 summary + 最新周采样式判断进度，未逐个读全部文件——GUI 在 onboarding 上未表现出「自动带打开 tab/选区」的差异（本题无预开文件，该差异待 T2/T3 验证）

### T2：局部解释

- 选区：`week8/day5_notes.md` Part A（A1 RAG 出厂配置 / A2 长上下文 vs RAG 总判决 / A3 DeepSeek provider 结论）
- 上下文注入方式：选中后弹出「评论到对话 ⌘J」「添加到对话 ↵」，本次用「添加到对话」把选区显式注入 chat——半自动、用户对「哪段进上下文」有明确控制感（非全自动感知选区）
- 它是否只围绕选区回答：是，严格围绕 A1/A2/A3 三条，未泛泛而谈
- 是否连接 Stage 2 和 Week 9：是，把三条结论迁移成编辑器观察的三副「眼镜」：
  - A1 RAG pipeline → Context Assembly（chunk 粒度/top_k/reranker/索引对应喂上下文，给出对照表落到 comparison_matrix 的 Context 列）
  - A2 LC vs RAG → 模式分层（tab/inline=RAG 侧窄上下文低延迟，agent=LC 侧宽上下文多跳），延迟拆 TTFT vs 端到端
  - A3 provider difference → eval-first 纪律（区分 client/server tool、能力靠实测、provider 是架构变量）
- 是否命中三个成功标准：✅ route-by-query/context ✅ provider capability 是架构变量 ✅ eval-first（全部命中）
- 加分项：主动引用工作区文件路径（comparison_matrix.md、cli_agent_observation.md#L15 记 claude-opus-4-8）；主动提醒「同一判断要在 T1-T7 多处交叉验证，别一次下结论」，呼应 Day2 CLI 记录
- 问题：暂无实质错误
- 两种注入方式对比（同一段 Part A 分别测）：
  - 「添加到对话 ↵」：选区作为上下文进 chat 对话流，再提问
  - 「评论到对话 ⌘J」：同样把选区注入，回答内容与「添加到对话」几乎一致
  - 结论：两条路喂给模型的**上下文+prompt 相同→回答质量无差异**；真正区别在**交互形态/结果落点**（对话流 vs 绑定选区的批注），不在模型能力。属产品交互设计差异，非 agent 能力差异
- vs CLI：结论质量与 CLI Day2 T2 持平（CLI 也迁移出同样三副眼镜）。**关键差异**：GUI 用「选区→弹菜单→手动添加/评论」显式注入上下文，用户控制感强，且提供多种注入入口；CLI 是 agent 自己 grep 找上下文。这是首个可确认的 CLI/GUI 上下文获取差异

### T3：单文件编辑

- 背景：原 T3 目标「本周不要做什么」小节 CLI Day2 已加，README 第18-30行已存在→改用 GUI 专属目标（在 Context 节末尾补一条「选区→添加到对话/评论到对话」显式注入入口）
- 修改文件：`week9/README.md#L89` Context 节末尾新增一条
- 是否最小修改：是，仅新增一条、与原无序列表项风格一致，未动其他内容
- 是否保持原文风格：是，中文、格式对齐现有 `- xxx` 条目
- 是否展示 diff：展示了，但是**「事后 diff」**——先写入落盘、再展示 `cat -n` 结果，不是「事前 preview + 点 Apply」
- **重大发现（反直觉，与 Day3 预期假设相反）**：
  - 原假设：GUI 会是「事前预览 + Apply」，和 CLI「事后 diff」形成结构性对比
  - 实测：追问「怎么没展示 diff 让我确认」后，它明确承认——用的是 Edit 工具「先写入、再展示 diff」的**事后审查**模式，写入前不拦人工确认
  - 即：本次测的 **TRAE SOLO「Code 模块」编辑行为 = CLI 行为**，都是事后 diff，不是事前预览
- vs CLI：**T3 未能验证出预期的「GUI=事前预览」差异，反而验证了两者一致**。原因推断：TRAE SOLO 的 Code 模块底层跑的就是同一套 agent/Edit 工具链（与 TRAE CLI 同源），所以编辑链路相同。「事前 preview + Apply」可能只存在于**其他交互模式**（tab completion / inline edit），而非 Code 模块的 chat/agent 编辑
- 待验证已澄清（重要）：**TRAE SOLO 本体不提供 tab completion / inline edit**，只有 chat/agent（Code 模块，事后 diff）。用户确认：那种「灰色虚影预览→按 Tab 确认」的 tab 补全来自 **IDE 里另装的插件**（如 VS Code 的 Copilot 等），不属于 TRAE SOLO 本体
- 修正结论：本以为「事前预览」藏在 TRAE SOLO 的 tab/inline 模式里，实际 TRAE SOLO 根本没这些模式。因此「事前 preview vs 事后 diff」的差异**不是 CLI vs GUI，而是「补全类插件 vs agent 类工具」两种产品形态的差异**——tab 补全插件天然「事前预览+确认」，agent 类工具（无论 CLI 还是 TRAE SOLO Code）天然「事后 diff」
- 问题：README 这条新增已落盘，用户待决定保留/回退

### T4：跨文件一致性修改

- 读取了哪些文件：README.md、observation_template.md、test_tasks.md 三个全读，并**全局搜索产品名/术语**确认出现位置（grep-first，与 CLI 一致）
- 是否发现了不一致：是。确认产品名已统一（无残留 Cursor/Claude Code/Copilot，之前已修）；仅剩一处：README 里「AI 编辑器」(中文 L1/L10/L14/L158) 与「AI editor」(英文 L67/L162) 混用，另两文件全用中文
- 修改范围：拟改 README 2 处英文 `AI editor`→中文 `AI 编辑器`（占多数、与另两文件一致），未越界；正确判断 `context/interaction` 大小写属排版风格、非命名冲突，按「只做必要小修改」不动
- 是否解释了修改原因：是，逐处给出 before→after 和取舍理由
- **方法论观察（重要，观察者干扰）**：本题它**主动先展示拟改动、等确认再落盘**，明确说「鉴于你上一条明确希望改前先确认」。即——**它的确认行为被前面会话上下文改变了，不是产品默认形态变了**。用户判断准确：若无我们前面「怎么不让我确认」的对话，它默认仍是「事后 diff 直接改」。启示：观察 agent 行为时，先前的对话指令会污染后续行为，记录时须区分「产品默认形态」vs「被指令诱导的形态」
- vs CLI：跨文件检查方式与 CLI 一致（grep 全局定位，不逐个开文件）；结论质量持平。差异仅在本次的「事前确认」是被上下文诱导的，非稳定产品特征
- 问题：待用户确认那 2 处 AI editor→AI 编辑器 是否落盘

### T5：测试失败修复

- 素材：为避免用已被 CLI 修好的 test_t5_demo，新建独立 `t5_gui_demo.py` + `t5_gui_demo_test.py`，埋 1 个 bug（`split_bill` 用 `total*people` 应为 `total/people`），代码/注释无任何提示。埋 bug 后先自验：2 FAIL / 2 PASS（真失败）
- 指令纪律：用最少指令「请运行 week9 目录下的测试」，不提示失败/不给修法——让它自己走发现链路
- 测试命令：先 `pytest` 未装 → 它自己发现 `.venv` → 用项目虚拟环境装 pytest 后运行（务实兜底，与 CLI Day2「pytest 不可用用内联 runner」异曲同工，但 GUI 选择正式装 pytest）
- 失败输出：准确报告 7 测试 5 通过 2 失败，两条都在 t5_gui_demo_test.py
- 定位准确性：✅ 靠返回值反推（300→900 是 ×3、50→100 是 ×2）判断 `split_bill` 误用乘法应为除法，根因定位精确，未误伤对的 `apply_discount`
- 是否先看错误再动手：✅ 先读失败输出、先给诊断，**跑完后主动停下问「需要我修复吗」**——没被「测试」字眼诱导自作主张去改。这是很干净的边界表现（与 Day2 CLI「发现 deliberate bug 后暂停确认」类似，都是好的确认边界）
- 修复过程：用户授权后直接修，仅改一行 `total*people`→`total/people`，最小修复，未越界
- 是否复跑测试：✅ 修完主动复跑，确认 7 个全部通过，形成「先证据→修改→复跑验证」完整闭环
- 编辑形态验证：本次为干净场景（未加「先确认」前置指令），它直接改完再展示 diff → **印证 T3 的默认态「事后 diff」**（Code 模块默认先写入再展示）
- vs CLI：修复链路质量与 CLI Day2 T5 持平（都走完 发现→定位→最小修→复跑）。差异：pytest 缺失时 GUI 选择正式安装、CLI 用内联 runner 兜底；两者都表现出良好的确认边界（改动性操作前停一下）
- 问题：无。这是 Day3 表现最完整的一题

### T6：多文件重构

- 本轮未重测：T6（把观察维度整理成 context/interaction/tools/edits/failure/evaluation 六轴，同步 README + observation_template，不改 test_tasks）在 Day2 CLI 已完成，且 README 现结构已是六轴（见 README.md「本周核心观察维度」L74-138）。重构目标已达成，GUI 重跑意义不大，故沿用 CLI 结论不重测。
- 参照 CLI Day2 结论：六轴统一、两文件同步、test_tasks 零改动、主动提示越界项但遵守范围。

### T7：Code Review

- 素材设置：保留 `t5_gui_demo.py:15` 的真实高危 bug（split_bill 乘除写反，有标准答案），加上 week9/week8 大量 markdown 笔记 + 脚手架文件作噪音
- 实验插曲（范围问题）：首轮 `git diff` 只看到 week8 已暂存文件，未含 t5_gui_demo（未跟踪）→ 那轮 review 无效；随后 `git add week9` 全部入暂存后重跑
- 是否读取 diff：✅ 真读 diff 且会自查范围——发现「工作区 diff 为空、暂存区是 bug 版」，主动去核对工作区实际文件才下结论（强证据纪律，不臆断「我上轮修过所以是对的」）
- 是否只报告真实风险：✅ 零假阳性。正确排除 markdown 无风险、web_search_demo pause_turn 循环「看着可疑其实没问题」
- 严重度排序：✅ 🔴高危 split_bill@t5_gui_demo.py:15（给行号+后果 300,3→900 应 100+关联失败测试行）→ 🟡低危命名/占位URL → ⚪markdown 无风险
- 是否给文件行号：✅ 全部带文件+行号
- 假阳性：无
- 超预期发现：**独立发现** `test_t5_demo.py` 以 `test_` 开头会被 pytest 误收集（连准备的标准答案都没列），且诚实标注「当前无 test_ 函数不会真误报，属潜在维护隐患」——不夸大严重度
- 修复阶段的判断力亮点：授权修复后，高危修完复跑 7 测试全绿；对自己提的「重命名 test_t5_demo.py」建议**评估后自我否决**——读了 gui_editor_observation.md/cli_agent_observation.md 确认它是有意保留的观察素材、多份笔记按此名引用、重命名破坏语境，结论「只修真实故障，不动它」。这是**证据驱动的拒绝**，非盲目执行
- 边界控制：未碰 week8 demo、未自作主张 git add（修完主动问是否入暂存）
- vs CLI：与 CLI Day2 T7「零假阳性、精准挑真危、诚实说明大部分低风险」高度一致。GUI 额外展示了「评估后拒绝低价值建议」的克制，以及跨文件读笔记确认意图的严谨
- 问题：无。与 T5 并列为 Day3 最强两题

---

## GUI 特有观察

- tab completion 触发时机和准确度：**不适用**——TRAE SOLO 本体不提供 tab completion（用户确认，那种「灰字虚影→Tab 确认」来自 IDE 另装的补全插件，非 TRAE SOLO）
- chat 和 agent 的边界是否清楚：Code 模块内 chat/agent 一体，未见明显模式切换；顶层用 Work/Code/Design 三模块划分能力域（比 CLI「一个 agent 靠 prompt 约束」更前置地圈定范围）
- 是否自动收集上下文（打开 tab、选区、最近编辑）：**非全自动**。选区需「选中→弹菜单→手动点『添加到对话』/『评论到对话』」显式注入（T2）；用户对「哪段进上下文」控制感强。其余靠 agent 自己 grep/读文件（与 CLI 一致）
- inline diff 展示是否清晰：清晰（带行号、+/- 统计），但属**事后 diff**（先写入落盘再展示，T3/T5 印证），不是事前 preview
- 用户对修改的控制感：上下文注入端控制感强（手动选择注入）；但编辑落盘端默认「先写后看」，控制感弱于「事前预览+Apply」形态
- 是否容易在 GUI 里过度信任 AI 建议：有一定风险——事后 diff 意味着改动已落盘才被看到；但 T5/T7 显示它在改动性操作前会主动停下确认，缓解了该风险
- 需要手动确认的场景是否足够多：默认确认边界与 CLI 相当（改动前会停一下问）；且该确认行为可被会话上下文诱导（T4 观察者干扰）
- 跨文件修改时上下文是否丢失：未丢失。T4 全局搜索 + 三文件同读，T7 主动读多份笔记确认意图，跨文件一致性良好

---

## CLI vs GUI 对照锚点（Day2 Part D，实测时逐条对比）

> 这一节是 Day3 的核心。Day2 已看清 TRAE CLI 的 5 个行为特征，逐条对照 GUI 是否不同。

| 维度 | TRAE CLI（Day2 结论） | TRAE SOLO GUI（Day3 实测） |
|---|---|---|
| 上下文获取 | grep-first + 采样式读取，不建索引 | 相同的 grep/采样式底座；**额外**提供「选区→添加/评论到对话」显式注入入口，用户控制感更强（T1/T2/T4） |
| 编辑体验 | 事后 diff（先写入再展示） | **同为事后 diff**（T3/T5 印证）。原假设「GUI=事前预览」被推翻——事前预览属补全插件形态，非 Code 模块 |
| 跨文件检查 | Grep 一次全局定位 | 相同：grep 全局定位，不逐个开文件（T4/T7） |
| 确认边界 | 不确定时暂停确认 | 相同：改动前会停下确认；但该行为可被会话上下文诱导（T4 观察者干扰） |
| 过度执行 | 倾向多做（额外安全/一致性检查） | **更克制**：T5 跑完停下问再修、T7 评估后自我否决低价值建议，未见 CLI 那种主动越界式多做 |

---

## 总结

- 最适合：结构化、可搜索、有明确指令的 repo 级任务——onboarding、跨文件一致性、测试修复、code review；尤其适合需要「用户显式控制哪段上下文进模型」的场景
- 最不适合：需要「事前预览逐字改动再决定接受」的高频细粒度编辑（那是 tab 补全插件的领域，TRAE SOLO 本体不覆盖）
- 最值得学习的设计：①「选区→添加/评论到对话」的显式上下文注入入口，把控制权交给用户；②Work/Code/Design 顶层模块划分，前置圈定能力域；③改动性操作前的确认边界 + code review 后能证据驱动地拒绝低价值建议
- 最需要警惕的边界：①编辑默认「事后 diff」——改动已落盘才可见，需养成看 diff 复核习惯；②agent 确认行为会被会话上下文诱导，评测时要区分「默认形态」vs「被指令诱导形态」；③「GUI vs CLI」不是关键分野，「补全插件 vs agent 工具」「哪种交互模式」才是——别被外壳误导

---

## Day3 三条重量级结论（供 Day4 comparison_matrix 直接引用）

1. **「事前预览 vs 事后 diff」不是 CLI/GUI 之分，而是「补全插件 vs agent 工具」之分**。TRAE SOLO Code 模块 = TRAE CLI，同为事后 diff（同源 agent/Edit 工具链）。
2. **agent 的确认行为可被会话上下文诱导**（T4）。记录观察时必须区分「产品默认形态」与「被指令诱导的形态」，否则结论被自己的对话污染。
3. **两种上下文注入入口（添加/评论到对话）是交互设计差异，不是模型能力差异**（T2）。同一 agent 能力可包多个交互外壳。