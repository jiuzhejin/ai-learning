# Week13 Day1 —— 定义 MVP 场景与验收标准

> 本周进入阶段四第一周：选一个场景，构建 MVP。
> 场景已锁定：把 Week12 的 `mini_agent` 从「一次性命令」升级成「本地交互式 coding agent MVP」。
> Day1 不写代码，只对齐三件事：三层命名、system 放哪、观测哪些数。

---

## 一、场景与「最小可用」定义

**场景：** 把 Week12 的一次性 `python3 agent.py "..."` 骨架，做成能「进去连续聊」的交互式本地 coding agent。

**为什么选它，不从零开：** Week12 已有可运行骨架（loop + read/edit/run + hook），这是「阶段三亲手搭 → 阶段四做成产品」最自然的承接，一周能做出自己敢用的东西，且直接喂给 Week14 调 prompt。

**最小可用（达成即算 MVP）：**

1. 能进去连续聊，`messages` 跨轮保留。
2. 每轮沿用已验证 loop：`tools → tool_calls → 本地执行 → 回执 → 模型收尾`。
3. 保留 Week12 安全边界：`edit_file` 唯一替换、`run_command` 过 hook。
4. 有上下文观测：亲眼看到「越聊越长、越聊越贵」。
5. 能优雅退出、能中断、有轮数保险丝。

---

## 二、要素1：从「一次性」到「交互式」= 加了一层循环，而且是三层不是两层

一开始以为是两层（外层会话 + 内层 agent loop），讨论中发现是**三层**——中间那层容易被无意识跳过。

用 Week12 那次 compare 举证：

```
python3 agent.py "对比 /tmp/hello.txt 和 /tmp/hello2.txt"
[TURN] 1   ← 模型说：我要 read A + read B
[TURN] 2   ← 模型说：读完了，这是最终答案（FINAL）
```

体感上这是**一轮对话**（问一次、答一次），但内层 `for` 转了**两次**。所以：

| 层 | 名字 | 是什么 | 边界 |
|---|---|---|---|
| 外层 | **session（会话）** | 整个 REPL，从启动到退出；那条只增不减的 `messages` | 启动 → 退出 |
| 中层 | **turn（一轮）** | 用户问一次 → agent 答你一次 | `input()` → `FINAL` |
| 内层 | **step（一步）** | 每次 `call_model`，模型每点一次工具 | 一次 `call_model` |

**关键纠偏：** Week12 代码里的 `for turn in range(MAX_TURNS)`、日志打的 `[TURN]`，其实站在**第 3 层（step）**，名字起偏了——它不是「一轮对话」，是「模型的一步」。

**锁定命名：**

- 会话 = `session`（外层 `while True`）
- 一轮 = `turn`（每次 `input()` 到 agent 答完）
- 一步 = `step`（现有那个 `for`，`MAX_TURNS` 顺手改叫 `MAX_STEPS`）

**Day2 骨架直接定了：** 最外面套 session 的 `while`，每次读到用户输入算一个 turn，turn 内部跑现有的 step `for`，`messages` 保留在最外层 session。

---

## 三、要素2：system 是「可改的单一锚点」，不是「可追加的流水账」

Week12 一次性脚本里 system 天然只有一条。会话化之后，问题变成：每来一个新 turn，system 要不要重塞？

**结论：只在 session 开局塞一次（选 B）。** 推论链：模型失忆 → 连续性靠本地 list 攒 → list 里只要有 system，每次 `call_model` 全量重发时它自动跟着发过去。所以 system 一直躺在 `messages[0]`，不需要每轮重放。

每轮重塞的两个坏处：

- **逻辑重复：** `messages` 里出现两条 `role:system`，语义打架，模型还得猜听哪条。
- **成本：** 每轮全量重发本就烧钱，再多塞一份 system 等于每轮白烧一份 system 的 token。

多想一步的收获——**「真要改 system，就去改开局那一条」**，由此提炼出两层的本质区别：

| | user / assistant / tool 消息 | system 消息 |
|---|---|---|
| 增长方式 | **append**，只增不减，流水账 | **原地改**，永远就那一条 |
| 位置 | 排在历史里，按时间顺序 | 钉死在 `messages[0]` |
| 典型场景 | 用户又问了一句、模型又调了个工具 | 换了套行为约定、加了条安全规则 |

**落到代码：** turn 到来 → append 一条 `{role:user}`；要调 agent 行为 → 改 `messages[0]["content"]`，而不是再 append 一条 system。（MVP 阶段大概率用不上改 system，但「要改改哪」已想清楚。）

---

## 四、要素3：观测哪些数，才看得出「越聊越贵」

初版报了四个数：轮次、inputToken、outputToken、预估价格。方向对，但讨论中修正了两个认知：

### 认知1：单轮 input token 本身就自带累计属性

疑问：「每轮 input 不就应该是累计值吗？都塞进 `messages` 了。」——**对。** 第 3 轮那次 `call_model` 发的是 system + 第1轮全部 + 第2轮全部 + 第3轮问题，`input=1840` 确实已含前两轮。看它 500→1200→1840 就能看出 list 在长大。

### 认知2：但「input 累计的量」≠「花掉的钱」

input 累计的是**发出去的快照大小**，不是**总花费**。同一段历史每轮都要重付一次：

| 轮 | 本轮 input（含全部历史） | 这轮花的钱 |
|---|---|---|
| 1 | 500 | 付 500 |
| 2 | 1200 | 付 1200 |
| 3 | 1840 | 付 1840 |

单轮 input 让你看到「历史快照在变大」；但实际烧掉的是 500+1200+1840=3540——**早期历史被反复计费**，这是单轮 input 看不出来的。所以还要一个 **session 累计花费**。

### 认知3：output 不累计

第 3 轮 output 只是第 3 轮模型吐的字，跟前两轮无关。所以「input 自带累计、output 不累计」——初版直觉只对 input 成立。

### MVP 每个 turn 结束打这一行（五个数）

```
[turn 3] messages=11 条 | 本轮 in=1840 out=95 tok | 本 session 累计≈$0.021
```

- `turn` —— 第几轮对话
- `messages=N 条` —— 让「流水账变长」肉眼可见
- `本轮 in/out` —— 注意是「本轮所有 step 加起来」，因为一个 turn 可能有多次 `call_model`
- `累计 $` —— 累计而非单次，才看得出「越聊越贵」

**一句话收敛：** 单轮 input 让你看到「历史快照在变大」，累计花费让你看到「变大的历史被重复付了几遍」——两个数指向两件不同的事，MVP 都留。

---

## 五、Day1 三个要素定稿

1. **三层命名：** session（外层 while）/ turn（一次问答）/ step（一次 call_model，即 Week12 里被起偏名的 `turn`）。`MAX_TURNS → MAX_STEPS`。
2. **system 单一锚点：** 开局塞一次，钉在 `messages[0]`；要改就改它，不 append 第二条。
3. **观测指标：** 每 turn 打 `turn / messages 条数 / 本轮 in+out / session 累计花费`；单次量看快照增长，累计量看重复计费。

**Day2 入口已经明确：** 把一次性 `argv` 入口改成 session 的 `while`，turn 内跑现有 step 循环，`messages` 活在最外层。

---

## 六、学习方式记录

Day1 全程讨论驱动、没写一行产品代码：用户答 + 追问，概念对齐、用户确认后才落笔记。三个要素里，命名的「三层」、观测的「单次 vs 累计」都是被用户的追问逼出来的更准的结论，不是一开始就摆对的。
