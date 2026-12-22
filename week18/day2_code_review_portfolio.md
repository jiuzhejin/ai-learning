# Week 18 Day 2：Code Review 作品收口

## 目标

把 Week 17 从学习目录整理成面试官可以独立阅读和运行的 AI 应用项目。

## 已完成的收口

- README 写清项目问题、快照输入、架构、审查准则、已知边界和一条命令评估；
- 明确 JSON 是当前真实输出，不写未实现的 Markdown renderer；
- 保留两正两负真实模型样例与参考 4/4 结果；
- 把 requested_model 和 provider_model 分开记录，避免把请求模型名伪装成实际模型。

## 3 分钟演示路径

~~~bash
cd week17
python3 evaluate_examples.py --output /tmp/week17_evaluation.json
~~~

展示顺序：

~~~text
Case 1：真实返回契约回归 → 报 correctness
Case 2：调用方已处理 → 空 findings
Case 3：无关历史风险 → 空 findings
Case 4：HTTP 入口删除真实 guard → high security
~~~

## 面试重点

不要说“模型很聪明所以能发现问题”，而应说：

> 本地程序先决定哪些函数有当前影响证据，再把变更函数、调用方、入口和 guard 契约发给模型。模型输出后，本地再验证它的 diff 行和证据坐标。这样重点是控制无证据 finding，而不是扩大模型自由搜索范围。

## 不额外做的内容

~~~text
不接 Git
不做完整调用图
不做 Web UI
不做自动修复
不把 4/4 写成通用 benchmark
~~~
