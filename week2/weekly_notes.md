# Week2 学习笔记：Prompt Engineering + Structured Outputs

> 2026-05-12 ~ 2026-05-16

---

## Day1: Prompt Engineering 核心技巧 + WebSocket 基础

### 一、Prompt Engineering 五大技巧

#### 1. XML Tags — 安全隔离

**实验**: 有/无 XML 标签包裹 prompt 的不同部分，附加 prompt injection 攻击测试。

**结论**:
- 简单任务下有无标签的输出质量差别不大
- **核心价值是安全隔离**: 把指令和数据用 `<user_data>` 等标签分区后，模型能识别出数据中混入的 prompt injection 攻击
- Token 开销几乎可忽略（多 ~23%），但换来了安全性

**认知**: XML 标签不是为了"让输出更好"，而是防止数据污染指令。任务越复杂、数据越脏，收益越大。

#### 2. Few-shot — 控制输出格式和长度

**实验**: 0/1/3/5 个示例，任务是情感分析输出固定 JSON。

**数据**:
| 变量 | 格式合规 | Output tokens |
|------|----------|--------------|
| 0-shot | 5/5 | 1243 |
| 1-shot | 5/5 | 426 |
| 3-shot | 5/5 | 255 |
| 5-shot | 5/5 | 249 |

**结论**:
- Few-shot 的核心价值不是"让它做对"（格式合规率全部 5/5），而是**控制输出格式和长度**
- 0→1 shot output 降 66%，1→3 降 40%，3→5 仅降 2% — **1-3 个示例是最佳性价比**
- Output token 单价是 input 的 5 倍，few-shot 多花的 input 远不如省的 output 贵
- 按价格算: 3-shot 比 0-shot 便宜 56%

**认知**: Few-shot 是省钱工具，不只是教模型做事。收益递减明显，超过 3 个基本浪费。

#### 3. System Role — 激活领域知识

**实验**: 无角色 / 通用助手 / 安全专家 / 安全专家+约束，任务是审查有漏洞的 Flask 代码。

**数据**:
| 变体 | 发现漏洞 | 有 CWE | Output tokens |
|------|---------|--------|--------------|
| A: 无角色 | SQL注入+XSS | 无 | 892 |
| B: 通用助手 | SQL注入+XSS | 有 | 801 |
| C: 安全专家 | +存储型XSS | 有 | 1009 |
| D: 专家+约束 | SQL注入+XSS | 有 | **580** |

**结论**:
- "You are a helpful assistant" 几乎没用，和无角色差别极小
- 专业角色激活更深的领域知识（C 区分了 reflected vs stored XSS）
- 角色+约束 = 既专业又简洁（D 省 43% token，结构统一可解析）

**认知**: 角色定"你是谁"，约束定"你怎么说"。通用角色没有价值，专业角色+约束是生产环境首选。

#### 4. Thinking / CoT — 复杂推理保障

**实验**: 无thinking / 手动CoT / Adaptive thinking(low/high)，三道推理题。

**数据**:
| 配置 | 正确率 | 三题总 output | 总耗时 |
|------|--------|--------------|--------|
| A: 无 thinking | 3/3 | 726 | 16.5s |
| B: 手动 CoT | 3/3 | 1854 | 29.9s |
| C: Adaptive+low | 3/3 | 1937 | 27.5s |
| D: Adaptive+high | 3/3 | 1798 | 24.7s |

**结论**:
- 三道题全部配置都做对了 — 说明题目对 Sonnet 不够难，区分不出 thinking 的价值
- 全对时 A 是最优选择: token 最少、速度最快
- 手动 CoT 最贵: 思考过程混在 output 里（全按 output token 计费）
- API Thinking 的 thinking block 独立于最终输出，结构更干净

**认知**:
- 手动 CoT vs API Thinking 的区别是**计费和可控性**
- 决策逻辑: 模型不犯错 → 别开；犯错了 → 开 thinking；需要审计推理过程 → 用 API thinking

#### 5. WHY > WHAT — 泛化能力

**实验**: 三个场景，每个对比"只说规则"vs"说规则+原因"。

**场景1 — 格式约束的泛化**:
- A（"不要省略号、不要缩写"）: 只管了你提到的两条
- B（"给高管看的正式报告"）: 连语气、中英混杂都自动修了

**场景2 — 沟通语气（最明显）**:
- A（"所有内容用正式语气"）: 给同事短信也用「您好」
- B（"对外正式，内部 startup 风格"）: 催客户用正式，提醒同事用「嘿！」

**场景3 — 代码审查深度**:
- A（"不允许 except Exception"）: 语法层面审查，拆成具体异常就完了
- B（"支付系统，可能导致用户亏钱/信息泄露/数据不一致"）: 业务层面审查，提出事务回滚、错误脱敏、原子性保证

**写 WHY 的公式**:
```
WHY = 谁在用 + 用在哪 + 出问题会怎样
```

**认知**: Prompt 里的 WHY 比 WHAT 更有杠杆。一个好的 WHY 可以让模型自动推导出 10 个你没写的 WHAT。

### 二、五大技巧速查表

| 技巧 | 核心价值 | 什么时候用 |
|------|---------|-----------|
| XML 标签 | 安全隔离 | prompt 里混合了指令和用户数据时 |
| Few-shot | 控格式省 token | 需要严格输出格式时，1-3 个 |
| Role+约束 | 激活领域知识+可控输出 | 需要专业深度+可解析输出时 |
| Thinking | 复杂推理正确率 | 模型开始犯错的复杂推理任务 |
| WHY > WHAT | 泛化到未覆盖场景 | 规则太多写不完时，给动机让模型自己推导 |

### 三、WebSocket 基础（穿插任务）

#### 三种实时通信方案对比

```
HTTP 轮询  → 客户端定时问"有新消息吗？"（浪费带宽）
SSE       → 服务器单向推流（LLM streaming 够用）
WebSocket → 持久双向通道（最灵活）
```

#### WebSocket 核心特征

| 维度 | SSE | WebSocket |
|------|-----|-----------|
| 方向 | 单向: 服务器→客户端 | **双向**: 两边随时发 |
| 底层 | HTTP 长连接 + chunked | 独立协议(HTTP Upgrade) |
| 数据格式 | 纯文本 `data: xxx\n\n` | 文本帧或二进制帧 |
| 断线重连 | 浏览器自动 | 需自己实现 |

#### 握手过程

```
客户端: GET /chat HTTP/1.1 + Upgrade: websocket
服务端: HTTP/1.1 101 Switching Protocols
→ 之后 TCP 连接升级为 WebSocket 帧传输
```

#### 实验验证

**实验1 — Echo（被动回复）**:
- 客户端发 → 服务端收 → 服务端回
- 本质还是"请求-响应"，只不过跑在 WebSocket 上
- 但优势: 一条连接复用，连续发 5 条不用等回复（全双工）

**实验2 — 主动推送（真正的价值）**:
- 服务端每秒推时间戳，客户端什么都没发
- 客户端第 3 秒和第 6 秒各发一条消息，推送不中断
- 收发互不阻塞 — 这才是"全双工"的真实体感

#### AI 应用中的选型

```
LLM 文本 streaming        → SSE（单向够用，简单，HTTP 友好）
用户中途干预(停止/追问)    → WebSocket（需要客户端→服务端发信号）
语音对话(Realtime API)    → WebSocket（边说边听，双向流）
多人协作编辑             → WebSocket（多个客户端双向同步）
```

实际案例:
- Anthropic Messages API → SSE（文本生成是单向的）
- OpenAI Realtime API → WebSocket（语音需要双向流）

### 四、今日认知变化

1. **XML 标签的价值是安全不是美观** — 数据和指令必须隔离，否则 injection 攻击会劫持你的 prompt
2. **Few-shot 是省钱工具** — 1-3 个示例就能省 56% 成本，核心是控制 output 长度
3. **通用角色（helpful assistant）没有价值** — 专业角色+约束才能激活深度知识并控制输出
4. **Thinking 不是万能的** — 模型不犯错就别开，开了只是多花钱
5. **WHY 比 WHAT 有杠杆** — 给动机让模型泛化，比列 10 条规则更有效
6. **WebSocket 的真正价值是服务端主动推送 + 全双工** — 不需要双向的场景用 SSE 更简单

---

## Day2: System Prompt 设计 + WebSocket vs SSE

### 一、翻译助手对比实验

#### 实验设计
- **基础版**：一句话 prompt，"你是专业翻译人员"
- **角色+约束版**：角色 + 用户画像 + 翻译原则 + 输出格式约束 + 歧义处理规则

#### 测试场景
正式邮件 / Slack 随意消息 / 含歧义句子 / 技术+职场混合 / 英翻中

#### 数据

| 版本 | input tokens | output tokens | 成本 |
|------|-------------|---------------|------|
| 基础版 | 500 | 418 | $0.007770 |
| 角色+约束版 | 1720 | 303 | $0.009705 |

#### 结论

1. **角色+约束版 output 少 27%**，核心赢在"只输出翻译结果，不加解释"这条约束
2. **Slack 消息差异最大**：基础版 199 tokens（翻译+解释），约束版 35 tokens（只给翻译）
3. **语气适配**：约束版能区分正式邮件和 Slack 口语，基础版一律正式
4. **歧义处理**："王总"的翻译建议有实际价值，但多花了 output
5. **成本规模化**：system prompt 是固定成本，翻译量越大约束版越省钱（盈亏平衡点 ≈ 3 条）

### 二、代码导师对比实验

#### 实验设计
- **初学者版**：编程启蒙导师 + 零基础用户画像 + 引导式教学原则 + Few-shot（偶数判断示例）
- **高级版**：资深技术顾问 + 10年后端用户画像 + 直给式原则 + Few-shot（dict.fromkeys 示例）

#### 测试场景
递归概念 / 反转链表 / 接口幂等性 / 百万行 CSV 优化

#### 数据

| 版本 | input tokens | output tokens | 成本 |
|------|-------------|---------------|------|
| 初学者版 | 1965 | 2583 | $0.044640 |
| 高级版 | 1233 | 1697 | $0.029154 |

成本差异：+53.1%

#### 结论

1. **Few-shot 真的在控制回答风格**：初学者版"类比→引导→代码→鼓励"，高级版"代码→一句话理由"，各从 1 个示例就学会了回答骨架
2. **初学者版会"拒绝回答"**：幂等性和 CSV 优化被判断为超纲，先确认学生水平再教——这是好的教学行为
3. **高级版信息密度极高**：幂等性问题给了 Token+Redis、Lua 脚本、状态机、踩坑清单，835 tokens 全是干货
4. **成本差异合理**：教学需要更多文字，但生产中可按用户等级路由到不同 prompt

### 三、System Prompt 设计模板（两个实验的共性）

```
角色    — 你是谁（专业角色，不要通用助手）
用户    — 服务谁（画像越具体，模型越能适配）
原则    — 怎么做（行为准则，用 WHY 驱动）
约束    — 输出边界（格式 + Few-shot 控制骨架）
```

核心认知：**System Prompt 是产品设计，不是技术配置。** 同一个模型，prompt 不同就是完全不同的产品。

### 四、Day1 vs Day2 的 Few-shot 认知演进

- Day1：Few-shot **省 token**（控制输出长度，1-3 个最佳性价比）
- Day2：Few-shot **控风格**（定义回答的骨架和语气）
- 两个杠杆可以叠加使用

### 五、WebSocket vs SSE 对比（穿插任务）

#### 实验
同一个场景（模拟 LLM 流式输出），分别用 SSE 和 WebSocket 实现，浏览器并排对比。

#### 核心差异

| 维度 | SSE | WebSocket |
|------|-----|-----------|
| 方向 | 单向：服务器→客户端 | 双向：两边随时发 |
| 客户端发消息 | 需另发 HTTP 请求 | 同一连接直接发 |
| 中途停止生成 | 另发 POST /stop | 直接发 STOP 指令 |
| 协议 | HTTP 长连接 | 独立协议（HTTP Upgrade） |
| 断线重连 | 浏览器自动 | 需自己实现 |
| 部署运维 | CDN/代理/负载均衡原生支持 | 防火墙可能拦截，运维成本高 |

#### SSE 自动重连：利弊分析

**利：**
- 零代码重连，浏览器全自动
- Last-Event-ID 断点续传，不丢事件
- 适合持续推送型场景（股票行情、通知中心、监控面板）

**弊：**
- LLM 场景有害——断了不可能从第 N 个 token 接着生成
- 重连风暴——服务端挂了，万级客户端同时重连打爆服务器
- 不可控——无法精细控制重连策略

#### LLM 厂商为什么选 SSE？

SSE 三层结构：
```
1. HTTP 协议层    — Content-Type: text/event-stream
2. 数据格式层    — data: xxx\n\n
3. 浏览器 API 层  — EventSource（自动重连、onmessage）
```

LLM 厂商：**用了第1、2层（SSE 协议和格式），没用第3层（不用 EventSource）**。

客户端用 fetch + ReadableStream（浏览器）或 httpx（Python）手动解析，这样：
- 享受 SSE 格式简单 + HTTP 生态兼容
- 绕开 EventSource 自动重连的坑
- 支持 POST 请求（EventSource 只支持 GET）

#### 选型原则

```
LLM 文本 streaming        → SSE（单向够用，HTTP 友好）
用户中途干预(停止/追问)    → WebSocket 或 SSE + POST
语音对话(Realtime API)    → WebSocket（边说边听）
多人协作编辑             → WebSocket（多客户端双向同步）
```

**一句话：够用就选简单的。**

### 六、今日认知变化

1. **System Prompt 是产品设计** — 角色+用户+原则+约束，四要素定义产品人格
2. **Few-shot 有两个杠杆** — 省 token + 控风格，可叠加
3. **好的 prompt 也定义了"什么时候不回答"** — 初学者版对超纲问题选择先确认，这是生产环境的重要特性
4. **控 output 是成本优化最大杠杆** — system prompt 再长也是 input 价格，约束输出才省钱
5. **SSE 自动重连对持续推送是福利，对 LLM 是陷阱** — 断了接上有没有意义决定了该不该用
6. **LLM streaming 用了 SSE 协议，没用 EventSource API** — 协议和客户端是两件事

---

## Day3: Few-shot 实战 + SSE 服务端实现

### 一、实验1: Bug 报告结构化提取（0/1/3-shot 对比）

#### 实验设计
6 条不同风格的 Bug 报告（极简/技术/情绪/多 Bug/英文夹杂/语音转文字），提取为标准 JSON 工单。

#### 数据

| | 合规率 | input tok | output tok | 成本 |
|---|---|---|---|---|
| 0-shot | 6/6 | 1932 | 1218 | $0.0241 |
| 1-shot | 5/6 | 2508 | 940 | $0.0216 |
| 3-shot | 5/6 | 5718 | 879 | $0.0303 |

#### 结论

1. **0-shot 反而全对** — Sonnet 4.6 对结构化提取已经很强，字段说明写清楚就够了
2. **Few-shot 挂在 JSON 引号上** — 模型在字符串内用了未转义的 `"`，如 `"点击"加入购物车"按钮"` 破坏 JSON 结构
3. **Few-shot 真正价值是控输出长度** — output 从 1218 降到 879（↓28%）
4. **1-shot 性价比最高** — 成本最低，3-shot 的 input 涨 3 倍但质量无明显提升
5. **多 Bug 输入** — 模型自动拆成 JSON 数组，三种 shot 数下行为一致

### 二、实验2: Few-shot 高级技巧

#### 子实验A: 负面示例（用户猜测 vs 客观事实）

对比：只给正面示例 vs 正面+负面示例（标注"这是错误提取"）

结果：两组都成功过滤了用户猜测（"内存泄漏""第三方支付网关响应慢"均未出现在 actual 中）。

**结论：指令写清楚（"只记录客观现象，不包含用户猜测"）> 堆负面示例。** 负面示例在模型已经能做对的任务上是浪费 token，其价值在于模型"做不对"时的矫正。

#### 子实验B: 示例顺序锚定效应

同样 3 个示例（P0/P2/P3），换三种顺序，最后一个分别是 P0/P2/P3。

结果：三种顺序全部输出 P3，完全一致。

**结论：Sonnet 4.6 没有示例顺序锚定效应。** 模型有独立判断，不会被最后一个示例带偏。（但模型给了 P3 而非预期 P2，其逻辑是"评论能加载只是慢"属于体验问题，说得通。）

#### 子实验C: 动态选择（1 个精准 vs 3 个通用）

按领域（前端/后端/性能）准备专用示例，对比：3 个通用示例全塞 vs 根据输入类型只挑 1 个对口示例。

| 场景 | 3个通用 | 1个精准 | 成本节省 |
|---|---|---|---|
| 前端 | P2 | P2 | 18% |
| 后端 | P0 | P1 | 27% |
| 性能 | P1 | P1 | 16% |

**结论：1 个精准示例质量不输 3 个通用示例，成本省约 20%。** 生产中值得维护一个示例库，按输入类型动态匹配。

### 三、SSE 服务端实现（穿插任务）

#### 服务端核心（Python aiohttp）

```
1. 设 headers: Content-Type: text/event-stream / Cache-Control: no-cache / Connection: keep-alive
2. 按 Anthropic API 事件生命周期推送: message_start → content_block_delta ×N → message_stop
3. 每次写入格式: event: 事件名\ndata: JSON\n\n
```

SSE 服务端没有框架魔法，就是往一个不关闭的 HTTP 响应里反复写文本。

#### 客户端核心（浏览器 JS）

```
1. fetch 拿 response.body（ReadableStream），不等响应结束
2. reader.read() 循环读 chunk，每次服务端推数据就醒一次
3. 按 \n\n 切割事件，解析 event/data 字段
4. content_block_delta 事件追加文字到页面
5. 停止：reader.cancel() 关闭流
```

不用 EventSource（Day2 结论：自动重连对 LLM 有害，不支持 POST）。

#### 关键理解

- `response.body.getReader()` 不等响应结束，到了多少读多少
- `reader.read()` 阻塞等待，服务端 write 一次客户端就醒一次
- 这就是 Anthropic Python SDK 内部做的事，SDK 只是封装了这层解析

### 四、今日认知变化

1. **模型越强，0-shot 越够用** — Few-shot 的价值从"教格式"转向"控精炼度"
2. **1-shot 性价比最高** — 3-shot 边际收益低，input 成本高
3. **prompt 控 JSON 不可靠** — 未转义引号问题，需要 Structured Outputs（协议层）解决
4. **负面示例是后备手段** — 指令写清楚就够了，模型做不对再上
5. **示例顺序无锚定效应** — 不用纠结先放哪个
6. **1个精准 ≈ 3个通用** — 动态示例选择省 20% 成本，值得做
7. **SSE 服务端极其简单** — 设 header + 循环写格式化文本
8. **fetch + ReadableStream 是 LLM 客户端的标准模式** — 不用 EventSource，手动解析更可控

---

## Day4: Extended Thinking + 流式 JSON 解析

### 实验总览

共 8 个实验文件，覆盖三大主题：
1. Extended Thinking 质量对比（4 个实验）
2. Thinking + Streaming 行为观察（3 个实验）
3. 穿插：流式 JSON 增量解析（1 个实验）

### 一、Extended Thinking 质量对比

#### 实验 1：基础任务 × 4 种配置（day4_extended_thinking.py）

| 任务 | Off | Adaptive | Budget 1024 | Budget 8192 |
|------|-----|----------|-------------|-------------|
| BST Bug 分析 | ✅ | ✅ | ✅ | ✅ |
| 架构决策 | 合格 | 合格 | 合格 | 合格 |
| 约瑟夫环(12人) | ✅ | ✅ | ✅ | ✅ |

**结论：任务太简单，四种配置全部答对，thinking 没有体现出价值。**

Adaptive 模式下 thinking 字符数：1500-1700 字符，说明模型自己判断这些任务"值得想一下但不用想太多"。

#### 实验 2：Budget 精细扫描（day4_budget_sweep.py）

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

#### 实验 3：真正难的任务（day4_hard_thinking.py + day4_check_code_exec.py）

上一轮任务太简单，换了 4 个更难的任务：

| 任务 | Off（关闭 thinking） | Enabled + Budget 8192 |
|------|---------------------|----------------------|
| 变种约瑟夫环(17人/每3/从5开始) | ✅ 正确(15) | ✅ 正确(15) |
| 代码执行模拟(递归+可变默认参数) | ❌ 答 6（错误） | ✅ 答 10（正确） |
| 多步字符串变换 | 中间步骤正确 | 中间步骤正确 |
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

#### Thinking 价值总结

| 场景 | Thinking 是否有帮助 |
|------|-------------------|
| 简单/经典问题（BST bug、标准约瑟夫环） | ❌ 没帮助，模型直接"背答案" |
| 需要精确模拟执行的复杂问题（递归+副作用） | ✅ 显著帮助，thinking 里的逐步推演是关键 |
| 陷阱题（等号对称性） | ❌ 没帮助，模型不开 thinking 也能识别 |
| 多步字符串变换 | ⚠️ 差异不大，两种都能做对 |

### 二、Thinking + Streaming 行为

#### 实验 4：流中的事件结构（day4_thinking_stream.py）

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

#### 实验 5 & 6：TTFT 影响（day4_ttft_compare.py + day4_ttft_hard.py）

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

### 三、穿插：流式 JSON 增量解析（day4_streaming_json.py）

#### 背景

模型流式输出结构化数据时，text delta 可能只包含半个 JSON 对象，不能直接 `json.loads()`。需要 buffer 拼接。

#### 方案 A：JSONL（JSON Lines）

每行一个独立 JSON 对象，行与行之间用换行符分隔，没有外层数组包裹：

```
{"code": 200, "name": "OK", "category": "成功"}
{"code": 404, "name": "Not Found", "category": "客户端错误"}
```

解析逻辑：`buffer += delta` → 按 `\n` 分割 → 逐行 `json.loads()`。十几行代码搞定。

实测结果：8 条数据，首条 2.62s，总耗时 3.84s。

#### 方案 B：JSON 数组

标准 JSON 数组格式 `[{...}, {...}]`，需要手写状态机：

- 跟踪花括号深度（`brace_depth`）
- 处理字符串内的转义字符
- 凑齐完整的 `{}` 才能解析

40+ 行代码，复杂且脆弱。

实测结果：5 条数据，总耗时 2.61s。

#### 对比

| 维度 | JSONL | JSON 数组 |
|------|-------|----------|
| 解析代码量 | ~15 行 | ~40 行 |
| 流式友好 | ✅ 收一行解析一行 | ❌ 需状态机 |
| 容错性 | 高（一行坏不影响其他行） | 低（一处错全部废） |
| 生产推荐 | ✅ 如果非要 prompt 控格式 | ❌ 不值得 |

#### 核心认知

- **JSONL 天然适合流式场景**——每行独立可解析，不需要等完整响应
- **但 prompt 控格式本身不可靠**——模型可能加解释文字、漏引号、输出不合法 JSON
- **生产环境的正解是 Structured Outputs**（`response_format: json_schema`）——API 层保证输出格式合法，不靠 prompt 祈祷
- JSONL 不是 LLM 特有的——BigQuery 导出、日志系统、OpenAI Batch API 都用这个格式

### 今日认知变化

1. **Thinking 不是万能的，也不是线性的** — budget 翻倍不等于质量翻倍，甚至可能退步（2048 比 1024 还差）。有随机性。
2. **Thinking 的真正价值在精确模拟类任务** — 递归执行跟踪、多步状态变换，需要"working memory"的场景。简单问题、陷阱题都不需要。
3. **Thinking 对 TTFT 影响巨大** — 复杂问题下 TTFT 从 2.67s 涨到 27s，用户体验需要"思考中"动画来弥补。
4. **模型不一定用完 budget** — Budget 16384 的实际 thinking 字符可能比 8192 还少，模型会自己判断"够了"。
5. **流式 JSON 解析首选 JSONL** — 但 prompt 控格式不可靠，生产环境应该用 Structured Outputs。
6. **脚本注释里的预期答案也会错** — 代码执行题的正确答案是 10（已验证），不是注释写的 12。提醒：任何"人工推导"都要用代码验证。

### 产出文件清单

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

---

## Day5: Structured Outputs vs Prompt 引导 + 周复习

### 一、实验1: 三种方案对比（day5_structured_basic.py）

#### 实验设计

5 条不同风格 Bug 报告（简洁/啰嗦/中英混杂/模糊/多问题混合），每条跑 2 次，共 10 次/方案。

三种方案：
- **A: 纯 Prompt 引导** — prompt 里写"请严格输出 JSON 格式"+ 示例结构
- **B: strict tool use + 手写 Schema** — tools 参数传入手写 JSON Schema，`strict: True` + `tool_choice` 强制调用
- **C: strict tool use + Pydantic Schema** — 从 Pydantic Model 自动生成 JSON Schema，其余同 B

#### 实验结果

| 方案 | JSON 解析率 | Schema 合规率 | 平均 tokens |
|------|-----------|-------------|------------|
| A: 纯 Prompt 引导 | 80% (8/10) | 80% (8/10) | 77 |
| B: strict tool use + 手写 Schema | **100% (10/10)** | **100% (10/10)** | 259 |
| C: strict tool use + Pydantic Schema | **100% (10/10)** | **100% (10/10)** | 258 |

#### 失败分析

- 方案 A 的 2 次失败：多 bug 混合报告（第 5 条）时，模型输出了**数组**而不是对象（`list` object has no attribute `keys`）
- 方案 B/C 的 tokens 约是 A 的 3.3 倍——tool use 有固定的 schema 序列化开销

#### 核心认知

- 方案 B 和 C 结果完全一致——底层都是同一套 constrained decoding，区别只是 Schema 来源
- 纯 Prompt 在"多问题混合"输入上最容易翻车——模型倾向输出数组来覆盖多个 bug
- strict tool use 简单 schema 下可以做到 100%

### 二、实验2: 四种 Prompt 策略对比（day5_prompt_json.py）

#### 实验设计

把 prompt 引导做到极致，看上限在哪。四种策略：

| 策略 | 思路 |
|------|------|
| A: 基础 prompt | 一句"请严格输出 JSON 格式"+ 示例结构 |
| B: 严格约束+XML | System 强调"只输出 JSON"+ XML 标签隔离指令/数据/规则 |
| C: Few-shot | 给一个完整的输入→输出示例 |
| D: 两步法 | 第一步自由分析，第二步从分析结果提取 JSON |

#### 实验结果

| 策略 | JSON 解析率 | Schema 合规率 | 平均 tokens |
|------|-----------|-------------|------------|
| A: 基础 prompt | 100% (10/10) | 80% (8/10) | 156 |
| B: 严格约束+XML | **100% (10/10)** | **100% (10/10)** | **122** |
| C: Few-shot | 100% (10/10) | 80% (8/10) | 163 |
| D: 两步法 | 100% (10/10) | 100% (10/10) | **662** |

#### 失败分析

- 策略 A 的 2 次失败：多 bug 混合报告时输出**数组**而非对象，JSON 合法但 schema 不合规
- 策略 C 的 2 次失败：多 bug 混合报告时模型自创 schema 结构（加了 `issues` / `bugs` 数组），Few-shot 示例没覆盖到这种场景
- 策略 B 的 tokens 最少（122）——严格约束反而让模型更简洁
- 策略 D 的 tokens 是 B 的 5.4 倍——两次 API 调用的代价

#### 结论

- 策略 B（严格约束+XML）综合最优——100% 合规 + 最少 tokens
- 策略 D 也 100%，但性价比低（token 开销 5.4 倍）
- 策略 A/C 在"多问题混合"输入上翻车——模型倾向输出数组或自创结构
- **即使最好的 prompt 策略（B），在简单 schema 下能到 100%，但不代表复杂 schema 也行**——引出实验 3

### 三、实验3: 复杂 Schema 下的可靠性（day5_complex_schema.py）

#### 实验设计

把简单 schema（5 个平级字段）升级为复杂 schema：
- 嵌套对象：`environment { os, browser, device, app_version }`
- enum 约束：severity / status / priority 都有固定值域
- 数组套对象：`steps [{ action, expected, actual }]`
- optional 字段：`workaround` 可为 null
- 类型约束：`affected_users` 必须是 int

对比纯 Prompt 引导（策略 B）和 strict tool use 两种方案。

#### 实验结果

| 方案 | JSON 解析率 | 完全合规率 |
|------|-----------|----------|
| A: 纯 Prompt 引导（策略 B） | 80% (8/10) | 80% (8/10) |
| B: strict tool use | **100% (10/10)** | 80% (8/10) |

#### 失败分析

- **纯 Prompt 的失败**：含日期范围（`2024-01-01到2024-12-31`）的输入两次都 JSON 解析失败——日期字符串中的特殊字符导致 JSON 语法错误（`Expecting ',' delimiter`）
- **strict tool use 的失败**：`steps` 字段类型错误——schema 要求 `array`，实际输出 `string`。这说明 OFOX 代理层对嵌套 array of objects 的 strict 约束可能不完整，原生 Claude API 应该能做到 100%

#### 关键发现

- JSON 解析：strict tool use 确保 100%，prompt 引导含特殊字符时翻车
- Schema 合规：**复杂 schema 下即使 strict tool use 也出了类型错误（80%）**——这是意料之外的
- 信息不足输入（"系统挂了"）：两种方案都能合理填充默认值，不会 crash
- 对比简单 schema 的实验 1（strict tool use 100%），复杂 schema 的合规率降了 20 个百分点
- **prompt 引导在复杂 schema 下的可靠性上限明显低于简单 schema**
- 这正是 Structured Outputs 存在的意义——原生 API 的 constrained decoding 应该能在复杂 schema 下也保持 100%

### 四、核心认知：建议 vs 约束

这是 Day5 的最重要结论，也是整个周2的收束点：

#### Prompt 引导 = 建议

- 本质是用自然语言"请求"模型输出特定格式
- 模型大概率遵守，但没有硬保证
- 可能翻车的地方：未转义引号、字段遗漏、类型错误、加解释文字、enum 越界
- Schema 越复杂，翻车概率越高
- 所有 prompt 技巧（XML 隔离、严格约束、Few-shot、两步法）都在提高遵从率，但无法达到 100%

#### Structured Outputs = 约束

- API 层面的 constrained decoding：生成每个 token 时，只允许合法的下一个 token
- 结构上 100% 合规：JSON 语法正确、字段齐全、类型匹配、enum 值域内
- 两种使用方式：手写 JSON Schema 或从 Pydantic Model 自动生成（实验 1 验证两者结果完全一致）
- **不保证语义质量**——格式对了但内容可能是胡说，语义质量仍需 prompt 控制

#### 生产环境策略

```
Prompt 控语义质量（角色+约束+WHY 驱动）
  +
Structured Outputs 控结构合规（API 层强制）
  =
既准又稳的输出
```

### 五、与 Day3 的闭环

Day3 发现的问题：prompt 控 JSON 不可靠（未转义引号破坏 JSON 结构）

Day5 给出了答案：
- **治标**：用更好的 prompt 策略（严格约束+XML）提高成功率
- **治本**：用 Structured Outputs（API 层 constrained decoding）彻底消除格式问题

### 六、周2 复习整理

#### 主线一：Prompt 五大技巧（Day1）

| 技巧 | 核心价值 | 何时用 |
|------|---------|--------|
| XML 标签 | 安全隔离（防 injection） | prompt 混合指令和用户数据时 |
| Few-shot | 控格式省 token（1-3个最佳） | 需要严格输出格式时 |
| Role+约束 | 激活领域知识 + 可控输出 | 需要专业深度时 |
| Thinking | 复杂推理保障 | 模型犯错时才开 |
| WHY > WHAT | 泛化到未覆盖场景 | 规则写不完时，给动机 |

#### 主线二：System Prompt 设计（Day2）

四要素模板：角色 + 用户 + 原则 + 约束 = 产品人格

- 控 output 是成本最大杠杆
- Few-shot 两个杠杆：省 token + 控风格
- 好的 prompt 也定义"什么时候不回答"

#### 主线三：Few-shot 实战（Day3）

- 模型越强，0-shot 越够用
- 1个精准示例 ≈ 3个通用示例
- prompt 控 JSON 不可靠 → 引出 Day5 的 Structured Outputs

#### 主线四：Extended Thinking（Day4）

- Budget 与质量不是线性关系
- 杀手场景：精确模拟类任务（递归执行跟踪）
- TTFT 影响巨大（2.67s → 27s）

#### 主线五：Structured Outputs（Day5）

- Prompt = 建议，API = 约束
- 生产环境两者结合：prompt 控语义，API 控结构

#### 穿插线：实时通信

```
Day1: WebSocket 基础 — 全双工 + 服务端主动推送
Day2: SSE vs WebSocket 选型 — LLM 用 SSE 协议但不用 EventSource
Day3: SSE 服务端实现 — 设 header + 循环写文本
Day4: 流式 JSON 解析 — JSONL 天然适合流式
```

#### 周2 一句话

**Prompt 是建议，API 是约束。** 五大技巧提高建议的遵从率，Structured Outputs 从根本上消除格式不确定性。

### 七、今日认知变化

1. **Prompt 引导 = 建议** — 模型大概率遵守，但没有硬保证，Schema 越复杂越容易翻车
2. **Structured Outputs = 约束** — API 层 constrained decoding，结构 100% 合规，是格式问题的根本解
3. **语义和结构是两件事** — Structured Outputs 保证格式对，不保证内容对，语义质量仍需 prompt 控制
4. **生产环境要两手抓** — prompt 控语义质量 + API 控结构合规，缺一不可
5. **复杂 Schema 是 prompt 引导的照妖镜** — 嵌套对象、enum、数组套对象，每加一层复杂度，prompt 引导的可靠性就降一档

### 产出文件清单

| 文件 | 内容 |
|------|------|
| day5_structured_basic.py | 三种方案对比：纯 prompt vs strict tool use+手写Schema vs strict tool use+Pydantic |
| day5_prompt_json.py | 四种 prompt 策略对比：基础/严格约束+XML/Few-shot/两步法 |
| day5_complex_schema.py | 复杂 Schema（嵌套/enum/数组套对象/optional）下 prompt 引导的可靠性 |
