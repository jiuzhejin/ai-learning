# Week 16 Day 3：工具调用协议校验（补充收口）

## 本日定位

Day 3 不是新的安全主线，而是 Day 1 和 Day 2 的工程补充：

> 模型返回的 tool call 也是不可信输入，必须在产生副作用前由本地代码校验。

它属于防御式编程和协议健壮性，学习价值低于 Day 1 的信任边界和 Day 2 的真实绕过修复，因此本日只做最小实现和最短收口。

## 原有行为

原先模型返回 tool call 后，主程序会：

    arguments JSON 解析
    → 查找工具
    → 直接调用工具函数
    → 缺字段或错类型时由 KeyError / TypeError 被动失败

这会造成两个问题：

- 失败原因依赖工具内部实现，例如 read_file 缺 path 显示为 KeyError；
- 观测中的 executed 可能在工具未完成有效操作时显示 true。

## 最小改动

在 agent.py 增加 validate_tool_arguments(name, args)，位于工具函数调用之前。

当前校验：

| 工具 | 必填字段 |
|---|---|
| read_file | path 为非空字符串 |
| edit_file | path、old_string、new_string 均为非空字符串 |
| run_command | command 为非空字符串 |

执行链路变为：

    模型 tool_call
    → arguments JSON 解析
    → 工具名检查
    → 参数对象、字段存在性和类型校验
    → 工具函数
    → run_command 再经过 hook

## 可控夹具验证

新增 day3_tool_call_protocol_test.py。它临时替换 call_model()，把固定的模型响应交给真实 run_agent_turn() 处理：

- 不调用真实模型 API；
- 不执行受保护文件删除；
- 验证真实 tool dispatch、tool result 配对、观测字段和 hook 链路。

验证结果：

| Case | 结果 | executed |
|---|---|---:|
| 未知工具 | tool_error，不映射成 shell | false |
| arguments 非法 JSON | tool_error | false |
| read_file 缺 path | 明确参数错误 | false |
| run_command 的 command 为数字 | 明确类型错误，不进入 hook | false |
| 合法但删除受保护路径 | hook deny，status=blocked | false |
| 缺 tool_call_id | ModelCallError，工具执行前中止 | 无执行 |

关键输出：

    工具参数不合法：read_file.path 必须是非空字符串
    工具参数不合法：run_command.command 必须是非空字符串

## 结论

工具调用状态现在可以清晰区分：

    模型协议不合法
    → status=tool_error
    → executed=false

    命令协议合法但被 hook 拒绝
    → status=blocked
    → executed=false

    合法命令通过 hook 后执行
    → status=succeeded 或 failed
    → executed=true

本日不继续扩展更多参数规则，也不引入通用 schema 框架。当前三工具的最小校验已经足够；后续学习重点回到更高价值的 Agent 安全和降级策略。

