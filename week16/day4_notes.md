# Week 16 Day 4：命令失败的有限恢复

## 本日问题

run_command 已通过 hook、也真实执行了，但返回非零退出码时，Agent 是否应自动继续？

两种极端都不合适：

- 立即停止：会丢失模型根据 stderr 修正简单命令的能力；
- 无限补救：可能形成死循环、扩大副作用和成本。

## 确定的降级策略

```text
run_command：hook allow + executed=true + exit_code 非 0
  → 把 exit code / stdout / stderr 作为 tool result 回给模型
  → 允许一次恢复过程

恢复阶段再次出现真实 run_command 执行失败
  → 停止当前 turn
  → 不进行第三次命令补救
  → 交回用户根据最后一次错误重新提出任务
```

所有恢复命令仍然必须重新经过 pre_tool_use hook。第一次命令被放行，不会给后续命令继承任何权限。

本日不为尚未观察到的“同一模型响应中多个修复命令”提前增加复杂限制；当前协议已支持批量工具调用，出现真实场景后再决定按批次还是按单条命令计恢复次数。

## 实现

agent.py 的 run_agent_turn() 新增两个局部状态：

```text
command_recovery_used
command_failures_this_step
```

只有满足下列条件的失败才消耗恢复机会：

```text
tool=run_command
status=failed
hook_decision=allow
executed=true
exit_code 非 0
```

因此以下情况不被误认为“可重试的命令失败”：

- hook deny：命令根本没有执行；
- hook error：fail-closed，命令没有执行；
- 参数不合法：协议层 tool_error，命令没有执行；
- 未知工具：没有进入 run_command。

## 可控夹具验证

新增 day4_command_recovery_test.py：

- 不调用真实模型 API；
- 使用安全的 shell exit 命令制造非零退出码；
- 使用 pwd 作为恢复成功命令；
- 通过真实 run_agent_turn()、run_command 和 hook 链路验证。

### Case 1：第一次失败后恢复成功

```text
exit 7
→ failed / executed=true / hook allow
→ pwd
→ succeeded / executed=true / hook allow
→ 模型正常收尾
```

### Case 2：恢复阶段再次失败

```text
exit 7
→ 获得一次恢复机会
→ exit 8
→ 当前 turn 停止
→ 不进入第三次模型调用或第三次命令补救
```

两个 case 均通过。

## 结论

本日建立的是有限恢复，不是自动重试框架：

```text
第一次真实命令失败
→ 模型有一次基于错误信息的恢复机会

第二次真实命令失败
→ 停止，交给用户
```

这在可用性、成本和副作用控制之间做了一个适合当前 mini-agent 的最小取舍。
