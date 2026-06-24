# Week2 Day5: Structured Outputs vs Prompt 引导 + 周复习

## 一、实验1: 三种方案对比（day5_structured_basic.py）

### 实验设计

5 条不同风格 Bug 报告（简洁/啰嗦/中英混杂/模糊/多问题混合），每条跑 2 次，共 10 次/方案。

三种方案：
- **A: 纯 Prompt 引导** — prompt 里写"请严格输出 JSON 格式"+ 示例结构
- **B: strict tool use + 手写 Schema** — tools 参数传入手写 JSON Schema，`strict: True` + `tool_choice` 强制调用
- **C: strict tool use + Pydantic Schema** — 从 Pydantic Model 自动生成 JSON Schema，其余同 B

### 实验结果

| 方案 | JSON 解析率 | Schema 合规率 | 平均 tokens |
|------|-----------|-------------|------------|
| A: 纯 Prompt 引导 | 80% (8/10) | 80% (8/10) | 77 |
| B: strict tool use + 手写 Schema | **100% (10/10)** | **100% (10/10)** | 259 |
| C: strict tool use + Pydantic Schema | **100% (10/10)** | **100% (10/10)** | 258 |

### 失败分析

- 方案 A 的 2 次失败：多 bug 混合报告（第 5 条）时，模型输出了**数组**而不是对象（`list` object has no attribute `keys`）
- 方案 B/C 的 tokens 约是 A 的 3.3 倍——tool use 有固定的 schema 序列化开销

### 核心认知

- 方案 B 和 C 结果完全一致——底层都是同一套 constrained decoding，区别只是 Schema 来源
- 纯 Prompt 在"多问题混合"输入上最容易翻车——模型倾向输出数组来覆盖多个 bug
- strict tool use 简单 schema 下可以做到 100%

---

## 二、实验2: 四种 Prompt 策略对比（day5_prompt_json.py）

### 实验设计

把 prompt 引导做到极致，看上限在哪。四种策略：

| 策略 | 思路 |
|------|------|
| A: 基础 prompt | 一句"请严格输出 JSON 格式"+ 示例结构 |
| B: 严格约束+XML | System 强调"只输出 JSON"+ XML 标签隔离指令/数据/规则 |
| C: Few-shot | 给一个完整的输入→输出示例 |
| D: 两步法 | 第一步自由分析，第二步从分析结果提取 JSON |

### 实验结果

| 策略 | JSON 解析率 | Schema 合规率 | 平均 tokens |
|------|-----------|-------------|------------|
| A: 基础 prompt | 100% (10/10) | 80% (8/10) | 156 |
| B: 严格约束+XML | **100% (10/10)** | **100% (10/10)** | **122** |
| C: Few-shot | 100% (10/10) | 80% (8/10) | 163 |
| D: 两步法 | 100% (10/10) | 100% (10/10) | **662** |

### 失败分析

- 策略 A 的 2 次失败：多 bug 混合报告时输出**数组**而非对象，JSON 合法但 schema 不合规
- 策略 C 的 2 次失败：多 bug 混合报告时模型自创 schema 结构（加了 `issues` / `bugs` 数组），Few-shot 示例没覆盖到这种场景
- 策略 B 的 tokens 最少（122）——严格约束反而让模型更简洁
- 策略 D 的 tokens 是 B 的 5.4 倍——两次 API 调用的代价

### 结论

- 策略 B（严格约束+XML）综合最优——100% 合规 + 最少 tokens
- 策略 D 也 100%，但性价比低（token 开销 5.4 倍）
- 策略 A/C 在"多问题混合"输入上翻车——模型倾向输出数组或自创结构
- **即使最好的 prompt 策略（B），在简单 schema 下能到 100%，但不代表复杂 schema 也行**——引出实验 3

---

## 三、实验3: 复杂 Schema 下的可靠性（day5_complex_schema.py）

### 实验设计

把简单 schema（5 个平级字段）升级为复杂 schema：
- 嵌套对象：`environment { os, browser, device, app_version }`
- enum 约束：severity / status / priority 都有固定值域
- 数组套对象：`steps [{ action, expected, actual }]`
- optional 字段：`workaround` 可为 null
- 类型约束：`affected_users` 必须是 int

对比纯 Prompt 引导（策略 B）和 strict tool use 两种方案。

### 实验结果

| 方案 | JSON 解析率 | 完全合规率 |
|------|-----------|----------|
| A: 纯 Prompt 引导（策略 B） | 80% (8/10) | 80% (8/10) |
| B: strict tool use | **100% (10/10)** | 80% (8/10) |

### 失败分析

- **纯 Prompt 的失败**：含日期范围（`2024-01-01到2024-12-31`）的输入两次都 JSON 解析失败——日期字符串中的特殊字符导致 JSON 语法错误（`Expecting ',' delimiter`）
- **strict tool use 的失败**：`steps` 字段类型错误——schema 要求 `array`，实际输出 `string`。这说明 OFOX 代理层对嵌套 array of objects 的 strict 约束可能不完整，原生 Claude API 应该能做到 100%

### 关键发现

- JSON 解析：strict tool use 确保 100%，prompt 引导含特殊字符时翻车
- Schema 合规：**复杂 schema 下即使 strict tool use 也出了类型错误（80%）**——这是意料之外的
- 信息不足输入（"系统挂了"）：两种方案都能合理填充默认值，不会 crash
- 对比简单 schema 的实验 1（strict tool use 100%），复杂 schema 的合规率降了 20 个百分点
- **prompt 引导在复杂 schema 下的可靠性上限明显低于简单 schema**
- 这正是 Structured Outputs 存在的意义——原生 API 的 constrained decoding 应该能在复杂 schema 下也保持 100%

---

## 四、核心认知：建议 vs 约束

这是 Day5 的最重要结论，也是整个周2的收束点：

### Prompt 引导 = 建议

- 本质是用自然语言"请求"模型输出特定格式
- 模型大概率遵守，但没有硬保证
- 可能翻车的地方：未转义引号、字段遗漏、类型错误、加解释文字、enum 越界
- Schema 越复杂，翻车概率越高
- 所有 prompt 技巧（XML 隔离、严格约束、Few-shot、两步法）都在提高遵从率，但无法达到 100%

### Structured Outputs = 约束

- API 层面的 constrained decoding：生成每个 token 时，只允许合法的下一个 token
- 结构上 100% 合规：JSON 语法正确、字段齐全、类型匹配、enum 值域内
- 两种使用方式：手写 JSON Schema 或从 Pydantic Model 自动生成（实验 1 验证两者结果完全一致）
- **不保证语义质量**——格式对了但内容可能是胡说，语义质量仍需 prompt 控制

### 生产环境策略

```
Prompt 控语义质量（角色+约束+WHY 驱动）
  +
Structured Outputs 控结构合规（API 层强制）
  =
既准又稳的输出
```

---

## 五、与 Day3 的闭环

Day3 发现的问题：prompt 控 JSON 不可靠（未转义引号破坏 JSON 结构）

Day5 给出了答案：
- **治标**：用更好的 prompt 策略（严格约束+XML）提高成功率
- **治本**：用 Structured Outputs（API 层 constrained decoding）彻底消除格式问题

---

## 六、周2 复习整理

### 主线一：Prompt 五大技巧（Day1）

| 技巧 | 核心价值 | 何时用 |
|------|---------|--------|
| XML 标签 | 安全隔离（防 injection） | prompt 混合指令和用户数据时 |
| Few-shot | 控格式省 token（1-3个最佳） | 需要严格输出格式时 |
| Role+约束 | 激活领域知识 + 可控输出 | 需要专业深度时 |
| Thinking | 复杂推理保障 | 模型犯错时才开 |
| WHY > WHAT | 泛化到未覆盖场景 | 规则写不完时，给动机 |

### 主线二：System Prompt 设计（Day2）

四要素模板：角色 + 用户 + 原则 + 约束 = 产品人格

- 控 output 是成本最大杠杆
- Few-shot 两个杠杆：省 token + 控风格
- 好的 prompt 也定义"什么时候不回答"

### 主线三：Few-shot 实战（Day3）

- 模型越强，0-shot 越够用
- 1个精准示例 ≈ 3个通用示例
- prompt 控 JSON 不可靠 → 引出 Day5 的 Structured Outputs

### 主线四：Extended Thinking（Day4）

- Budget 与质量不是线性关系
- 杀手场景：精确模拟类任务（递归执行跟踪）
- TTFT 影响巨大（2.67s → 27s）

### 主线五：Structured Outputs（Day5）

- Prompt = 建议，API = 约束
- 生产环境两者结合：prompt 控语义，API 控结构

### 穿插线：实时通信

```
Day1: WebSocket 基础 — 全双工 + 服务端主动推送
Day2: SSE vs WebSocket 选型 — LLM 用 SSE 协议但不用 EventSource
Day3: SSE 服务端实现 — 设 header + 循环写文本
Day4: 流式 JSON 解析 — JSONL 天然适合流式
```

### 周2 一句话

**Prompt 是建议，API 是约束。** 五大技巧提高建议的遵从率，Structured Outputs 从根本上消除格式不确定性。

---

## 七、今日认知变化

1. **Prompt 引导 = 建议** — 模型大概率遵守，但没有硬保证，Schema 越复杂越容易翻车
2. **Structured Outputs = 约束** — API 层 constrained decoding，结构 100% 合规，是格式问题的根本解
3. **语义和结构是两件事** — Structured Outputs 保证格式对，不保证内容对，语义质量仍需 prompt 控制
4. **生产环境要两手抓** — prompt 控语义质量 + API 控结构合规，缺一不可
5. **复杂 Schema 是 prompt 引导的照妖镜** — 嵌套对象、enum、数组套对象，每加一层复杂度，prompt 引导的可靠性就降一档

---

## 产出文件清单

| 文件 | 内容 |
|------|------|
| day5_structured_basic.py | 三种方案对比：纯 prompt vs strict tool use+手写Schema vs strict tool use+Pydantic |
| day5_prompt_json.py | 四种 prompt 策略对比：基础/严格约束+XML/Few-shot/两步法 |
| day5_complex_schema.py | 复杂 Schema（嵌套/enum/数组套对象/optional）下 prompt 引导的可靠性 |
