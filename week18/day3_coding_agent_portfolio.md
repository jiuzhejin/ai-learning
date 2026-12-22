# Week 18 Day 3：Coding Agent 作品收口

## 目标

把 Week 13-16 的分散学习成果从“每周笔记”收成一个可独立理解的 Agent 工程项目。

## 已完成的收口

新增 `week13/mini_agent/README.md`，将以下能力集中呈现：

```text
REPL Agent loop
Tool protocol
pre-tool hook
路径绕过红队与修复
模型模式与 auto router
JSONL 观测、成本与 cache usage
命令失败的一次有限恢复
```

## 3 分钟演示路径

~~~bash
cd week13/mini_agent
python3 agent.py

cd ../..
python3 week16/run_security_regression.py
python3 week15/generate_dashboard.py week15/runs
~~~

## 面试重点

> 我把模型工具调用当作不可信建议。模型可以提出 run_command，但真正执行必须经过本地协议校验和 hook。红队中发现了直接 rm 保护能被 mv 和路径表达绕过的问题，修复后加入回归；同时对已执行命令失败提供一次有限恢复，避免无限补救。

## 不额外做的内容

```text
不补 shell sandbox
不补审批 UI
不补多 Agent
不补复杂 dashboard
不为了作品而夸大为生产级权限系统
```
