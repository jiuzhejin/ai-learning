# AI学习打卡Day13 | Server-side Tools：让Anthropic帮你跑工具

## 今天学了什么
周3主题Tool Use + Agent，Day1-2学的是client tool（你定义、你执行），今天学了另一种：**server-side tool**——Anthropic在服务端帮你执行，结果直接在响应里返回，你什么都不用做。

## 一句话总结
**Server-side tool用便利换控制权。零实现成本，但结果是加密的你看不到，该选哪个取决于你需不需要审计。**

## Client Tool vs Server-side Tool
之前写的read_file、run_command都是client tool：
```
你定义schema → 模型返回tool_use → 你本地执行 → 你把结果发回去
```
server-side tool（web_search、code_execution）流程完全不同：
```
你声明一下 → 模型决定调用 → Anthropic服务端执行 → 结果直接在同一条响应里
```
关键差异：
- block type不同：`tool_use` vs `server_tool_use`
- ID前缀不同：`toolu_` vs `srvtoolu_`
- stop_reason不同：`tool_use`（等你执行）vs `end_turn`（已完成）
- **你的agentic loop不需要处理server-side部分**，只管client tool

## 你获得了什么，失去了什么
获得的：
- 零实现成本，声明一行就能搜网页/跑代码
- 不需要维护搜索引擎、代码沙箱
- web_search搜索质量有保障（用的Brave Search）
失去的：
- **搜索结果是encrypted_content**，你看不到模型读了什么原文
- 无法过滤、定制、审计工具执行结果
- 按次额外计费（web_search $10/1000次）
选型很简单：通用能力（搜网页、跑代码）→ server-side；特有能力（读你的文件、调你的API）→ client tool；需要审计 → 必须client tool。

## 混合使用时loop怎么改
实际场景经常混合：web_search(server) + read_file(client)。你的agentic loop只加两行改动：
1. 处理tool_use时按`block.type`跳过`server_tool_use`
2. 新增`pause_turn`分支（server-side执行太久中途暂停，把响应原样发回继续）
一次响应里可能同时有server-side结果+client tool请求，stop_reason是`tool_use`说明还有client tool等你执行，server部分已经自动完成了。

## code_execution的杀手场景
回忆周2 Day4：模型心算递归执行结果会错（off答6，正确答案10）。code_execution解决的就是这个——模型写Python代码，Anthropic在沙箱里执行，stdout结果直接返回。和你Day2写的client tool run_command区别：server沙箱隔离（无网络），client跑在你机器上（能访问一切）。

## 踩坑：代理不支持
OFOX代理静默忽略了server-side tool声明——不报错，tool直接被吞掉，模型当没有工具回答。和周2 Day5 Structured Outputs被代理吃掉是同一个问题。国内代理APIYI、ClaudeAPI声称支持，或用Anthropic官方直连。

## 穿插：HTTP Keep-Alive
HTTP/1.1默认keep-alive，一条TCP连接串行复用多个请求（和HTTP/2并行复用不同）。实测5次请求keep-alive比每次新建连接**快2倍**，每次TCP+TLS握手约1秒。
和LLM的关系：agentic loop 3-5轮tool调用，SDK内部自动keep-alive复用连接。关键是`client = anthropic.Anthropic()`创建一次复用，不要每次请求都新建。Go里也一样，`http.Transport`自带连接池，`MaxIdleConnsPerHost`默认2太小，高并发要调到20-50。

## 今日核心认知
1. Server-side tool本质是Anthropic替你执行——便利换控制权
2. encrypted_content意味着不可审计，需要安全审计的场景必须用client tool
3. 混合使用时agentic loop改动极小——按block.type区分，只处理tool_use
4. 代理兼容性是现实问题，server-side tools不是所有代理都透传
5. Keep-Alive是SSE和HTTP/2的前提条件，SDK自动管理连接池
