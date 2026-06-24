# 🔥 Prompt 控 JSON 靠谱吗？实测数据告诉你！｜AI 开发学习笔记

> 💡 三组实验、60+ 次 API 调用，用数据验证"prompt 引导 vs API 约束"的真实差距！

---

## 📌 实验一：三种方案对比（简单 Schema）

| 方案 | JSON 解析率 | Schema 合规率 | 平均 tokens |
|------|-----------|-------------|------------|
| A: 纯 Prompt | 80% | 80% | 77 |
| B: strict tool use + 手写 Schema | **100%** | **100%** | 259 |
| C: strict tool use + Pydantic | **100%** | **100%** | 258 |

💥 B/C 结果完全一致——底层都是同一套 constrained decoding
⚠️ 纯 Prompt 翻车点：多 bug 混合输入时模型输出数组而非对象

---

## 📌 实验二：四种 Prompt 策略 PK

| 策略 | Schema 合规率 | 平均 tokens |
|------|-------------|------------|
| A: 基础 prompt | 80% | 156 |
| B: 严格约束+XML | **100%** | **122** ✅ |
| C: Few-shot | 80% | 163 |
| D: 两步法 | 100% | 662 ❌ |

🏆 策略 B 综合最优：100% 合规 + 最少 tokens
📉 策略 D 也 100% 但 token 开销是 B 的 5.4 倍，性价比低
💀 A/C 翻车点：多问题混合时模型自创数组结构

---

## 📌 实验三：复杂 Schema 照妖镜

把 5 个平级字段升级为：嵌套对象 + enum 约束 + 数组套对象 + optional + 类型约束

| 方案 | JSON 解析率 | 完全合规率 |
|------|-----------|----------|
| 纯 Prompt（策略 B） | 80% | 80% |
| strict tool use | **100%** | 80% |

⚡ 意外发现：strict tool use 在复杂 schema 下也翻车了！
- 纯 Prompt：日期范围字符串破坏 JSON 语法
- tool use：`steps` 字段应该是 array 但输出了 string
- 对比简单 schema 的 100%，复杂 schema 降到 80%——代理层对嵌套约束支持不完整

---

## 💎 核心认知（数据说话！）

```
Prompt 引导 = 建议 📝
├── 简单 schema 最高 100%（策略 B），但不稳定
├── 复杂 schema 降到 80%
├── 翻车点：多问题输入/日期字符串/自创结构
└── 所有 prompt 技巧都在提高遵从率，但有天花板

Structured Outputs = 约束 🔒
├── 简单 schema 100%（实测验证）
├── 复杂 schema 原生 API 应该也 100%
├── 但不保证语义质量（格式对≠内容对）
└── 手写 Schema 和 Pydantic 效果完全一样
```

---

## 🧩 与周2的完美闭环
Day3 发现问题：prompt 控 JSON 不可靠（未转义引号破坏 JSON）
Day5 给出答案：
- 🩹 **治标**：严格约束+XML（简单 schema 可达 100%）
- 💊 **治本**：Structured Outputs（API 层 constrained decoding）

---

## 🗂️ 周2 全景回顾

| 天 | 主题 | 一句话 |
|----|------|--------|
| Day1 | Prompt 五大技巧 | XML 防注入、Few-shot 省钱、Role 激活专业、Thinking 按需开、WHY > WHAT |
| Day2 | System Prompt 设计 | 角色+用户+原则+约束 = 产品人格 |
| Day3 | Few-shot 实战 | 1个精准 ≈ 3个通用，prompt 控 JSON 不可靠 |
| Day4 | Extended Thinking | 非线性、杀手场景是精确模拟、TTFT 影响大 |
| Day5 | Structured Outputs | Prompt = 建议，API = 约束，生产环境两手抓 |

穿插线：WebSocket → SSE 选型 → SSE 服务端 → 流式 JSON 解析

---

## ✍️ 周2 一句话总结
**Prompt 是建议，API 是约束。** 五大技巧提高遵从率，Structured Outputs 消除格式不确定性。生产环境：prompt 控语义 + API 控结构 = 既准又稳 🎯

---

## 💡 今日认知变化（划重点！）
1. 📝 **Prompt = 建议** — 简单 schema 最高 100%，复杂 schema 降到 80%，有天花板
2. 🔒 **API = 约束** — strict tool use 简单 schema 100%，是格式问题的根本解
3. 🎭 **语义≠结构** — 格式对不等于内容对，语义质量仍需 prompt 控制
4. 🎯 **生产环境两手抓** — prompt 控语义 + API 控结构，缺一不可
5. 💀 **复杂 Schema 是照妖镜** — 每加一层嵌套，连 tool use 的可靠性都降一档
6. 🆕 **严格约束+XML 是 prompt 天花板** — 100% 合规 + 最少 tokens，Day1 XML 技巧的最佳实践

---

#StructuredOutputs #PromptEngineering #AI开发 #LLM #JSON #学习笔记 #Claude #技术干货 #程序员学AI #后端转AI
