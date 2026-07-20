# Week 11 Day 3 笔记

## 今天做了什么

按 week11_questions.md 的 Step 3（编辑落盘链路），回答 Q3+Q5：为什么 agent 常“事后 diff”、补全常“事前 preview”，以及多文件编辑是逐个还是批量。

**方法坚持实证**：自造四种样本，全部翻当前会话 rollout jsonl 核对字节——Write 成功 / Edit 成功 / 多文件并行 / Edit 失败。

产出：`edit_pipeline_analysis.md`。

## 关键发现（都能复核）

1. **写操作比读操作多一条 `patch_apply_end`**（落盘回执），靠同一 `call_id` 串联。
   - Write 成功：`changes.type="add"` + content 全文，stdout `A /path`。
   - Edit 成功：`changes.type="update"` + **`unified_diff`**（引擎在 apply 时自动生成的标准 diff，不是模型写的）。stdout `M /path`。
2. **`patch_apply_end` 的有无 = 是否真落盘的唯一可信标志**。Edit 失败（`old_string` 不存在）时**没有 `patch_apply_end`**，只有 call→output，磁盘 `cat` 验证原封不动。→ 失败在 apply 前的校验就短路了，压根没碰磁盘。
3. **多文件 = 批量成组，不是逐个走完**。并行发 3 个 Write，rollout 是三段：所有 call(288-290) → 所有 patch_apply_end(291-293) → 所有 output(294-296)。
4. **并发 apply + 结果归序**：第二段 patch_apply_end 顺序是 **2,1,3（乱序）**，说明落盘并发执行谁先完谁先冒回执；但 function_call_output 又被重新按 1,2,3 归位。

## Q3/Q5 收口

- **事后 diff vs 事前 preview = 落盘时机相对“展示”的先后**。Agent：先 apply 再展示 diff（diff 是 apply 的回执，改前不存在）→ 事后。补全：先展示幽灵文本、接受才落盘 → 事前。
- **深层**：agent 改“一批文件的最终态”（批量/原子/完成态），补全改“光标处一个候选”（单点/待确认）。本质是**批处理 vs 流式**。

## 编辑管线全貌

```
function_call(意图) → 预校验 →[失败:短路,磁盘不动,无 patch_apply_end]
                              →[通过] apply 落盘 → patch_apply_end(diff 诞生) → function_call_output
```

## 纪律自查

- 四种场景全部自造样本 + rollout 字节核对，无“嘴上说”。✅
- 补全侧无本机 rollout 实证，明确标为“强推断”而非实证。✅
- 未测项（patch_apply_begin 是否成对、apply 中途失败、写冲突）明确留作假设。✅

## 探针清理

`_edit_probe.txt` / `_multi_1..3.txt` 已删除。

## 下一步（Day 4）

Step 4 模块复用关系（Q4+Q6）：CLI / GUI / completion / chat 是共享底层还是复用部分组件；GUI 新增哪些真实组件；是否存在混合架构。抓手：Day1 见到的 `--source coco` / `--source traex` 两个 source 的归属，加 hooks 多来源共享事件名的证据，判断 GUI 是否只是共享 hook 协议的又一个 source。
