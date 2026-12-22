# 参考答案（封存）

这里是抢跑时一次性写完的完整版（四层全含：loop + read_file/run_command/edit_file + pre_tool_use hook）。

**Day1–4 学习期间不要看。** 每天亲手搭完当天那一层后，再拿对应部分来对照。

- Day1 对照：`agent.py` 的 loop 主体 + read_file + call_model（tools 字段）
- Day2 对照：`edit_file`（先校验→再 apply→成功才回执）
- Day3 对照：`run_command` + `hooks/pre_tool_use.py`（exit code + fail-open）
