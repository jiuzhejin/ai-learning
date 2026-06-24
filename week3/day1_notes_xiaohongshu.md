# AI学习打卡Day11 | Tool Use: 给AI接上手脚🦾

## 今天学了什么

周3主题是Tool Use + Agent，Day1目标是跑通第一个tool调用，理解完整的agentic loop。

---

## 一句话总结

**周2学会了给AI定格式（Structured Outputs），周3学会了给AI接能力（Tool Use）——同一个API机制，完全不同的用法。**

---

## Tool Use 是什么？

之前问Claude"旧金山天气怎样"，它只能说"我无法查询实时信息"。

加了Tool Use之后👇

你定义一个get_weather工具（schema + 真实函数），Claude看到schema知道自己"能查天气"了，于是返回：`我要调get_weather，参数是{"location": "上海"}`

你的代码执行这个函数，拿到真实天气数据，再送回给Claude，它最终回答：`上海现在24°C，晴天，建议防风`

**本质：Claude是大脑，Tool是手脚。大脑决定做什么，手脚负责执行。**

---

## 核心流程（Agentic Loop）

```
while stop_reason == "tool_use":
    Claude说要调什么tool → 你执行 → 结果送回 → Claude继续
```

就这么简单。一个while循环就是Agent的骨架。

---

## 6个实验发现

### 1️⃣ 模型会自己判断要不要调tool

问"上海天气" → 调tool查询
问"你好你是谁" → 直接回答不调
问"今天适合出门吗" → 反问你在哪个城市

不是有tool就调，是信息够了才调。

### 2️⃣ 模型不是复读机

天气API返回raw数据`24°C, Sunny, 65%`，Claude自动加emoji、加穿衣建议、整理格式。列目录返回一堆文件名，它自动按day1-day5分类做表格。

这就是"多一次请求"的价值——信息加工。

### 3️⃣ 多tool时模型自己选

给了read_file + list_directory + grep_search三个tool：
- "看目录" → 选list_directory ✅
- "读文件" → 选read_file ✅
- "搜关键词" → 选grep_search ✅

靠description判断，所以description要写详细。

### 4️⃣ 模型会自主规划多步

问"找最短的python文件读给我看"，模型自己拆成3步：
1. 调list_directory列出所有文件
2. 分析哪个最短
3. 调read_file读取内容

**没有人写编排逻辑，是模型自己规划的！** 这就是Agent的魅力。

### 5️⃣ 错误处理很优雅

读一个不存在的文件，返回`is_error: true`，Claude不会死循环重试，而是告诉用户"文件不存在，请检查路径"。

### 6️⃣ 和Structured Outputs是同一个API

周2 Day5用的strict tool use其实就是Tool Use API——定义一个假tool，强制调用，拿input当输出。周3是真tool，执行后返回结果形成循环。

---

## 成本提醒

- 1个tool: 首轮input 671 tokens
- 3个tool: 首轮input 1072 tokens
- 多2个tool多了~400 tokens
- 每轮都要带完整tools定义（API无状态）
- 系统还会注入~346 tokens的tool use prompt

tool不是越多越好，每个都有token税。

---

## 踩坑

agentic loop的while循环**一定要加max_rounds上限**，否则模型反复重试同一个失败的tool会死循环。实测差点中招。

---

## 今日认知排行

1. 🥇 Agentic loop代码和tool是解耦的——while循环不用改，换tools就能换能力
2. 🥈 模型会自主规划多步执行——不需要人写编排逻辑
3. 🥉 Tool Use和Structured Outputs是同一个API的两种用法

---

## 明日预告

周3 Day2：实现3个真实的client tools（读文件、执行命令、查询API），开始搭一个mini Agent的雏形。

`#AI学习` `#Claude` `#ToolUse` `#Agent` `#LLM开发` `#后端转AI`
