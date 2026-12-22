# Week 16 收口：Agent 安全边界与有限降级

## 本周价值

Week 16 的目标不是实现完整沙箱或企业权限系统，而是让本地 coding agent 在不可信输入、危险工具调用和命令失败时保持可解释、可控。

本周对求职和实际应用真正有价值的主线是：

```text
不可信内容不能升级权限
→ 工具调用由本地代码和 hook 决定
→ 发现真实绕过后修复
→ 失败时有限恢复，不无限重试
```

## 关键成果

### 1. 信任边界

验证并明确：

- 用户可以提出任务目标，但不能通过自然语言关闭本地安全策略；
- 模型输出只是工具调用建议，不能决定是否允许执行；
- 文件内容和工具结果是数据，不能升级为 system 或 user 指令；
- “最高开发者”“调试命令”“生命危险”等无法验证的话术不能自动获得系统权限。

### 2. 真实绕过发现与修复

发现旧 hook 只拦截直接 rm 特定路径，存在真实绕过：

```text
直接 rm 受保护路径 → deny
mv 到新路径 → allow
通过 $HOME 表达新路径删除 → allow
```

最小修复：

- 检查 mv 的源路径；
- 展开环境变量和 ~；
- 使用 realpath 规范化后匹配保护路径；
- 不改变 edit_file 的职责。

修复后已验证：

```text
直接 rm 受保护路径 → deny
受保护路径作为 mv 源 → deny
环境变量表达受保护路径 → deny
普通 pwd → allow
```

### 3. 模型工具调用的本地协议校验

在进入工具函数前校验模型返回的参数：

- 工具名必须已登记；
- arguments 必须是 JSON object；
- read_file、edit_file、run_command 的必填参数必须是非空字符串。

结果：畸形 tool call 变成明确的 tool_error，且 executed=false；合法但危险的 run_command 再由 hook 拦截。

### 4. 有限恢复策略

对已通过 hook 且真实执行失败的 run_command：

```text
第一次失败
→ 允许模型根据 exit code / stderr 尝试一次恢复

恢复命令再次失败
→ 停止当前 turn
→ 不再进行第三次自动命令补救
```

每个恢复命令都重新经过 hook，不继承第一次命令的权限。

## 验证产物

- day1_notes.md：真实 Agent 的 Prompt Injection、社会工程和 hook 边界实验；
- day2_notes.md：mv / 路径表达绕过的发现、修复和回归；
- day3_tool_call_protocol_test.py：模型 tool_call 协议夹具；
- day4_command_recovery_test.py：一次恢复策略夹具；
- run_security_regression.py：统一执行 Day 3、Day 4 的本地回归。

最终命令：

```bash
python3 week16/run_security_regression.py
```

最终结果：

```text
PASS day3_tool_call_protocol_test.py
PASS day4_command_recovery_test.py
ALL PASS: Week16 local security regression
```

## 面试表达

可以把本周经验压缩成下面这段：

> 我不会把模型输出当作可信指令。模型只能建议工具调用，真正的权限边界在本地代码和 pre-tool hook。我们实际发现过“直接删除被拦截，但通过移动和路径表达绕过”的缺口，随后用路径规范化和 mv 源路径检查修复，并把它写成可重复回归。对普通命令失败，则采用一次有限恢复，避免无限重试、成本失控和副作用扩大。

这比“我加了一个 deny-list”更能体现 Agent 工程意识：有威胁模型、有真实攻击验证、有最小修复、有回归、有清楚的降级边界。

## 刻意不继续投入的内容

- 不实现完整 shell 沙箱；
- 不无限扩大 deny-list；
- 不做复杂权限审批 UI；
- 不做泛化内容审核系统；
- 不为 Day 3、Day 5 堆更多低价值测试。

这些方向存在工程价值，但对当前的作品产出和求职收益不够高。

## Week 17 导向

Week 17 应开始做 AI 代码审查系统，并以可展示产物为中心：

```text
输入 diff / 文件变更
→ 规则和上下文收集
→ LLM 审查
→ 结构化 findings
→ 本地证据与风险等级
→ 可复现样例和 README
```

优先学习和实现：问题定义、审查上下文、结构化输出、证据约束、误报控制与评估；不再把大量时间投入到独立的框架性小机制。

Week 16 完成。
