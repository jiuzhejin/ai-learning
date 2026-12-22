# Week 17 Day 4：安全 finding 的 guard 契约证据

## 问题

Case 4 最初只有：

```python
@router.get("/reports")
def list_reports(request):
    require_admin(request)  # before 存在，after 删除
```

路由装饰器证明函数可被外部访问，但 `require_admin` 这个名字不能严格证明它真的执行鉴权。

```text
函数名合理
≠
业务语义已被证明
```

## 最小语义上下文

不建立完整调用图，只补一类高价值证据：

```text
变更前存在、变更后被删除的直接 import 调用
+
该依赖在 before 快照中的真实函数定义
```

Case 4 增加：

```python
def require_admin(request):
    if not request.is_admin:
        raise PermissionError("admin required")
```

本地上下文收集器得到：

```text
entry evidence：@router.get("/reports")
removed dependency call：require_admin(request)
dependency contract：非管理员触发 PermissionError
```

## high security 准入

第一版将 high security 收紧为：

```text
外部 entry evidence
+
被删除依赖的定义 / 契约 evidence
+
真实 diff 行
```

缺任意一项，不能接受 high security finding。

## 真实模型结果

模型输出：

```text
非管理员 GET /reports
→ before 会被 PermissionError 拒绝
→ after 不再执行 require_admin
→ 未授权访问 / 越权读取
```

finding 引用了：

```text
api.py 路由注册行
auth.py require_admin 的契约定义行
api.py before 中被删除的 require_admin 调用行
```

并给出单一最小建议：

```text
恢复 require_admin(request)
```

## 结论

安全类 AI Code Review 的上下文策略不是“看到安全函数名就报警”，而是：

```text
外部可达性
+
真实 guard 契约
+
变更删除事实
→ 有证据的安全 finding
```

这是 Day 4 最重要的 AI 工程结论。
