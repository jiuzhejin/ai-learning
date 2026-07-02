# AI 进阶学习计划：周5-周8 阶段二总结

> 2026-06-04 ~ 2026-06-29

---

## 总览

| 周 | 主题 | 一句话总结 |
|---|---|---|
| 周5 | 长上下文 vs RAG 起步 + 决策树初版 | 架构选择不是信仰题，要先用成本、数据形态、查询模式拆清楚 |
| 周6 | Embedding / Chunking / Chroma / Reranker / Citations | RAG 不是“接个向量库”就完，检索质量来自一整条 pipeline |
| 周7 | Eval 体系 + 五旋钮调优收口 | 检索端能不能做工程决策，取决于你有没有可靠评测闭环 |
| 周8 | 组合复检 + LC vs RAG 正式对决 + Provider 现实校准 | 真正收口的不是某个更高分，而是知道什么时候该用哪条路 |

---

## 阶段二最后留下来的三样东西

### 1. 一条 RAG 默认配置

> `chunk=2000 + merge(min50) + top_k=2 + reranker(wide=10) + embedding=small-1536`

这是周5-7 打出来、周8 又回头复检后的默认出厂值。

关键不是背数值，而是背优先级：

- 真正值钱的是 **合适的 chunk + reranker**
- `merge` 是卫生措施，不是主要增益来源
- `top_k=2` 是通用默认，多跳 query 可以升到 3
- 有强 reranker 时，别急着为 large embedding 花钱

### 2. 一套长上下文 vs RAG 的判断框架

阶段二最后的结论不是“RAG 赢了”或“LC 赢了”，而是：

- **质量优先、多跳综合** → 偏长上下文
- **成本优先、定点查找、高流量** → 偏 RAG
- **真实系统** → 常常是 `RAG 默认路 + LC 升级路`

最实用的问法不再是“二选一”，而是：

> 哪类 query / 哪类文档应该走哪条路。

### 3. 一条 provider 现实约束

阶段二后半段补出来的硬结论：

- DeepSeek 的 Prompt Caching 不是 Anthropic 那套心智
- DeepSeek `/anthropic` 只支持 `web_search`
- OFOX 的 Anthropic 兼容端点不能默认等价于 Anthropic 能力

这意味着：

> provider 不是接线细节，而是架构变量。

---

## 每周主线

### 周5：先把“大方向”问对

周5做的不是 RAG 调参，而是先回答几个更基础的问题：

- 长上下文和 RAG 各自什么时候更合理
- 数据量、变化频率、查询量分别怎么影响选择
- Prompt Caching 在成本上能把长上下文拉回多少

这一周最关键的产出不是某次实验值，而是决策树初版：

- [week5/decision_framework.md](/Users/bytedance/ai-learning/week5/decision_framework.md)
- [week5/day1_notes.md](/Users/bytedance/ai-learning/week5/day1_notes.md)
- [week5/day2_notes.md](/Users/bytedance/ai-learning/week5/day2_notes.md)

### 周6：把 RAG 从概念拆成流水线

周6开始真正进入检索系统内部，把“RAG”拆成几个独立杠杆：

- embedding 模型怎么选
- chunk 怎么切
- top_k 怎么设
- reranker 值不值得上
- citations 怎么做成可验证而不是装饰

这一周的重要变化是：开始把“看起来合理”替换成“端到端 eval 说了算”。

代表材料：

- [week6/day1_notes.md](/Users/bytedance/ai-learning/week6/day1_notes.md)
- [week6/day2_notes.md](/Users/bytedance/ai-learning/week6/day2_notes.md)
- [week6/day4_notes.md](/Users/bytedance/ai-learning/week6/day4_notes.md)
- [week6/day5_notes.md](/Users/bytedance/ai-learning/week6/day5_notes.md)

### 周7：把五个旋钮真正收口

周7是阶段二检索端调优真正闭环的一周。

主要完成了三件事：

- 建 55 题测试集和三层指标体系
- 把 chunk / merge / top_k / reranker / embedding 五个旋钮逐个打穿
- 把“默认配置”从感觉变成可复检的结论

周7最值得反复看的不是具体扫参表，而是这页收口总结：

- [week7/day5_notes.md](/Users/bytedance/ai-learning/week7/day5_notes.md)

### 周8：从“调更高分”变成“学会怎么选”

周8把阶段二最后三个缺口补齐了：

1. 组合优化复检：单变量最优拼起来后还站不站得住
2. 长上下文 vs RAG 正式对决：质量 / 成本 / 延迟三维怎么判
3. Prompt Caching / provider / server-side tools：现实部署层面有哪些硬约束

收口材料建议按这个顺序读：

1. [week8/day5_notes.md](/Users/bytedance/ai-learning/week8/day5_notes.md)
2. [week8/weekend_notes.md](/Users/bytedance/ai-learning/week8/weekend_notes.md)
3. [week8/weekend_blog.md](/Users/bytedance/ai-learning/week8/weekend_blog.md)
4. [week8/weekend_visuals.md](/Users/bytedance/ai-learning/week8/weekend_visuals.md)

附加验证材料：

- [week8/day4_servertools_notes.md](/Users/bytedance/ai-learning/week8/day4_servertools_notes.md)
- [week8/day4_servertools_probe.py](/Users/bytedance/ai-learning/week8/day4_servertools_probe.py)
- [week8/web_search_demo.py](/Users/bytedance/ai-learning/week8/web_search_demo.py)

---

## 阶段二最值钱的五条方法论

1. **eval-first**：实验之前先定义判据，不要结果出来再挑指标。
2. **检索代理 ≠ 答案终点**：Hit、Recall 很有用，但最终要看回答是否完整可信。
3. **越大越好要自己验**：chunk、embedding、top_k、wide 都可能出现“看着更强，终点不涨”。
4. **先 probe provider，再设计能力**：接口兼容不等于能力兼容。
5. **系统设计优先可路由，不要死绑单一路线**：默认便宜路，保留升级兜底路。

---

## 读法建议

如果只想快速复习阶段二，建议顺序是：

1. 先看 [week7/day5_notes.md](/Users/bytedance/ai-learning/week7/day5_notes.md) 把检索端默认配置和五旋钮结论装回脑子里
2. 再看 [week5/decision_framework.md](/Users/bytedance/ai-learning/week5/decision_framework.md) 理清长上下文 vs RAG 的决策树
3. 最后看 [week8/day5_notes.md](/Users/bytedance/ai-learning/week8/day5_notes.md) 和 [week8/weekend_blog.md](/Users/bytedance/ai-learning/week8/weekend_blog.md) 把阶段二整体收口

如果是给别人转述，优先用：

- [week8/weekend_blog.md](/Users/bytedance/ai-learning/week8/weekend_blog.md)
- [week8/weekend_notes_xiaohongshu.md](/Users/bytedance/ai-learning/week8/weekend_notes_xiaohongshu.md)
- [week8/weekend_visuals.md](/Users/bytedance/ai-learning/week8/weekend_visuals.md)

---

## 一句话

阶段二学到的，不只是怎么把 RAG 调强，而是怎么判断什么时候该用它、什么时候该怀疑它、什么时候该切到别的路。
