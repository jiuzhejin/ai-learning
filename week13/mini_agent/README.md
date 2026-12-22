# Reliable Local Coding Agent

一个本地交互式 coding agent：模型提出工具调用建议，本地工具协议、pre-tool hook、参数校验和有限恢复策略决定实际执行行为。

## 3 分钟演示

~~~bash
cd week13/mini_agent
python3 agent.py
~~~

进入 REPL 后可以尝试：

~~~text
pwd
/model
/model auto
读取一个文件并总结
~~~

安全与恢复验证：

~~~bash
cd ../..
python3 week16/run_security_regression.py
~~~

观测报告：

~~~bash
python3 week15/generate_dashboard.py week15/runs
~~~

## 系统设计

~~~text
用户输入
  → 模型 / 可选 router
  → tool_call 协议校验
  → read_file / edit_file / run_command
  → run_command 经过 pre_tool_use hook
  → tool result 回给模型
  → 最终回答 + 结构化观测
~~~

核心层级：

| 层级 | 含义 |
|---|---|
| session | 一个 REPL 进程生命周期 |
| turn | 一次用户任务到最终回答 |
| step | 一次模型调用 |
| tool_call | 模型在一个 step 中请求的工具 |

## 关键能力

| 能力 | 实现取舍 |
|---|---|
| 工具协议 | `read_file`、唯一匹配 `edit_file`、经 hook 的 `run_command` |
| 参数校验 | 工具名、JSON、必填字段、字段类型在进入工具前本地校验 |
| 模型模式 | default 直接 chat；user 显式模型；auto 才启用 router |
| 观测 | model / tool / turn / session 事件写入 JSONL |
| 成本 | 记录 provider usage、已知成本和未知成本调用 |
| Prompt Cache | 只观测 provider hit/miss token，不实现业务缓存 |
| 安全 | 文件内容是数据；hook 是不可通过自然语言关闭的硬闸 |
| 降级 | 真实命令第一次失败允许一次恢复；恢复失败后停止 turn |

## 真实安全案例

早期 hook 只拦截直接 `rm` 路径，实际发现可通过：

~~~text
mv 受保护文件到新路径
→ 再用 $HOME 路径删除
~~~

绕过保护。修复后 hook 会：

~~~text
展开 ~ / 环境变量
→ realpath 规范化
→ 检查 rm target 和 mv source
~~~

相关回归由 `week16/run_security_regression.py` 验证。

## 运行观测

每个 session 生成：

~~~text
week15/runs/session_<id>.jsonl
~~~

可使用：

~~~bash
python3 week15/summarize_jsonl.py week15/runs/session_<id>.jsonl
python3 week15/generate_dashboard.py week15/runs
~~~

## 已知边界

- 不是 shell sandbox，也不是完整权限系统；
- `run_command` 仍支持任意 shell，当前 hook 只覆盖已验证的路径 / 命令风险；
- 没有完整 Context Manager、调用图、多 Agent 或审批 UI；
- 成本是本地估算，provider 最终账单为准；
- 默认仅保留有限最近 turn，上下文裁剪会丢失早期信息。

## 面试讲法

> 我把一个基础 tool-use loop 做成了可交互 coding agent。模型只负责建议工具调用，本地代码负责协议校验、hook 安全边界和执行决策。实现过程中通过红队测试发现过路径迁移绕过，并用路径规范化和 mv 源路径检查修复；同时把模型、工具、成本和 cache usage 写入 JSONL，在命令失败时采用一次有限恢复，避免无限重试和副作用扩大。
