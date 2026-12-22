# Week 18 Day 4：简历与面试材料

## 简历 bullet：AI Code Review

- 构建证据驱动的 AI Code Review CLI，基于 before/after Python 快照和 AST 收集变更函数、当前调用方、HTTP 入口及被删除 guard 契约；
- 设计 Prompt 与本地 finding 准入协议，要求模型引用真实 diff 行和影响证据，降低历史问题与无证据建议误报；
- 构建 2 正 2 负真实模型评估集，参考运行命中 2/2 应报案例并对 2/2 应弃权案例输出空列表。

## 简历 bullet：Reliable Coding Agent

- 构建本地交互式 Coding Agent，完成 REPL tool loop、参数协议校验、模型路由、JSONL 观测、成本 / cache usage 统计和离线报告；
- 设计 pre-tool hook 与有限恢复策略，通过红队发现并修复 mv、环境变量路径导致的受保护文件删除绕过，并固化为回归测试。

## 30 秒自我介绍项目版

> 我最近做了两个偏 AI 工程的项目：一个是可靠的本地 Coding Agent，重点解决工具调用的安全、观测和失败降级；另一个是证据驱动的 AI Code Review，不是把 diff 直接交给模型，而是先收集当前调用方、入口和 guard 契约，再约束模型 finding 必须引用真实证据，并用正反例评估误报控制。

## 3 分钟 Code Review 讲法

1. 问题：直接 diff review 容易报历史问题和泛化建议；
2. 设计：before/after 快照 → AST consumer / entry / guard context → LLM → 本地 evidence validation；
3. 例子：`dict.get` 改变返回契约，旧 `KeyError` fallback 被绕过；
4. 例子：HTTP handler 删除真实 `require_admin` guard，结合 guard 定义证明越权；
5. 结果：两正两负真实模型样例参考运行 4/4；
6. 边界：只支持简单 Python 静态关系，4/4 不是通用 benchmark。

## 3 分钟 Coding Agent 讲法

1. 问题：模型工具调用不能直接等价于本地执行；
2. 设计：模型建议 → 参数校验 → pre-tool hook → 工具执行 → tool result；
3. 红队：直接 rm 被拦截，但 mv + `$HOME` 曾绕过；
4. 修复：路径展开、realpath、检查 mv source 与 rm target；
5. 降级：第一次真实命令失败给模型一次恢复，第二次失败停止；
6. 边界：不是完整 shell sandbox。

## 高频追问与回答要点

| 追问 | 回答要点 |
|---|---|
| 为什么不用完整调用图？ | MVP 追求高 precision；只收集能静态证明的直接关系，未知关系视为证据不足 |
| 为什么需要本地 validator？ | JSON 格式合规不代表引用真实；本地验证 diff 行和证据坐标，限制模型幻觉 |
| 4/4 是否足够？ | 不够代表通用能力，只证明最小正反例闭环；后续应增加真实 PR / diff 集 |
| 为什么 requested 和 provider model 不同？ | API 回包可能做别名或服务端路由，因此必须分别记录，不能把请求名当实际模型 |
| hook 是否绝对安全？ | 不是；当前只覆盖已验证风险。红队绕过证明了 deny-list 局限，完整 shell sandbox 不在 MVP 范围 |
