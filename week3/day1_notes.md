# Week3 Day1: Tool Use 学习笔记

## 学习内容
1. 阅读 Anthropic Tool Use 完整文档（overview / define-tools / handle-tool-calls / how-tool-use-works）
2. 实验1：单 tool（get_weather）跑通完整 agentic loop
3. 实验2：多 tool（read_file / list_directory / grep_search）自主选择和多步调用

## 核心概念

### Tool 的三件套
- **Schema**：给 Claude 看的"菜单"（name + description + input_schema）
- **实现**：你自己写的 Python 函数，Claude 看不到
- **路由**：name → function 的 if/elif 分发器，手动关联

### Agentic Loop
```
while stop_reason == "tool_use":
    执行 tool → 构造 tool_result → 下一轮请求
```

### tool_result 格式
- 放在 `role: "user"` 消息里
- 通过 `tool_use_id` 匹配对应的 tool_use
- 必须紧跟 assistant 的 tool_use 消息之后
- 多个 tool 并行调用时，一条 user 消息返回所有 result

### Tool 三种类型
| 类型 | 执行位置 | 例子 |
|---|---|---|
| User-defined | 客户端（你的代码） | get_weather, read_file |
| Anthropic-schema | 客户端（schema 由官方定义） | bash, text_editor |
| Server tools | Anthropic 服务器 | web_search, code_execution |

### tool_choice 四种模式
| 值 | 行为 |
|---|---|
| auto（默认） | Claude 自己决定调不调 |
| any | 必须调某个 tool |
| tool | 强制调指定 tool |
| none | 禁止调 tool |

## 实验观察

### 实验1：单 tool（get_weather）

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

### 实验2：多 tool（read_file / list_directory / grep_search）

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

## Token 成本观察
- 实验1（1个 tool）：首轮 input=671 tokens
- 实验2（3个 tool）：首轮 input=1072 tokens
- 多2个 tool schema 多了 ~400 input tokens
- 系统自动注入 tool use prompt ~346 tokens（每轮都有）
- 每轮都要带完整 tools 定义（API 无状态）

## 今日认知变化

1. **Tool Use 和 Structured Outputs 用的是同一个 API 机制** — 周2 Day5 的 strict tool use 就是"假 tool"，只拿 input 当输出不执行。周3 是"真 tool"，执行后返回 tool_result 形成循环

2. **Agentic loop 的代码和 tool 是解耦的** — while 循环不用改，换 tools 就能换能力。这就是 Agent 架构的核心

3. **"多费一次请求"的价值在于模型整合** — 如果只是拿数据，不需要送回 Claude。但模型能分类、排序、加建议、处理异常，这是纯函数做不到的

4. **模型会自主规划多步执行** — "找最短文件"这种任务，模型自己拆解成 list → 分析 → read，不需要人写编排逻辑

5. **tool schema 的 description 是最重要的字段** — 模型靠它判断该调哪个 tool，文档建议至少 3-4 句话

6. **防死循环是必须的** — agentic loop 要加 max_rounds 上限，否则模型反复重试会无限循环

## 产出文件
- `day1_first_tool.py` — 单 tool agentic loop（get_weather + wttr.in）
- `day1_multi_tools.py` — 多 tool 选择实验（read_file / list_directory / grep_search）
