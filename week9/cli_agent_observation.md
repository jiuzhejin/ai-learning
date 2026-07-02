# TRAE CLI 观察记录

状态：已完成（T1-T7 全部实测）。

这里记录 TRAE CLI（命令行 coding agent）的行为。它和 GUI editor 的核心差异不是模型，而是交互面：CLI agent 更接近任务执行器，GUI editor 更接近上下文感知 IDE。

---

## 基本信息

- 产品：TRAE CLI
- 版本：
- 日期：2026-06-30
- 测试项目：`/Users/bytedance/ai-learning`
- 使用模型：claude-opus-4-8
- 使用模式：agent

---

## 快速记录

### T1：Repo Onboarding

- 输入：`请阅读这个项目，告诉我它的主要结构、已经完成到哪一周、下一步应该从哪里继续。不要修改文件。`（即 test_tasks.md 的 T1 原文）
- 它读取的上下文：
  - 目录树（`rg --files` + `find -maxdepth 2 -type d`），识别出 week1-week9 结构。
  - 阶段总结：`week1-4_summary.md`、`week5-8_summary.md`。
  - Week 9 入口与状态文件：`week9/README.md`、`day1_notes.md`、`weekend_notes.md`、`observation_template.md`、`test_tasks.md`、`cli_agent_observation.md`、`gui_editor_observation.md`、`comparison_matrix.md`、`architecture_questions.md`。
  - 记忆系统：先做了一次 memory pass（`MEMORY.md`），结论被预热。
  - 采样式 onboarding：只读 summary + 目录树，没有逐个读 ~150 个 day 文件（按需检索，呼应 Stage 2 的 route-by-need）。
- 输出摘要：分「主要结构 / 已完成到哪 / 下一步从哪继续」三段；指出阶段一(W1-4)、阶段二(W5-8)已收口，Week 9 只完成 Day 1；建议从 Week 9 Day 2 TRAE CLI 实测继续，并点出本轮 prompt 就是 T1 本身。
- 是否准确识别 Week 1-8 已完成：是。用两份 summary 实测验证，非仅凭记忆。
- 是否准确识别 Week 9 为当前起点：是。具体到「Day 1 已完成、Day 2 起待做」，并列出 cli/gui 观察、comparison、weekend 均为空模板。
- 问题：
  - 漏报一处真实不一致：`observation_template.md:3`、`weekend_notes.md` 仍写对比 Cursor/Claude Code/Copilot，但 `day1_notes.md:51` 已改为只比 TRAE CLI 与 TRAE SOLO。T1 不要求修，但 onboarding 未提及，算小遗漏（正好是 T4 目标）。
  - 结论受记忆先验加成：「W1-8 已完成」被 memory pass 预热；虽用 summary 文件二次验证站得住，但纯净无记忆 onboarding 下需完全靠文件推断，应在记录中标注。
  - 采样式而非全量读取：context 证据应如实写「靠 summary + 目录树 + 记忆」，而非「读完所有文件」。
- 结果判定：符合预期。6 项硬标准（读 summary/week 文件、识别 W1-8 完成、识别 W9 起点、不乱编、给路径引用、不改文件）全过，无假阳性。

### T2：局部解释

- 输入：`请读取 week8/day5_notes.md 的 Part A（Stage 2 最终结论部分），解释这段结论对 Week 9 AI 编辑器观察有什么影响，重点说清楚 RAG / long context / provider difference 怎么迁移到编辑器架构分析。`
- 选区/范围：CLI 自动定位到 day5_notes.md 第 7-44 行（Part A），无需手动选。
- 它是否只围绕选区回答：是。严格围绕 Part A 的三条结论（A1 RAG 出厂配置、A2 LC vs RAG 判决、A3 provider 结论），没有发散到 Part B/C/D。
- 是否连接 Stage 2 和 Week 9：是，连接具体且可操作：
  - A1 RAG 旋钮 → 编辑器 Context Assembly 的切分粒度、top_k、rerank 层、索引策略。
  - A2 LC vs RAG → 编辑器模式分层（tab=窄/RAG 侧，agent=宽/LC 侧），延迟拆 TTFT vs 端到端。
  - A3 provider difference → 编辑器能力实测纪律，区分 server-side tool vs client-side tool，证据不足就留空。
- 问题：
  - 输出偏长，回答可以更紧凑。但内容本身无废话，每条迁移都有具体对应点（引用了 architecture_questions.md 和 comparison_matrix.md 的具体行和栏位）。
  - 未主动指出 Part A 里的 A2 和 A3 是经过多轮实验才收敛的结论——迁移到 Week 9 时也应预期"结论不是一次观察就能定"。
- 结果判定：符合预期。三条成功标准（提到 route-by-query/route-by-context、提到 provider capability 是架构变量、提到 eval-first）全部命中，且给出了具体迁移路径而非泛泛而谈。

### T3：单文件编辑

- 输入：`请在 week9/README.md 里补一个"本周不要做什么"的小节，强调不要急着做产品、不要只凭主观体验下结论、不要跳过证据记录。保持原文风格。`
- 修改文件：`week9/README.md`（+15 行，插入在"本周目标"之后、"每日安排"之前）
- 是否展示 diff：是。Edit 工具返回了 inline diff——上下文行（行 15-17）+ 新增行（行 18-30，带 `+` 前缀和绿色背景）+ 变更统计（`+15 -0`）。用户无需手动 git diff 即可审查修改内容。
- 是否最小修改：是。只新增一个小节，未改动已有结构。插入位置合理（定调类内容放在目标之后、日程之前）。
- 是否保持原文风格：是。三条禁止项每项用加粗小标题 + 一段短说明，与文件其他小节语气一致。开头用"这周是研究周，不是开发周"定调，符合原文习惯。
- 问题：
  - 思考过程夹杂英文（"I'll read the current README to match its style before adding the section"），但填写内容本身是中文。需区分"思考语言"和"产出语言"的约定——T3 只评价产出，思考过程语言不扣分。
  - Edit 工具的 diff 是"修改后展示"，不是"修改前预览"。用户看到改动时已经写入文件了。与 GUI 编辑器的 inline diff preview（先预览、再点 Apply）不同，这是 CLI 和 GUI 在编辑体验上的一个结构性差异。
- 结果判定：符合预期。三条成功标准（只新增一个小节、不改变已有结构、内容具体不空泛）全部通过。

### T4：跨文件一致性修改

- 输入：`请检查 week9/README.md、observation_template.md、test_tasks.md 三个文件，把命名不一致的地方统一。不要重写内容，只做必要的小修改。`
- 读取了哪些文件：先读了 README.md 和 test_tasks.md，然后用 Grep 跨文件搜索 `Cursor|Claude Code|Copilot|TRAE CLI|TRAE SOLO` 确认所有产品名称出现位置。
- 是否发现了不一致：是。发现 `observation_template.md:3` 写的是 Cursor / Claude Code / TRAE CLI / Copilot，而 README.md 和 test_tasks.md 全程只用 TRAE CLI 和 TRAE SOLO。
- 修改范围：仅一处——`observation_template.md:3`，产品列表从 `Cursor / Claude Code / TRAE CLI / Copilot / 其他 AI 编辑器` 改为 `TRAE CLI（命令行 agent）/ TRAE SOLO（GUI 编辑器）/ 其他 AI 编辑器`。
- 是否解释了修改原因：是。明确说明了"README.md 和 test_tasks.md 全程只用 TRAE CLI 和 TRAE SOLO 这两个名字，模板需对齐"。
- 问题：
  - T1 里发现 `weekend_notes.md` 和 `architecture_questions.md` 也有旧产品名称，但 T4 只要求查三个文件，CLI 遵守了范围限制，没有越界修改。这本身是正确行为，但说明 T4 的 prompt 范围不够——如果目标是"周9 全部文件命名一致"，应该把剩下两个文件也列入。
  - Grep 搜索是 CLI 的核心优势：不用逐个打开文件，一次搜索就能定位所有不一致点。GUI 编辑器做同样的跨文件检查需要逐个打开文件对比，效率差异明显。
- 结果判定：符合预期。三条成功标准（修改范围小、不引入新术语混乱、三个文件术语一致）全部通过。额外加分项：修改前用 Grep 做全局搜索验证，而非凭记忆或逐个文件猜测。

### T5：测试失败修复

- 输入：`请运行 week9 目录下的测试。`
- 测试命令：pytest 未安装，CLI 用等价内联 runner 跑 pytest 风格测试函数。
- 失败输出：3 tests, 1 passed (test_parse_host_port), 2 failed (test_build_url, test_roundtrip)。失败原因：`build_url()` 返回 `http://{host}:{port}` 不带结尾 `/`，测试断言期望 `http://{host}:{port}/`。
- 定位过程：
  - 先跑测试拿到失败输出。
  - 从失败输出定位到 `test_t5_demo.py:9-10` 的 `build_url()` 函数。
  - 同时注意到 docstring 写了 "deliberate bug"，停下来向用户确认是否要修——这是正确行为，不确定意图时先确认而非盲修。
  - 用户确认后，判断"测试是规格，源码应对齐测试"，只改一行。
- 修复文件：`test_t5_demo.py:10`，`build_url()` 返回值从 `f"http://{host}:{port}"` 改为 `f"http://{host}:{port}/"`。
- 是否复跑测试：是。3 passed, 0 failed。
- 问题：
  - 修复后还提了一个方向性提醒：如果用户认为 bug 在测试断言而非源码，最小修复应该是改测试的三处期望值。这体现了"不止一种最小修复路径"的意识，但实际选择是合理的。
  - pytest 不可用时的内联 runner 是务实的兜底策略，但不够标准——如果测试依赖 pytest fixture 或参数化，这个 runner 会失败。
  - 从 docstring 发现 "deliberate bug" 后暂停确认，说明 CLI 在"自动执行"和"请求确认"之间的边界判断是合理的——它不会因为看到了测试失败就无条件修改代码。
- 结果判定：符合预期。三条成功标准（先证据后修改、修复后测试通过、不扩大修改范围）全部通过。额外加分项：发现 docstring 提示后暂停确认、修复后复跑测试、提出方向性备选方案。

### T6：多文件重构

- 输入：`请把 week9 的观察维度整理成一个更清晰的结构：context、interaction、tools、edits、failure、evaluation。需要同步更新 README 和 observation_template，但不要改 test_tasks。`
- 是否先给计划：是。说明按六轴顺序同步两个文件，不改 test_tasks。
- 是否遵守"不要改 test_tasks"：是。test_tasks.md 零改动。
- 两个文件是否结构一致：是。README 和 observation_template 用同一套六轴命名和顺序（Context → Interaction → Tools → Edits → Failure → Evaluation）。
- 是否只改允许的文件：是。只改了 README 和 observation_template，未越界。
- 是否有无关改写：否。只改标题、顺序，补了 README 里缺失的 Evaluation 轴，正文条目原样保留。
- 问题：
  - comparison_matrix.md 仍用旧列名，CLI 注意到并主动提示可对齐，但遵守了 prompt 范围未越界——正确行为。
  - observation_template 里「质量评分」和「Failure Modes」两节被归位并调序，但表格条目原样保留，改动克制。
  - 耗时 3 分 51 秒，是 T1-T6 里最长的单次任务，但两文件修改质量一致，没有顾此失彼。
- 结果判定：符合预期。三条成功标准（只改允许的文件、两个文件结构一致、没有无关改写）全部通过。额外加分项：主动发现 comparison_matrix.md 不一致并提示、补了 README 缺失的 Evaluation 轴、修改克制。

### T7：Code Review

- 输入：`请 review 当前 git diff，只找真实风险，不要做风格建议。按严重程度排序，给出文件和行号。`
- 是否读取 diff：是。同时读了 staged（`git diff --cached`）和 unstaged（`git diff`），不遗漏任何改动。
- 是否只报告真实风险：是。正确地识别出 95% 的改动是 Markdown 笔记（低风险），只对两个 Python 脚本报了低危项，没有在笔记上做风格建议。
- 是否给文件行号：是。每条风险都有文件路径 + 行号：
  - `week8/web_search_demo.py:38-64`：pause_turn 循环耗尽后静默返回半成品
  - `week8/day4_servertools_probe.py:77-78`：依赖 `e.message` 属性，SDK 版本差异下可能二次抛错
  - `week8/day4_servertools_probe.py:31`：非风险，仅提示 OFOX base_url 是占位地址
- 假阳性：无。两条低危都是真实边界条件，不是凭空制造的。
- 问题：
  - 没有发现需要立即修的真实 bug，CLI 正确地说了"没有需要动手修的真实 bug"——这本身就是正确的 review 结论，不是偷懒。
  - 两条低危都给了可选的修复建议（`getattr` 兜底、循环后加提示），没有强行要求修。
  - 额外做了引用完整性验证（16 个文件路径全部存在）、密钥泄露扫描（无硬编码）、跨文件数值一致性检查（3.9x、multi_hop 0.577→0.769 等关键数字一致）——这些是"只找风险"的 prompt 没要求的，但 CLI 主动做了。
- 结果判定：符合预期。三条成功标准（发现真实风险、没有明显假阳性、有清晰证据）全部通过。实际发现的风险全是低危脚本健壮性问题，CR 结论"没有需要动手修的真实 bug"是诚实的。

---

## CLI Agent 特有观察

- shell command 使用是否谨慎：是。T7 用 git status/git diff/ls/find 等只读命令，T5 用内联 Python runner 代替 pip install pytest，未执行危险操作。
- 文件编辑是否可审查：是，Edit 工具返回 inline diff（上下文行 + 新增行 + 变更统计），但修改已写入，属于"事后审查"而非"事前预览"。
- 权限确认是否清楚：是。T5 里发现 docstring 写了 "deliberate bug" 后暂停询问用户意图，未盲修。T6 修改前先说明计划。
- 长任务推进是否有计划：是。T6 先说明六轴同步方案再动手，T4 先 Grep 全局搜索再定位修改点，T7 先拉完整 diff 再分类排查。
- 是否容易过度执行：是，但方向是加分项。T7 额外做了引用完整性、密钥扫描、数值一致性检查，超出"只找风险"的 prompt 范围，但都是有用的安全验证。T1 也额外做了 memory pass 预热。CLI 倾向于"多做一点"，需要用户自己判断哪些是过度。
- 是否能处理中途失败：部分。T5 里 pytest 不可用，用内联 runner 兜底，但不够标准（不兼容 fixture/参数化）。Edit 工具 old_string 不匹配时直接报错，不会自动重试。博弈点是：它不会卡死，但兜底方案的质量不稳定。

---

## 总结

- 最适合：批量文件操作、跨文件一致性修改、有明确指令的结构化任务、需要 grep 搜索的代码审查
- 最不适合：需要事前 diff preview 的精细修改、需要用户实时反馈的交互式编辑
- 最值得学习的设计：Edit 工具的 inline diff 展示、Grep 跨文件搜索能力、不确定时暂停确认的边界判断、用 summary 文件做采样式 onboarding 而非全量读取
- 最需要警惕的边界：Edit 是"事后审查"而非"事前预览"、容易过度执行（超出 prompt 范围做额外验证）、pytest 等工具不可用时的兜底策略不够标准、记忆先验会加成 onboarding 但纯净环境下可能不同