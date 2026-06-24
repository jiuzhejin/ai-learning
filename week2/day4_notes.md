# Day4 笔记：Extended Thinking + 流式 JSON 解析

## 实验总览

共 8 个实验文件，覆盖三大主题：
1. Extended Thinking 质量对比（4 个实验）
2. Thinking + Streaming 行为观察（3 个实验）
3. 穿插：流式 JSON 增量解析（1 个实验）

---

## 一、Extended Thinking 质量对比

### 实验 1：基础任务 × 4 种配置（day4_extended_thinking.py）

| 任务 | Off | Adaptive | Budget 1024 | Budget 8192 |
|------|-----|----------|-------------|-------------|
| BST Bug 分析 | ✅ | ✅ | ✅ | ✅ |
| 架构决策 | 📝 合格 | 📝 合格 | 📝 合格 | 📝 合格 |
| 约瑟夫环(12人) | ✅ | ✅ | ✅ | ✅ |

**结论：任务太简单，四种配置全部答对，thinking 没有体现出价值。**

Adaptive 模式下 thinking 字符数：1500-1700 字符，说明模型自己判断这些任务"值得想一下但不用想太多"。

### 实验 2：Budget 精细扫描（day4_budget_sweep.py）

同一题（约瑟夫环 12人），budget 从 512 到 16384：

| Budget | 正确? | Thinking 字符 | Output Tokens | 耗时 |
|--------|-------|--------------|---------------|------|
| 512 | ❌ | 973 | 1,145 | 12.0s |
| 1024 | ✅ | 939 | 1,535 | 16.1s |
| 2048 | ❌ | 1,771 | 1,861 | 18.1s |
| 4096 | ❌ | 1,268 | 1,729 | 16.9s |
| 8192 | ❌ | 1,966 | 3,069 | 29.7s |
| 16384 | ✅ | 959 | 1,563 | 16.2s |

**关键发现：**
- **Budget 不是线性提升质量的！** 1024 对了，2048/4096/8192 反而错了，16384 又对了。
- 质量与 thinking 字符数无明显相关——959 字符能答对，1966 字符反而答错。
- 模型推理有随机性，同一个 budget 跑两次结果可能不同。
- **不能简单地"给越多 budget 越好"。**

### 实验 3：真正难的任务（day4_hard_thinking.py + day4_check_code_exec.py）

上一轮任务太简单，换了 4 个更难的任务：

| 任务 | Off（关闭 thinking） | Enabled + Budget 8192 |
|------|---------------------|----------------------|
| 变种约瑟夫环(17人/每3/从5开始) | ✅ 正确(15) | ✅ 正确(15) |
| 代码执行模拟(递归+可变默认参数) | ❌ 答 6（错误） | ✅ 答 10（正确） |
| 多步字符串变换 | 📝 中间步骤正确 | 📝 中间步骤正确 |
| 陷阱题(等号对称性) | ✅ 答 1（正确） | ✅ 答 1（正确） |

**代码执行题深度分析：**

正确答案是 **10**（已用 Python 验证），不是脚本注释里写的 12（注释的推导有误）。

陷阱在于：首次调用 f(n) 返回 `memo[n]+1`，但缓存命中时返回 `memo[n]`（没有 +1）。所以 f(n) 的返回值取决于"是第一次算还是从缓存取"：

| 调用 | 是否缓存命中 | memo[n] 值 | 返回值 |
|------|-------------|-----------|--------|
| f(0) | 否(base) | - | 0 |
| f(1) | 否(base) | - | 1 |
| f(2) 首次 | 否 | memo[2]=1 | **2** (1+1) |
| f(3) 首次 | 否 | memo[3]=3 | **4** (3+1) |
| f(2) 缓存 | **是** | - | **1** (不是2!) |
| f(4) 首次 | 否 | memo[4]=5 | **6** (5+1) |
| f(3) 缓存 | **是** | - | **3** (不是4!) |
| f(5) 首次 | 否 | memo[5]=9 | **10** (9+1) |

- **Off 模式答 6**：识别了陷阱（缓存返回值不同），但在 f(4) 阶段就开始算错
- **Thinking 模式答 10**：thinking 过程中逐步模拟了每一步调用，追踪了 memo 值和返回值的区别，最终算对

**这是 thinking 真正体现价值的场景——需要精确逐步模拟、中间状态复杂的问题。**

### Thinking 价值总结

| 场景 | Thinking 是否有帮助 |
|------|-------------------|
| 简单/经典问题（BST bug、标准约瑟夫环） | ❌ 没帮助，模型直接"背答案" |
| 需要精确模拟执行的复杂问题（递归+副作用） | ✅ 显著帮助，thinking 里的逐步推演是关键 |
| 陷阱题（等号对称性） | ❌ 没帮助，模型不开 thinking 也能识别 |
| 多步字符串变换 | ⚠️ 差异不大，两种都能做对 |

---

## 二、Thinking + Streaming 行为

### 实验 4：流中的事件结构（day4_thinking_stream.py）

Thinking 模式下 SSE 事件严格按以下顺序：

```
message_start
  → content_block_start (type: thinking)
    → content_block_delta (delta.thinking) × N
  → content_block_stop
  → content_block_start (type: text)
    → content_block_delta (delta.text) × N
  → content_block_stop
→ message_delta
→ message_stop
```

**关键发现：**
- Thinking 块**全部结束后**才开始 Text 块，不会交替出现
- Thinking delta 的字段是 `delta.thinking`，Text delta 的字段是 `delta.text`
- UI 可以在 thinking 阶段显示"思考中..."动画，text 阶段正常展示内容

### 实验 5 & 6：TTFT 影响（day4_ttft_compare.py + day4_ttft_hard.py）

**简单问题（代码 bug 分析）：**

| 配置 | TTFT | Thinking 耗时 |
|------|------|--------------|
| 不开 thinking | 2.37s | - |
| Budget 4096 | 2.33s | 0.72s |

简单问题 thinking 几乎不影响 TTFT（模型很快就想完了）。

**复杂问题（变种约瑟夫环）：**

| 配置 | TTFT | Thinking 耗时 | 总耗时 |
|------|------|--------------|--------|
| 不开 thinking | 2.67s | - | 9.94s |
| Budget 2048 | 9.69s | 8.42s | 14.56s |
| Budget 8192 | 26.89s | 25.02s | 32.40s |
| Budget 16384 | 23.24s | 21.19s | 26.96s |

**关键发现：**
- 复杂问题下 thinking 对 TTFT 影响巨大——从 2.67s 涨到 9-27s
- Budget 8192 的 TTFT（26.89s）比 Budget 16384（23.24s）还慢——模型不一定用完全部 budget
- Budget 16384 的 thinking 字符（2564）比 Budget 8192（3415）少——大 budget 不等于多思考
- **用户等待 TTFT 的体验很差**——需要在 thinking 阶段展示动画，否则用户以为卡了

---

## 三、穿插：流式 JSON 增量解析（day4_streaming_json.py）

### 背景

模型流式输出结构化数据时，text delta 可能只包含半个 JSON 对象，不能直接 `json.loads()`。需要 buffer 拼接。

### 方案 A：JSONL（JSON Lines）

每行一个独立 JSON 对象，行与行之间用换行符分隔，没有外层数组包裹：

```
{"code": 200, "name": "OK", "category": "成功"}
{"code": 404, "name": "Not Found", "category": "客户端错误"}
```

解析逻辑：`buffer += delta` → 按 `\n` 分割 → 逐行 `json.loads()`。十几行代码搞定。

实测结果：8 条数据，首条 2.62s，总耗时 3.84s。

### 方案 B：JSON 数组

标准 JSON 数组格式 `[{...}, {...}]`，需要手写状态机：

- 跟踪花括号深度（`brace_depth`）
- 处理字符串内的转义字符
- 凑齐完整的 `{}` 才能解析

40+ 行代码，复杂且脆弱。

实测结果：5 条数据，总耗时 2.61s。

### 对比

| 维度 | JSONL | JSON 数组 |
|------|-------|----------|
| 解析代码量 | ~15 行 | ~40 行 |
| 流式友好 | ✅ 收一行解析一行 | ❌ 需状态机 |
| 容错性 | 高（一行坏不影响其他行） | 低（一处错全部废） |
| 生产推荐 | ✅ 如果非要 prompt 控格式 | ❌ 不值得 |

### 核心认知

- **JSONL 天然适合流式场景**——每行独立可解析，不需要等完整响应
- **但 prompt 控格式本身不可靠**——模型可能加解释文字、漏引号、输出不合法 JSON
- **生产环境的正解是 Structured Outputs**（`response_format: json_schema`）——API 层保证输出格式合法，不靠 prompt 祈祷
- JSONL 不是 LLM 特有的——BigQuery 导出、日志系统、OpenAI Batch API 都用这个格式

---

## 今日认知变化

1. **Thinking 不是万能的，也不是线性的** —— budget 翻倍不等于质量翻倍，甚至可能退步（2048 比 1024 还差）。有随机性。
2. **Thinking 的真正价值在精确模拟类任务** —— 递归执行跟踪、多步状态变换，需要"working memory"的场景。简单问题、陷阱题都不需要。
3. **Thinking 对 TTFT 影响巨大** —— 复杂问题下 TTFT 从 2.67s 涨到 27s，用户体验需要"思考中"动画来弥补。
4. **模型不一定用完 budget** —— Budget 16384 的实际 thinking 字符可能比 8192 还少，模型会自己判断"够了"。
5. **流式 JSON 解析首选 JSONL** —— 但 prompt 控格式不可靠，生产环境应该用 Structured Outputs。
6. **脚本注释里的预期答案也会错** —— 代码执行题的正确答案是 10（已验证），不是注释写的 12。提醒：任何"人工推导"都要用代码验证。

---

## 产出文件清单

| 文件 | 内容 |
|------|------|
| day4_extended_thinking.py | 基础任务 × 4 种 thinking 配置对比 |
| day4_budget_sweep.py | Budget 512→16384 精细扫描 |
| day4_hard_thinking.py | 4 个难题（变种约瑟夫/递归模拟/字符串变换/陷阱题）× off vs thinking |
| day4_check_code_exec.py | 单独跑代码执行题，打印完整推理过程 |
| day4_thinking_stream.py | Thinking 在 SSE 流中的事件结构观察 |
| day4_ttft_compare.py | 简单问题 TTFT 对比（off vs thinking） |
| day4_ttft_hard.py | 复杂问题 TTFT 对比（4 种 budget） |
| day4_streaming_json.py | JSONL vs JSON 数组流式增量解析 |
