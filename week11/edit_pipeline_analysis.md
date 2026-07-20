# Week 11 Day 3：编辑落盘链路（Edit Pipeline）

> **回答 Q3 + Q5：** 为什么 agent 改代码常“事后给 diff”，而补全插件常“事前给 preview”？多文件编辑是逐个走完还是批量成组？
> **本日方法：** 延续 Day 2，全部自造样本 + 翻当前会话 rollout jsonl 的字节级证据。四种场景实测：Write 成功 / Edit 成功 / 多文件并行 / Edit 失败。

---

## 一句话结论

Agent 的编辑是一条 **“先校验 → 原子 apply → 后回执”** 的批处理管线：

```
function_call(意图) → 预校验 →[失败:短路,磁盘不动,无 patch_apply_end]
                              →[通过] apply 落盘 → patch_apply_end(diff 在此刻诞生) → function_call_output
```

- **diff 是 apply 的产物**，只有真落盘后才存在 → 所以 agent 只能**事后 diff**。
- 补全的**事前 preview** 发生在“落盘闸门”**之前**（幽灵文本，按 Tab 才写），根本不在这条管线上。
- 多文件是**批量成组**：所有意图先发，再集中 apply，再集中回显——不是逐个走完。

---

## 写操作在 rollout 里的记录结构（对比读操作）

Day 2 结论：读类工具（Bash/Read）是**两件套** `function_call` → `function_call_output`。

写类工具多一条 **`patch_apply_end`**（落盘回执），靠同一 `call_id` 串联：

| 场景 | 记录 | `changes.type` | stdout 标记 | 带什么 |
|---|---|---|---|---|
| **Write 成功**（新建） | 三件套：call → **patch_apply_end** → output | `"add"` | `A /path` | `content` 全文 |
| **Edit 成功**（改） | 四件套：call → **patch_apply_end** → output | `"update"` | `M /path` | **`unified_diff`** 标准 diff 文本 |
| **Edit 失败**（匹配不上） | **两件套**：call → output（无 patch_apply_end） | — | — | 错误信息，磁盘不动 |

### 关键证据

1. **Edit 成功**（本会话 line 268-270，`call_id ..Xb8t`）：`patch_apply_end.changes` 里自动生成了
   `unified_diff: "--- a/... +++ b/... @@ -1,3 +1,3 @@ -旧行 +新行"`。
   **这条 diff 不是模型写的，是引擎在 apply 那一刻算出来的。** ← Q5 的结构性根源。
2. **Edit 失败**（line 319-320，`old_string` 填了不存在的串）：**没有 `patch_apply_end`**，只有 call→output（"old_string not found..."），且 `cat` 验证磁盘内容原封不动。
   → **`patch_apply_end` 的有无 = 改动是否真落盘的唯一可信标志**，比工具口头 output 更硬。失败的编辑在 apply **之前**的校验就短路了，压根没碰磁盘。

---

## 多文件编辑：批量成组 + 并发 apply 归序

一条消息里并行发 3 个 Write（`_multi_1/2/3`），rollout line 288-296 的真实顺序：

```
line 288-290  function_call Write ×3        【第一段】三个"意图"先全部发出   (顺序 1,2,3)
line 291-293  patch_apply_end ×3            【第二段】三个"落盘回执"集中出现 (顺序 2,1,3 ← 乱序!)
line 294-296  function_call_output ×3       【第三段】三个"给模型回执"集中出现 (顺序 1,2,3)
```

- **分三段、批量成组**：所有 call 在前 → 所有 apply 居中 → 所有 output 在后。**不是** call→apply→显示逐个走完。
- **魔鬼细节**：第二段 `patch_apply_end` 顺序是 **2,1,3 而非 1,2,3** → **落盘是并发执行的，谁先写完谁先冒回执**；但给模型的 `function_call_output` 又被**重新按提交顺序归位**。即引擎做了“**并发 apply + 结果归序**”。
- 意义：agent 编辑是**批处理**模型——攒一批意图 → 一批 apply → 一组 diff/回执一起回显。天然只能“事后 diff”，且“一组 diff 一起给你看”。

---

## Q3 / Q5 收口

**Q5 为什么 agent 事后 diff、补全事前 preview？**
落盘时机相对于“展示”的先后决定的：
- **Agent**：先落盘(apply) → 再展示(patch_apply_end 的 diff) = **事后 diff**。diff 是 apply 的回执，改前不存在。
- **补全**：先展示(幽灵文本) → 接受才落盘 = **事前 preview**。内容在落盘前就得给你看。

**深层原因（Q3）**：
- Agent 改的是**“一批文件的最终态”**——批量、原子、完成态。批量最终态没法事前预览每一步。
- 补全改的是**“光标处的一个候选”**——单点、待确认。单点候选天然适合事前预览。
- 本质差异 = **批处理 vs 流式**。

---

## 仍是假设 / 未覆盖（诚实边界）

- **补全侧“幽灵文本/事前 preview”无本机 rollout 实证**：补全发生在 GUI 编辑器，不落进 CLI 的 `sessions/`。那半边是基于管线结构对称 + Week 10 观察的**强推断**，非本次实验实证。
- 未测：`patch_apply_begin` 是否成对存在（本会话只见到 `patch_apply_end`）；apply 到一半失败（磁盘/权限错误，区别于校验失败）的回执长相；并发写同一文件的冲突处理。
- ai-contribution 侧 `transformPayload`（adapter.js:99-121）把 `apply_patch` / `codegen_patch` 统一改写成 `apply_patch` 事件再上报——本日聚焦 CLI 落盘链路本身，此改写逻辑留作 hook 视角旁证，未展开。
