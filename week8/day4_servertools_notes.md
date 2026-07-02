# 周8 附加实验 · server-side tools 透传验证

> 目标：验 DeepSeek `/anthropic` 端点、OFOX `/anthropic` 端点，支不支持 Anthropic 式
> server-side tools（web_search / web_fetch / code_execution），还是像 week3 那样静默忽略。
> 结论定阶段三/四这块能不能亲手跑。

## 方法

- **三态判别器**：code_execution 最干净——让模型跑代码算某字符串的 SHA256，本地算好真值核对。
  真执行 → 出现 `server_tool_use` + `bash_code_execution_tool_result` 块；只编一个哈希 → 没有 tool 块 = 静默忽略。
- **响应结构当铁证**：判执行与否**只看 `resp.content` 里的块类型**（有没有 `server_tool_use` + `*_tool_result`），
  **不看文本、也不看 `stop_reason`**。文本能编；`stop_reason` 只回答"这轮为什么停"（`end_turn`/`pause_turn`），
  跟"后端搜没搜"是两码事——静默忽略的代理照样给 `end_turn`。判执行的唯一铁证是**结果块在不在**。
- **错误信息当 oracle**：4xx 的 message 往往把白名单 enum 直接吐出来，省去逐版本试探。
- key 全走环境变量；用基础版 type（`web_search_20250305` / `web_fetch_20250910` / `code_execution_20260120`），真 Claude 中转也认，兼容性最大。

## 结果矩阵（同三工具，两 provider，四种行为）

| 工具 | DeepSeek `/anthropic` | OFOX `/anthropic`（bifrost 网关） |
|---|---|---|
| web_search | ✅ **EXECUTED**：`server_tool_use`+`web_search_tool_result` 都在，真返结果 | ⭕ **IGNORED**：纯 text，模型答"我无法联网" |
| code_execution | ❌ **REJECTED**：400，闭集 enum 反序列化失败 | ⭕ **IGNORED**：纯 text，markdown 写代码 +"I don't have execution" |
| web_fetch | ❌ **REJECTED**：400，同闭集 enum | 💥 **500**：`failed to convert bifrost request to the expected provider request body` |

四种失败模式各一份：真执行 / 硬校验拒绝 / 静默忽略 / 网关转换崩。

## 内容验证（补做：光看块类型不够，被追问后补的硬证据）

初版只看了**块类型**就把 web_search 判 EXECUTED——证据不足。补 dump `web_search_tool_result` 块**内容**后三层证据齐：
1. 结构：`server_tool_use`+`web_search_tool_result` 块在（非静默忽略）
2. 内容：真 URL（`apps.aavso.org/.../julian-date-converter`）+ 真 title + `encrypted_content`/`page_age`/`type:web_search_result` ——**正是 Anthropic web_search 原生 schema**，非空桩
3. **自主性 + 可证伪时效锚点（最硬）**：模型自发两次查询（`current UTC date today` / `top news headlines today`），最后答 **"Current UTC Date: June 25, 2026"=今天正确日期**。deepseek-chat 是非思考、知识截止在今天前的模型，**不靠 live 搜索答不出今天准确日期** → 铁证它真拿到实时数据。

- **"June 18"红旗=假警报**：初测那句"HN Daily feed June 18"是模型含糊提问下的松散措辞，不是后端过期。换成"精确报今天 UTC 日期+引用源 URL"这种带可证伪锚点的提问，立刻返回今天真数据。
- **方法论补丁（金句）**：*判执行，"块在不在"是必要不充分，还得看"块内容 + 一个可证伪的时效锚点（今天的日期就是绝佳 oracle）"。* 同 week 反复的"代理≠终点、别信文本"再深一层——连"结构块在"都可能不够，要拿可证伪锚点钉死。
- nuance（不影响结论）：生成是 deepseek-chat（自家模型），结果包成 Anthropic schema；搜索后端真且 live，DeepSeek 自建还是转接未知、不影响可用性。

## 关键发现

1. **DeepSeek `/anthropic` 只支持 web_search 一个 server-side 工具（两个版本）**，其余在 JSON 反序列化层就硬拒。
   证据就是那句 400：`unknown variant 'code_execution_20260120', expected 'web_search_20250305' or 'web_search_20260209'`
   —— 错误信息把完整白名单 enum 泄了出来，不用再逐个试 code_execution/web_fetch，enum 里没有就是没有。
2. **OFOX 实锤 week3：server-side tools 一律静默吞掉**（web_fetch 还多踩一个 bifrost 网关转换 bug 直接 500）。
   静默忽略 vs 硬拒是**两种完全不同的失败模式**：OFOX 假装收下、悄悄丢弃，模型退回训练数据答题；DeepSeek 用闭集 enum 当场顶回来。
3. **正对照自己长出来了**：web_search 在 DeepSeek 上结构性 EXECUTED，证明探针本身没写错——于是任何 IGNORED/REJECTED 都可信，消除"分不清代理不支持还是探针写错"的歧义（避开了 week2 Day2 Structured Outputs 全 IGNORED 的歧义坑）。

## 翻车 / 测量陷阱（当场救回）

第一次跑 OFOX，三个工具全 404 `Unsupported Anthropic API endpoint`，**三个一模一样**。
差点记成"OFOX 拒绝所有 server tool"——实际是路径打偏：`OFOX_ANTHROPIC_BASE_URL` 自带 `/v1`，
anthropic SDK 又往后拼 `/v1/messages`，成了 **双 /v1** → 404。那个环境变量是给裸 curl 的，不是给 SDK 的。
- **判据（金句）**：*同一个错跨所有工具齐刷刷出现 = 大概率链路/路径问题，不是按工具的能力差异。*
  按工具的真实能力差异应该**长得不一样**（像 DeepSeek 那样 1 执行 2 拒）。
- 归入 Day1"改旋钮可能改了代理定义"的测量陷阱家族：把**配置错误误记成提供方能力**。

## 预判 vs 现实（eval-first 记账）

- 押 DeepSeek 全 IGNORED → **错**。实际 1 EXECUTED + 2 REJECTED，两个轴都错（不是忽略、且部分支持）。
- 押 OFOX 静默忽略 → **对**（web_fetch 多送一个 500 彩蛋）。
- 老习惯再验：**代理对 server-side tools 的处理天差地别且不可预测，只能逐个 probe**；别靠猜。

## 对阶段三/四的结论（拍板）

- **要 web_search server-side** → 走 **DeepSeek**，能亲手跑、真后端、真返结果块。
- **要 code_execution / web_fetch** → DeepSeek/OFOX 都没有 → ①真 Claude 中转（APIYI/ClaudeAPI）②client-side 自己实现（week3 的 run_command 沙箱路线）。
- **OFOX 对任何 server-side tool 都别指望。**
- provider 策略补丁：DeepSeek 主 / OFOX 辅的格局不变；新增一条——**server-side tools 只 DeepSeek 的 web_search 可用，其余能力得另找路子**。

## 产出
- week8/day4_servertools_probe.py（三态判别探针，provider 可切）
