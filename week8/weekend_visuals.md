# 周8 Weekend 可视化素材

> 这份不是最终图片，而是图片脚本。后续无论转 Mermaid、Keynote、Figma 还是 Markdown 表格，都直接拿这里。

---

## 图 1：阶段二 RAG 出厂配置

### 标题

`阶段二 RAG 出厂配置：默认值不是拍脑袋，是被复检过的`

### 图意

表达“5 个旋钮里，哪些是收益主轴，哪些只是卫生措施”。

### Mermaid 草图

```mermaid
flowchart LR
    A[阶段二 RAG 默认配置] --> B[chunk=2000]
    A --> C[merge=min50]
    A --> D[top_k=2]
    A --> E[reranker wide=10]
    A --> F[embedding small-1536]

    B --> B1[避免 under-chunking]
    C --> C1[碎片归零\n卫生措施]
    D --> D1[通用默认最稳]
    D --> D2[multi-hop 可升 3]
    E --> E1[最大增益来源]
    F --> F1[带 reranker 时最省钱]
```

### 配套说明文案

- `chunk=2000`：不是越小越精细越好，之前主要是 under-chunking
- `merge=min50`：主指标不涨，但能消碎片，属于保洁工
- `top_k=2`：通用默认值；如果 query 明显多跳，可升到 3
- `reranker wide=10`：周7-8里最值钱的一个旋钮
- `embedding small-1536`：有 reranker 时，large 的下游收益买不回来

### 一句话 caption

`真正值钱的是 reranker 和合适的 chunk，不是把每个参数都往“大”调。`

---

## 图 2：长上下文 vs RAG 三维对比

### 标题

`长上下文 vs RAG：没有谁全赢，只有在哪条轴上取舍`

### 表格版

| 维度 | RAG | 长上下文 | 结论 |
|---|---:|---:|---|
| 整体 Completeness | 0.722 | 0.822 | LC 赢 |
| multi_hop | 0.577 | 0.769 | LC 大赢 |
| 成本 | 1x | 3.9x | RAG 赢 |
| TTFT | 1.08s | 1.41s | RAG 赢 |
| 端到端 | 4.88s | 2.13s | LC 赢 |

### Mermaid 草图

```mermaid
quadrantChart
    title 周8 正式对决：RAG vs Long Context
    x-axis 成本低 --> 成本高
    y-axis 质量低 --> 质量高
    quadrant-1 质量优先但更贵
    quadrant-2 又贵又弱
    quadrant-3 便宜但质量一般
    quadrant-4 理想
    RAG: [0.20, 0.55]
    LongContext: [0.75, 0.82]
```

### 配套说明文案

- LC 用更高 token 成本，买到更好的多跳综合能力
- RAG 在成本上长期占优，但质量短板主要暴露在多跳题
- 延迟不能只说一句“谁更快”，必须拆成 `TTFT` 和 `端到端`

### 一句话 caption

`把“RAG 还是长上下文”问成二选一，本身就把问题问窄了。`

---

## 图 3：决策框架图

### 标题

`真实系统怎么选：RAG 默认路，LC 升级路`

### Mermaid 草图

```mermaid
flowchart TD
    A[新 query / 新文档场景] --> B{语料大/会变/查询量高?}
    B -- 是 --> C[默认走 RAG]
    B -- 否 --> D{小文档/一次性/低运维优先?}
    D -- 是 --> E[直接走 Long Context]
    D -- 否 --> C

    C --> F{query 是多跳综合?\n或 rerank 分数整体偏低?}
    F -- 是 --> G[升级到 Long Context]
    F -- 否 --> H[保留 RAG 路]
```

### 配套说明文案

- `默认 RAG`：因为语料大、变化快、高流量时，成本优势会被无限放大
- `直接 LC`：因为小文档、一次性问题、低查询量时，少工程比省 token 更值
- `升级 LC`：因为有些 query 天生是多跳综合，RAG 漏斗结构性吃亏

### 一句话 caption

`最实用的设计不是选一条路走到底，而是让便宜路和兜底路并存。`

---

## 图 4：Provider 现实约束（可选）

### 标题

`Provider 不是接线问题，是架构变量`

### 表格版

| 能力 | Anthropic 心智 | DeepSeek 实测 | OFOX 实测 |
|---|---|---|---|
| Prompt Caching | 显式 + TTL + 写入溢价 | 自动 + 无 TTL + 零写入溢价 | 不稳定 / 不适合作为主依据 |
| web_search | 可用 | 可用 | 静默忽略 |
| code_execution | 可用 | 不支持 | 静默忽略 |
| web_fetch | 可用 | 不支持 | 网关异常 |

### 一句话 caption

`“兼容 Anthropic 接口”不等于“兼容 Anthropic 能力”。`
