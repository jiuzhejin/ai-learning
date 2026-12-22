# Week13 Day4 —— 错误处理、安全边界与使用体验

> Day4 目标：让交互式 mini-agent 在常见失败下保持可控，达到“自己敢用”的 MVP 边界。本日采用最小改动，不扩展为生产级重试或事务系统。

## 一、先用实验确认问题

### 1. API 连接失败

通过把 `agent.BASE` 临时设置为 `http://127.0.0.1:1`，实际观察到：

```text
ConnectionRefusedError
→ urllib.error.URLError
→ call_model() 原样抛出
→ main() 未捕获
→ 整个 REPL 退出
```

这确认了 API 错误会打穿当前 session，是 MVP 不能接受的体验问题。

### 2. hook 输入异常

执行：

```bash
printf '{bad json}' | python3 week13/mini_agent/hooks/pre_tool_use.py
```

观察到 hook 因 `JSONDecodeError` 以 `exit_code=1` 退出。

主程序的安全策略是：只有 `exit_code=0` 明确允许，其他退出码全部拒绝。因此 hook 异常不会放行命令，符合 fail-closed 边界。

## 二、实现的最小改动

### 1. API 错误归一化

`call_model()` 新增 `ModelCallError`，把以下错误转换为 agent 自己的错误：

- 网络连接失败
- HTTP 错误
- 请求超时
- JSON 或响应结构异常

用户不会直接看到完整的 `urllib` traceback。

### 2. API 失败时回滚当前消息 turn

`main()` 捕获 `ModelCallError` 后：

```text
删除 checkpoint 之后的所有消息
不增加 turn_no
不增加 turn_ids
不累计本轮 token 和成本
打印简洁错误
回到 >>>
```

不能把 API 异常伪造成 assistant 消息，因为模型实际上没有返回这条消息；也不能自动重试，因为当前 turn 之前可能已经执行过工具。

### 3. 工具异常转成 tool result

工具参数 JSON 解析失败、工具函数执行失败时，生成错误结果：

```json
{
  "ok": false,
  "content": null,
  "error": "工具调用失败：..."
}
```

然后仍然追加带有匹配 `tool_call_id` 的 `tool` 消息，让模型决定下一步，而不是直接打崩 session。

### 4. tool-call 协议校验

模型返回的 tool call 如果缺少 `id`，无法构造合法的配对 `tool` 消息，因此按模型响应格式异常结束当前 turn，并由 session 层回滚消息。

## 三、验证结果

### API 失败

实际得到：

```text
agent.ModelCallError: API 连接失败：[Errno 61] Connection refused
```

错误已从底层 `URLError` 归一化为 agent 层异常。

### 工具参数异常

模拟非法工具参数后观察到：

```text
[TOOL_RESULT] {"ok": false, "error": "工具调用失败：JSONDecodeError: ..."}
[STEP] 2
[FINAL] done
```

说明错误结果保持了 tool-call 协议，后续 step 可以继续。

### hook 异常

主程序调用异常 hook 时得到：

```python
{'allowed': False, 'reason': 'blocked by pre_tool_use hook'}
```

命令不会执行。

### 语法检查

```text
syntax_ok
```

## 四、明确保留的边界

本日没有实现：

- 自动重试和指数退避
- 文件修改或 shell 命令的副作用回滚
- 生产级错误分类体系
- 完整权限审批系统

消息回滚不等于外部副作用回滚。如果工具已经成功修改文件，随后 API 失败，文件修改不会自动恢复。这是当前 MVP 的已知限制，后续如有需要再通过预览、备份、幂等操作或事务化工具解决。

## 五、Day4 结论

Week13 MVP 已具备一条可控闭环：

```text
正常调用 → 工具执行 → 模型收尾
API 失败 → 当前 turn 回滚 → REPL 继续
工具失败 → 错误 tool result → 模型继续判断
hook 异常 → fail-closed → 命令不执行
```

到此不再继续扩展错误处理框架，下一阶段进入 Week14：在这个可运行 MVP 上做系统化 Prompt 调优。
