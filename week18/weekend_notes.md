# Week 18 收口：作品集与求职材料

## 本周结果

Week 18 没有新增产品功能，而是把已有学习成果整理为两个可展示项目：

```text
Evidence-Grounded AI Code Review
+
Reliable Local Coding Agent
```

## 最终交付

- `week18/README.md`：作品集总入口与最短验证路径；
- `week18/day1_project_map.md`：岗位能力 → 项目证据地图；
- `week13/mini_agent/README.md`：Coding Agent 项目级 README；
- `week17/README.md`：Code Review 项目级 README；
- `week18/day4_resume_interview.md`：简历 bullet、口述稿和高频追问。

## 作品集策略

```text
先展示 Code Review
→ 更容易用 before/after 样例解释 AI 应用价值与评估

再展示 Coding Agent
→ 展示工具、安全、可靠性与观测工程深度
```

## 真实性原则

- 只保留已经实现并可运行的命令；
- 4/4 只称为小型参考评估，不称通用 benchmark；
- JSON 是当前真实报告格式，不写未实现的 Markdown renderer；
- Coding Agent 明确不是完整 shell sandbox；
- 价格与 provider 实际模型名按回包 / 配置分别记录。

## 最终核验

```text
Week 16 local security regression：通过
Week 17 temperature=0 真实评估：连续两轮均 4 / 4
  - true positive cases：2 / 2
  - true negative cases：2 / 2
```

两轮一致说明低随机性配置下，这个小型样例集当前表现一致；它不是通用 benchmark，也不能替代更大规模的稳定性评估。

## Week 18 结论

现在已有两个可用于 AI、AI 后端和后端岗位的项目主线。下一步 Week 19 应从这两个项目出发练系统设计：Agent 平台、Code Review 服务、上下文收集、评估与成本 / 安全取舍，而不是重新学习孤立概念。
