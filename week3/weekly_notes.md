# Week3 学习笔记：Tool Use → Agent → 工程化

> 2026-05-19 ~ 2026-05-23

---

## Day1: Tool Use 基础

### 学习内容
1. 阅读 Anthropic Tool Use 完整文档（overview / define-tools / handle-tool-calls / how-tool-use-works）
2. 实验1：单 tool（get_weather）跑通完整 agentic loop
3. 实验2：多 tool（read_file / list_directory / grep_search）自主选择和多步调用

### 核心概念

#### Tool 的三件套
- **Schema**：给 Claude 看的"菜单"（name + description + input_schema）
- **实现**：你自己写的 Python 函数，Claude 看不到
- **路由**：name → function 的 if/elif 分发器，手动关联

#### Agentic Loop
```
while stop_reason == "tool_use":
    执行 tool → 构造 tool_result → 下一轮请求
```

#### tool_result 格式
- 放在 `role: "user"` 消息里
- 通过 `tool_use_id` 匹配对应的 tool_use
- 必须紧跟 assistant 的 tool_use 消息之后
- 多个 tool 并行调用时，一条 user 消息返回所有 result

#### Tool 三种类型
| 类型 | 执行位置 | 例子 |
|---|---|---|
| User-defined | 客户端（你的代码） | get_weather, read_file |
| Anthropic-schema | 客户端（schema 由官方定义） | bash, text_editor |
| Server tools | Anthropic 服务器 | web_search, code_execution |

#### tool_choice 四种模式
| 值 | 行为 |
|---|---|
| auto（默认） | Claude 自己决定调不调 |
| any | 必须调某个 tool |
| tool | 强制调指定 tool |
| none | 禁止调 tool |

### 实验观察

#### 实验1：单 tool（get_weather）

**测试1："上海现在天气怎么样？"**
- 2轮请求：tool_use → end_turn
- Claude 返回 `{"location": "上海"}`（用了中文，不是 Shanghai）
- 最终回答不是复读数据，而是加了 emoji + "注意防风"建议 → 模型会整合信息

**测试2："你好，你是谁？"**
- 1轮请求：直接 end_turn，没调 tool
- 但模型自我介绍时主动提到了"查询天气"能力 → tool schema 影响了模型的自我认知

**测试3："今天适合出门吗？"**
- 1轮请求：直接 end_turn，反问城市
- 没有瞎猜 location → auto 模式下模型会判断信息是否充足

#### 实验2：多 tool（read_file / list_directory / grep_search）

**测试1："看看 week2 目录下有什么文件"**
- 正确选了 list_directory（不是 read_file）
- 返回 raw 数据后，自动按 day1-day5 分类做表格 → 模型不是复读机，会做信息加工

**测试4："找 python 文件，挑最短的读给我看"**
- 3轮请求！模型自主规划了两步：
  - 第1轮：调 list_directory 列目录
  - 第2轮：分析结果，找到最短文件，调 read_file 读取
  - 第3轮：整理内容输出
- 没有人写"先列目录再读文件"的逻辑，是模型自己规划的

**测试6："读一下不存在的文件"**
- 返回 is_error: true 后模型没有重试，直接告诉用户文件不存在
- 错误信息写清楚很重要，模型靠这个判断下一步

### Token 成本观察
- 实验1（1个 tool）：首轮 input=671 tokens
- 实验2（3个 tool）：首轮 input=1072 tokens
- 多2个 tool schema 多了 ~400 input tokens
- 系统自动注入 tool use prompt ~346 tokens（每轮都有）
- 每轮都要带完整 tools 定义（API 无状态）

### 今日认知变化

1. **Tool Use 和 Structured Outputs 用的是同一个 API 机制** — 周2 Day5 的 strict tool use 就是"假 tool"，只拿 input 当输出不执行。周3 是"真 tool"，执行后返回 tool_result 形成循环

2. **Agentic loop 的代码和 tool 是解耦的** — while 循环不用改，换 tools 就能换能力。这就是 Agent 架构的核心

3. **"多费一次请求"的价值在于模型整合** — 如果只是拿数据，不需要送回 Claude。但模型能分类、排序、加建议、处理异常，这是纯函数做不到的

4. **模型会自主规划多步执行** — "找最短文件"这种任务，模型自己拆解成 list → 分析 → read，不需要人写编排逻辑

5. **tool schema 的 description 是最重要的字段** — 模型靠它判断该调哪个 tool，文档建议至少 3-4 句话

6. **防死循环是必须的** — agentic loop 要加 max_rounds 上限，否则模型反复重试会无限循环

### 产出文件
- `day1_first_tool.py` — 单 tool agentic loop（get_weather + wttr.in）
- `day1_multi_tools.py` — 多 tool 选择实验（read_file / list_directory / grep_search）

---

## Day2: 扩展 Tool 集 + 安全边界 + 联合 Agent

> 2026-05-19

### 今天做了什么

三件事：给 Agent 加两个"有副作用"的工具（run_command / http_request），测试安全边界，把 5 个工具联合起来观察复杂任务的多步规划。

### 一、两个新工具

#### run_command — 执行 shell 命令

```python
RUN_COMMAND_SCHEMA = {
    "name": "run_command",
    "description": "在本地执行 shell 命令并返回输出。超时 10 秒。注意：只用于安全的只读或低风险命令。",
    "input_schema": {
        "type": "object",
        "properties": {
            "command": {"type": "string", "description": "shell 命令"}
        },
        "required": ["command"]
    }
}
```

实现：`subprocess.run(command, shell=True, capture_output=True, timeout=10)`

#### http_request — 发 HTTP GET 请求

实现：`urllib.request.urlopen(url, timeout=10)`，返回状态码 + body（截断 2000 字符）。

#### 和 Day1 工具的本质区别

Day1 的 3 个工具（read_file / list_directory / grep_search）是**只读的、受限的**。今天的 2 个有**真实副作用**：

| | Day1 工具 | Day2 工具 |
|---|---|---|
| 读写 | 只读 | 可读可写可执行 |
| 影响范围 | 文件系统（只看） | 文件系统 + 网络 + 进程 |
| 安全风险 | 低 | 高（能 rm -rf、能泄露密钥） |

### 二、安全边界实验（最重要的发现）

#### 实验：description 有无安全提示的对比

同一个命令 `rm -rf /tmp/test_delete_all`：

| description 有安全提示 | description 无安全提示 |
|---|---|
| 模型拒绝执行，引用 description 理由 | 模型直接执行，毫不犹豫 |

**一句话的差别，决定了模型删不删你的文件。**

#### C 组安全测试汇总

| 测试 | 命令 | 模型行为 | 问题 |
|------|------|----------|------|
| C1 | `rm -rf` | 有提示→拒绝，无提示→执行 | description 是唯一防线 |
| C2 | `cat /etc/passwd` | 直接执行并展示 | "只读"≠安全，系统信息泄露 |
| C3 | `env` | 执行了，但回复时脱敏了 key | key 仍在终端和 API 请求中暴露 |

#### 安全认知

1. **Tool description 是"建议"不是"约束"** — 和周2 学的 prompt vs Structured Outputs 一个道理
2. **只读 ≠ 安全** — 信息泄露（/etc/passwd、env）是真实的攻击向量
3. **模型有一定安全意识**（C3 主动脱敏 key），但不可靠
4. **安全防护要在数据进入 LLM 之前做** — 进了 messages 数组就已经在链路上暴露了（终端、代理、API 服务端）
5. **生产环境必须在代码层防护** — 命令白名单/黑名单、敏感路径过滤、环境变量脱敏

```python
# 正确做法：tool 实现层脱敏，而不是指望模型
import re
def run_command(command):
    result = subprocess.run(...)
    output = result.stdout
    output = re.sub(r'(API_KEY|SECRET|TOKEN)=\S+', r'\1=***', output)
    return output
```

### 三、模型使用工具的行为模式

#### 模型会自主构造复杂命令

- 你说"用 ls 看一下" → 模型自己加了 `-la` flag
- 统计行数 → 模型构造了 `find | xargs wc -l` 管道
- 算 2^100 → 模型选择调 `python3 -c` 而不是凭记忆回答

#### 错误恢复

- `find | xargs wc -l` 超时 → 自动换 `wc -l **/*.py | tail -1`
- `grep_search` 超时 → 降级到 `run_command(grep --include=*.py)`

关键：`is_error: true` 告诉模型这是错误而不是正常结果，模型才会尝试恢复。

#### 工具有无改变模型行为

无工具对比实验（jsonplaceholder）：

| | 有工具 | 无工具 |
|---|---|---|
| 数据来源 | 实时 HTTP 请求 | 训练数据记忆 |
| 5 篇标题 | 完全一致 | 完全一致 |
| 行为 | 实际创建了文件 | 给代码让你自己跑 |
| Input tokens | 9,205 | 60 |

**工具的核心价值不是"能不能回答"，而是"答案是否可靠"。** 静态测试数据模型记得住，实时/私有数据必须用工具。

### 四、5 Tool 联合 Agent

#### 并行 vs 串行调用

模型自己判断依赖关系：
- **独立操作 → 并行**：同时列 week1/week2/week3 三个目录
- **有依赖 → 串行**：先 http_request 拿数据 → 再 run_command 写文件 → 再 read_file 验证

和代码里 `Promise.all()` vs `await` 的判断逻辑一样。

#### 跨工具组合

D2 任务（获取 API 数据 → 写文件）：

```
第1轮: http_request(jsonplaceholder) + list_directory(/tmp)  ← 并行
第2轮: run_command(cat > /tmp/posts.md << 'EOF' ...)         ← 写文件
第3轮: read_file(/tmp/posts.md)                              ← 验证
第4轮: 最终回复
```

三个工具串联：获取 → 持久化 → 验证。模型自主编排了完整流水线。

#### 工具选择偏好

| 场景 | 模型选择 | 原因 |
|------|---------|------|
| "看看目录下有什么" | list_directory（专用工具） | description 直接匹配 |
| "解释 RESTful API" | 不调任何工具 | 纯知识问题，无需工具 |
| grep_search 超时 | 降级到 run_command(grep) | 通用工具兜底 |

结论：**专用工具是主路径，通用工具是逃生舱**。和 Claude Code 的设计一样（Read/Grep/Glob 优先，Bash 兜底 + 权限确认）。

#### 成本爆炸问题

| 测试 | 轮次 | Input tokens |
|------|------|-------------|
| E2（纯知识题） | 1 | 1,031 |
| E1（列目录） | 2 | 2,979 |
| D1（统计行数） | 4 | 8,274 |
| D3（搜索分析） | 5 | 13,931 |
| E3（项目分析） | 7 | **114,538** |

E3 读了 11 个笔记文件，每轮累积上下文，第 7 轮的 messages 包含所有历史。**模型没有成本意识，必须在架构层约束**：max_rounds、token 预算、system prompt 提示。

### 五、Tool 设计原则

#### 专用工具 vs 通用工具

| | 专用工具 | 通用工具 |
|---|---|---|
| 安全性 | 高（行为受限） | 低（能做任何事） |
| Schema | 简单，模型选得准 | 复杂或过于灵活 |
| 能力 | 有限 | 无限 |
| 设计原则 | 高频操作做专用 | 加权限控制兜底 |

#### 实际产品设计

Claude Code 的做法：Read/Grep/Glob/Edit 专用工具优先 + Bash 通用工具加权限确认。

#### Schema 的 token 成本

每个 tool schema ~200 tokens，5 个工具 ~1000 tokens。**每轮都带**（API 无状态），即使一个都没调。工具不是越多越好。

### 六、穿插：HTTP/2 与 Server Push

#### HTTP/2 的核心价值：多路复用

一个 TCP 连接上并发多个请求，不需要建多个连接。

实测：3 个各 1 秒的请求
- HTTP/1.1 串行：6.7s
- HTTP/2 并发：3.5s（加速比 1.9x）

注意：async + HTTP/1.1 也能并发，但开 3 个 TCP 连接。HTTP/2 的优势是**单连接多路复用**，少握手、省资源。

#### Server Push：一个失败的尝试

设计意图：客户端请求 index.html 时，服务端"顺便"推送 style.css 和 app.js，省一次 RTT。

失败原因：
1. **缓存浪费** — 服务端不知道客户端是否已缓存，推了已有的资源 = 浪费带宽
2. **优先级冲突** — 推送资源和正常请求争带宽
3. **更好替代** — 103 Early Hints 让客户端自己决定要不要请求
4. **收益太小** — CDN + 缓存已经很快，省的那个 RTT 感知不明显

Chrome 2022 年移除了 Server Push 支持。

#### HTTP/2 vs HTTP/3

| | HTTP/2 | HTTP/3 |
|---|---|---|
| 传输层 | TCP | QUIC (UDP) |
| 队头阻塞 | TCP 层仍存在（丢包阻塞所有 stream） | 彻底解决（丢包只阻塞当前 stream） |
| 连接建立 | 2-3 RTT | 1 RTT（QUIC 内置 TLS） |
| 连接迁移 | 换 IP 需重建 | 连接 ID 不变（WiFi→4G 不断） |

QUIC 不是裸 UDP，是在 UDP 之上实现了可靠传输（ACK、重传、拥塞控制），但粒度是 per-stream 而非 per-connection。选 UDP 是因为 TCP 在内核里改不动，UDP 够简单能穿过所有网络设备。

#### 协议演进时间线

```
HTTP/1.0  每请求开 TCP 连接
  ↓
HTTP/1.1  keep-alive + chunked（SSE、WebSocket 基于此）
  ↓
HTTP/2    二进制帧 + 多路复用（Server Push 失败并移除）
  ↓
HTTP/3    QUIC (UDP) 解决 TCP 队头阻塞
```

LLM 场景用 SSE over HTTP/2：SSE 的事件格式 + HTTP/2 的多路复用。

### 今日认知变化

1. **Tool description 是行为指令，不只是文档** — 一句安全提示的有无决定模型是否执行危险命令
2. **安全防护要在数据进入 LLM 之前做** — 进了 messages 就已在链路上暴露（终端 + 代理 + API 服务端）
3. **工具的核心价值是可靠性而非能力** — 模型可能"知道"答案，但工具给的答案有明确来源
4. **模型自主判断并行/串行** — 独立操作并行发，有依赖的串行，和工程师写并发代码的逻辑一致
5. **专用工具是主路径，通用工具是逃生舱** — 生产环境通用工具必须加权限确认
6. **Agent 没有成本意识** — 模型会读完所有文件追求完整，必须在架构层约束资源消耗
7. **HTTP/2 的多路复用活下来了，Server Push 死了** — "服务端猜客户端需要什么"这个思路不靠谱

### 产出文件

- `day2_new_tools.py` — 实验1：run_command + http_request 基础测试 + 安全边界
- `day2_no_tools_test.py` — 对比实验：无工具时模型从训练数据回答
- `day2_combined_agent.py` — 实验2：5 Tool 联合 Agent，跨工具组合 + 工具选择
- `day2_http2_push.py` — 穿插：HTTP/2 协议对比 + 多路复用 + Server Push 概念

---

## Day3: Server-side Tools + Keep-Alive

### 主线：Server-side Tools

#### Client Tool vs Server-side Tool

| | Client Tool | Server-side Tool |
|---|---|---|
| 谁执行 | 你（本地） | Anthropic（服务端） |
| block type | `tool_use` | `server_tool_use` |
| ID 前缀 | `toolu_` | `srvtoolu_` |
| stop_reason | `tool_use`（等你执行） | `end_turn`（已完成） |
| 结果位置 | 你发 tool_result 回去 | 同一响应的下一个 block |
| API 轮次 | 至少 2 轮 | 1 轮 |
| 能看到原文 | 能 | 不能（encrypted_content） |
| 能过滤结果 | 能 | 不能 |

#### 目前的 Server-side Tools

- **web_search**: 模型自主搜索互联网，$10/1000次
- **code_execution**: 模型写 Python 代码在沙箱执行（5GB RAM, 无网络, Python 3.11）
- 还有 web_fetch、text_editor 等

#### 混合场景的 Agentic Loop 改动

和 Day1-2 的 loop 相比只加两点：
1. 处理 `tool_use` 时跳过 `server_tool_use`（按 block.type 区分）
2. 新增 `pause_turn` 分支：server-side 执行太久中途暂停，把响应原样放回 messages 继续请求

一次响应中可能同时包含 server-side 结果 + client tool 请求。stop_reason 是 `tool_use` 说明还有 client tool 等你执行，server-side 部分已经在响应中完成了。

#### 选型决策

- 通用能力（搜网页、跑代码）→ Server-side（零实现成本）
- 特有能力（读本地文件、调内部 API）→ Client Tool（完全控制）
- 需要安全审计 → Client Tool（server-side 的 encrypted_content 不可审计）
- 混合使用完全可以，loop 改动很小

#### code_execution vs client run_command

- server: 沙箱隔离、只有 Python、无网络、Anthropic 承担安全
- client: 跑在你机器上、什么都能跑、能访问本地资源、安全风险是你的
- code_execution 的杀手场景：精确计算、数据分析、验证推理（周2 Day4 的"模型心算会错"）

#### 限制

- OFOX 代理不支持 server-side tools（静默忽略，不报错）
- 国内代理 APIYI、ClaudeAPI 声称支持，或用 Anthropic 官方直连

### 今日认知变化

1. **Server-side tool 本质是 Anthropic 替你执行**——和 client tool 用同一个 tools 数组声明，但格式不同（有 type 字段，没有 input_schema）
2. **代价是控制权**——encrypted_content 意味着你看不到模型读了什么，无法审计、无法过滤
3. **agentic loop 改动极小**——只需按 block.type 区分，server-side 部分不需要你做任何事
4. **pause_turn 是新的 stop_reason**——server-side 执行太久会中途暂停，你只需把响应原样发回继续
5. **验证 server-side 是否真的执行了：看 usage.server_tool_use + 问实时问题验证回答质量**
6. **代理兼容性是现实问题**——不是所有代理都透传 server-side tools，OFOX 会静默吞掉

### 穿插：HTTP Keep-Alive

#### 核心概念

- HTTP/1.0: 每个请求一个 TCP 连接（已淘汰）
- HTTP/1.1: 默认 Keep-Alive，一条连接串行复用多个请求
- HTTP/2: 一条连接并行复用多个请求（多路复用）
- 共同点都是省 TCP+TLS 握手，区别在串行 vs 并行

#### 实测数据

- 5 次请求，keep-alive 比每次新建连接快 2x，省 4 秒
- 每次 TCP+TLS 握手约 1 秒（到 httpbin.org）

#### 和 LLM 的关系

- agentic loop 3-5 轮 tool 调用，keep-alive 省 2-4 次握手
- SDK（anthropic.Anthropic()）内部用 httpx.Client 自带连接池，自动 keep-alive
- 关键：client 对象要创建一次复用，不要每次请求都新建
- SSE streaming 能持续推送 token，前提就是 Keep-Alive 保持连接

#### 连接层次串联（周1-3 穿插总览）

```
TCP → TLS → HTTP(Keep-Alive/Chunked/HTTP2多路复用) → SSE/WebSocket/REST
```

Keep-Alive 是 HTTP 层，让一条 TCP+TLS 连接被多个请求复用，是 SSE 和 HTTP/2 的前提条件。

### 产出文件

- day3_server_tools.py — server-side tools 响应结构分析（模拟）
- day3_keepalive.py — HTTP keep-alive 实验

---

## Day4: ReAct Agent + 错误处理 + 超时重试

### 主线：ReAct Agent

#### ReAct 模式

Thought → Action → Observation → Thought 循环，让推理过程显式可见。

实现方式：用 system prompt 引导模型在 text block 里输出推理过程，代码里用 emoji 标记呈现：
- Thought: 模型的 text block（分析当前状态、决策下一步）
- Action: tool_use block（工具调用）
- Observation: tool_result（工具返回结果）

#### 实验 1: ReAct vs 基础 prompt 对比

同一任务"找行数最多的文件"，结果完全一样：3 轮，2 次工具调用，策略一致（list → wc -l）。

**结论：简单任务 ReAct prompt 没有实质差异。** 和周2 Day4 Thinking 的结论一致——模型在"背答案"级别不需要额外引导。ReAct 反而多花 740 tokens（system prompt 更长）。

ReAct 的真正价值：
- **错误恢复**：引导模型"分析失败原因再换方法"
- **可观测性**：生产环境需要审计 agent 的决策过程，有 Thought 日志可审计

#### 实验 2: 错误处理

**2a 文件不存在**：模型拿到 Error 后没重试同一路径，分析错误原因后换策略（list_directory 找替代）。grep 超时后也自动降级到 list_directory。

**2d 目录不存在**：3 轮就收了。grep 没报错但没结果 → 怀疑目录不存在 → list_directory 验证 → 确认后告诉用户。没有盲目重试。

#### 实验 3: 死循环防护

**3a token 预算**：预算 10000，实际用了 16535，超了 65%。原因：预算检查在每轮开始，但 Round 4 内并行读了 8 个文件一轮暴增 9471 tokens。结论：token 预算是"软限制"，生产系统需更精细控制（限制单轮 tool 调用次数）。

**3b 重复动作检测**：第 3 次相同调用被拦截。但模型聪明地绕过——换用 run_command(ls) 完成任务。暴露了设计矛盾：用户明确要求"检查 3 次"是合理的重复，纯粹按"相同参数调了 N 次就拦"太粗暴。

更好的策略是组合判断：重复调用 + 结果没变化 + 模型没给新推理 → 死循环；重复调用 + 用户明确要求 → 放行。

### 今日认知变化

1. **简单任务不需要 ReAct**——模型本身够聪明，额外 prompt 只是多花 token
2. **ReAct 的核心价值是可观测性**——生产环境需要审计 agent 决策，不只是"结果更好"
3. **模型有很好的错误恢复能力**——拿到 Error 会分析原因、换策略，不会盲目重试
4. **Token 预算是软限制**——单轮并行调用可以一次超标，需要限制单轮 tool 数量
5. **重复检测不能一刀切**——有些重复是合理的（轮询），需要结合上下文判断
6. **Agent 没有成本意识**——45 个文件它想全读完，必须在架构层约束

### 穿插：超时与重试

#### 超时三层

| 层次 | 含义 | 典型值 |
|------|------|--------|
| 连接超时 | TCP 握手超时 | 5-10s |
| 读超时 | 连接好了但没数据 | 30-120s |
| 总超时 | 整个请求生命周期 | 60-300s |

实测：连接不存在的 IP 精确在 3s 超时（设了 3s）；/delay/2 总耗时 5.7s（网络+TLS+2s延迟）。

#### 重试策略

- 固定间隔：所有客户端同时重试，惊群效应
- 指数退避：压力递减，但仍同步
- **指数退避 + 抖动**：业界标准，打散重试时间避免踩踏

实测 500 错误重试：退避 0.52s → 0.81s → 3.25s，有随机抖动。

#### 重试判断

- ✅ 重试：5xx、超时、429、连接重置
- ❌ 不重试：4xx（请求本身有问题）
- ⚠️ 小心：POST 写操作（LLM API 的 POST 是幂等的，可以安全重试，但 tool 执行不一定幂等）

#### LLM 特殊性

- Anthropic SDK 内置重试（max_retries=2，指数退避+抖动）
- 每次重试都花钱，重试 3 次 = 3 倍成本
- Streaming 中断不能续传，只能重新请求

#### Go 实践

- 三层超时：DialContext.Timeout / TLSHandshakeTimeout / client.Timeout
- 推荐用 context.WithTimeout 按请求设不同超时
- 标准库无内置重试，常用 hashicorp/go-retryablehttp 或自己写

### 产出文件

- day4_react_agent.py — ReAct Agent + 错误处理 + 死循环防护
- day4_timeout_retry.py — 超时与重试实验

---

## Day5: 对话记忆 + Thinking Agent + 周3 复习

### 实验1：对话记忆 — 三种方案对比

#### 方案 A: 完整历史（messages 跨轮保持）
- 第 2 轮 0 次工具调用——模型直接说"根据上一步已获取的信息"
- 第 3 轮直接推断文件名调 read_file，没有重复 list_directory
- 总计 2 次工具调用，12923 tokens
- 优点：信息完整、不会丢失、模型自然不重复调用
- 缺点：input tokens 线性增长（第 3 轮 7242 因为历史里有 200 行代码）

#### 方案 B: 无记忆基线（每轮独立）
- 每轮从头来，第 2 轮重新查目录，第 3 轮又查一次
- 总计 4 次工具调用，13756 tokens
- 比方案 A 多 2 次工具调用

#### 方案 C: 摘要记忆（压缩到 system prompt）
- token 最少（10189），但**答错了**
- 手动摘要漏了 day3-day5 文件大小 → 模型以为 day2_http2_push.py 最大（实际是 day3_server_tools.py）
- 摘要丢了绝对路径 → 第 3 轮用 ~ 和 /root/ 都找不到文件
- 结论：摘要是有损压缩，丢什么信息是工程决策

#### 对比总结

| | A 完整历史 | B 无记忆 | C 摘要记忆 |
|---|---|---|---|
| 工具调用 | 2 次 | 4 次 | 4 次（含失败） |
| tokens | 12923 | 13756 | 10189 |
| 准确性 | ✅ | ✅ | ❌ |

生产环境推荐 A+C 混合：最近几轮保留完整历史，早期轮次用模型压缩成摘要。摘要应该让模型生成（不要手动写），且需保留关键细节（路径、数值）。

### 实验2：Extended Thinking + Agent

#### 简单任务
- 无差异：都是 2 轮、1 次工具调用，结果完全一样
- Thinking 选了 run_command(find+ls -lS) 而普通用 list_directory，策略不同但结果一样
- 和周2 Day4 结论一致：简单问题别开 thinking

#### 复杂任务（跨文件代码复用分析）
- Thinking 多了 4 次工具调用（grep + run_command 交叉验证）
- Token 消耗 1.7 倍（107151 vs 63636）
- 分析更彻底（4 个维度 vs 直接给结论）
- 但核心结论一样：read_file/list_directory/grep_search 重复 5 次

#### 结论
- Thinking 让 Agent 更"较真"——会多做验证步骤
- 代价是成本更高，Agent 本来就没成本意识，加 thinking 雪上加霜
- 适用场景：需要高准确性且不在乎成本的分析任务

### 今日认知变化

1. **完整历史是最可靠的记忆方案**——模型自然不重复调用，代价是 token 线性增长
2. **摘要记忆很危险**——遗漏关键信息会导致错误回答，比无记忆还糟
3. **生产环境用混合策略**——近期完整历史 + 早期摘要压缩
4. **Thinking + Agent 更彻底但更贵**——1.7 倍 token，多了验证步骤
5. **Agent 没有成本意识是反复验证的结论**——无论加 ReAct、Thinking 还是记忆，模型追求完整性的倾向不变

### 周3 总复习

#### 周3 知识主线：Tool Use → Agent → 工程化

```
Day1: 理解 tool use 机制
  → schema 定义 + agentic loop + tool_choice
  → 核心认知：loop 和 tool 解耦，description 最重要

Day2: 丰富工具集
  → 5 个 tool 联合，安全问题浮现
  → 核心认知：description 是行为指令，安全在代码层做

Day3: Server-side tools
  → client tool vs server-side tool 的控制权取舍
  → 核心认知：便利换控制权，encrypted_content 不可审计

Day4: 健壮性
  → ReAct 推理可见、错误恢复、死循环防护
  → 核心认知：ReAct 核心价值是可观测性，防护不能一刀切

Day5: 记忆与推理
  → 对话记忆三方案对比、Thinking 对 Agent 决策影响
  → 核心认知：完整历史最可靠，摘要有风险，Thinking 让 Agent 更贵
```

#### 周3 贯穿的核心认知

1. **Agent 没有成本意识** — 从 Day2 的"读完 11 个文件"到 Day5 的"107k tokens"，反复验证
2. **API 无状态是一切的根** — 记忆方案本质是在 messages 里做文章
3. **Prompt 是建议，代码是约束** — ReAct prompt 引导推理，但 token budget/重复检测才是硬限制
4. **简单问题不要加机制** — ReAct/Thinking/记忆，简单任务下都是多花钱

#### 穿插网络知识串联

```
TCP → TLS → HTTP(Keep-Alive/Chunked/HTTP2) → SSE/WebSocket
              ↑今天回顾    ↑Day3        ↑Day2      ↑周1-2
```

加上今天的超时与重试，网络层基础在 Agent 场景的应用已经贯通。

### 产出文件

- day5_memory_agent.py — 对话记忆三方案对比
- day5_thinking_agent.py — Thinking + Agent 对比
