#!/usr/bin/env python3
"""从 before/after Python 快照构造证据驱动的代码审查上下文。"""

import ast
from collections import Counter
import difflib
import json
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class FunctionInfo:
    file: str
    module: str
    name: str
    start_line: int
    end_line: int
    source: str


HTTP_ROUTE_OWNERS = {"app", "api", "router", "blueprint"}
HTTP_ROUTE_METHODS = {"get", "post", "put", "patch", "delete", "route"}


def python_files(root):
    return {
        path.relative_to(root).as_posix(): path
        for path in root.rglob("*.py")
        if path.is_file()
    }


def module_name(relative_file):
    path = Path(relative_file)
    parts = list(path.with_suffix("").parts)
    if parts[-1] == "__init__":
        parts.pop()
    return ".".join(parts)


def parse_functions(path, relative_file):
    source = path.read_text(encoding="utf-8")
    tree = ast.parse(source, filename=str(path))
    lines = source.splitlines(keepends=True)
    functions = {}
    for node in tree.body:
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        function_source = "".join(lines[node.lineno - 1:node.end_lineno])
        functions[node.name] = FunctionInfo(
            file=relative_file,
            module=module_name(relative_file),
            name=node.name,
            start_line=node.lineno,
            end_line=node.end_lineno,
            source=function_source,
        )
    return functions


def snapshot_functions(root):
    return {
        relative_file: parse_functions(path, relative_file)
        for relative_file, path in python_files(root).items()
    }


def changed_functions(before_root, after_root):
    before = snapshot_functions(before_root)
    after = snapshot_functions(after_root)
    changed = []
    for relative_file in sorted(set(before) | set(after)):
        before_functions = before.get(relative_file, {})
        after_functions = after.get(relative_file, {})
        for name in sorted(set(before_functions) | set(after_functions)):
            old = before_functions.get(name)
            new = after_functions.get(name)
            old_source = old.source if old else None
            new_source = new.source if new else None
            if old_source == new_source:
                continue
            changed.append((old, new))
    return changed


def changed_line_numbers(old, new):
    """返回函数内真实变化的 before / after 绝对行号。"""
    old_lines = old.source.splitlines() if old else []
    new_lines = new.source.splitlines() if new else []
    matcher = difflib.SequenceMatcher(a=old_lines, b=new_lines)
    before_lines = []
    after_lines = []
    for tag, old_start, old_end, new_start, new_end in matcher.get_opcodes():
        if tag == "equal":
            continue
        if old:
            before_lines.extend(range(old.start_line + old_start, old.start_line + old_end))
        if new:
            after_lines.extend(range(new.start_line + new_start, new.start_line + new_end))
    return before_lines, after_lines


class ConsumerVisitor(ast.NodeVisitor):
    def __init__(self, aliases, source):
        self.aliases = aliases
        self.source_lines = source.splitlines(keepends=True)
        self.function_stack = []
        self.calls = []

    def visit_FunctionDef(self, node):
        self.function_stack.append(node)
        self.generic_visit(node)
        self.function_stack.pop()

    visit_AsyncFunctionDef = visit_FunctionDef

    def visit_Call(self, node):
        if self.function_stack and isinstance(node.func, ast.Name):
            callee = self.aliases.get(node.func.id)
            if callee:
                caller = self.function_stack[-1]
                self.calls.append({
                    "callee": callee,
                    "function": caller.name,
                    "start_line": caller.lineno,
                    "end_line": caller.end_lineno,
                    "call_line": node.lineno,
                    "source": "".join(
                        self.source_lines[caller.lineno - 1:caller.end_lineno]
                    ),
                })
        self.generic_visit(node)


def imports_for_changed_symbols(tree, changed_by_module):
    aliases = {}
    for node in tree.body:
        if not isinstance(node, ast.ImportFrom) or node.level != 0:
            continue
        for imported in node.names:
            key = (node.module, imported.name)
            if key in changed_by_module:
                aliases[imported.asname or imported.name] = key
    return aliases


def find_consumers(after_root, changed_symbols):
    changed_by_module = {
        (item["module"], item["symbol"]): item
        for item in changed_symbols
        if item["after_source"] is not None
    }
    consumers = {id(item): {} for item in changed_symbols}
    for relative_file, path in python_files(after_root).items():
        source = path.read_text(encoding="utf-8")
        tree = ast.parse(source, filename=str(path))
        aliases = imports_for_changed_symbols(tree, changed_by_module)
        visitor = ConsumerVisitor(aliases, source)
        visitor.visit(tree)
        for call in visitor.calls:
            symbol = changed_by_module[call.pop("callee")]
            key = (relative_file, call["function"], call["start_line"])
            existing = consumers[id(symbol)].get(key)
            if existing is None:
                call["file"] = relative_file
                call["call_lines"] = [call.pop("call_line")]
                consumers[id(symbol)][key] = call
            else:
                existing["call_lines"].append(call["call_line"])
    for item in changed_symbols:
        item["consumers"] = list(consumers[id(item)].values())


def is_main_guard(node):
    """识别 if __name__ == "__main__"，作为脚本 / hook 的外部入口证据。"""
    if not isinstance(node, ast.If):
        return False
    test = node.test
    return (
        isinstance(test, ast.Compare)
        and len(test.ops) == 1
        and isinstance(test.ops[0], ast.Eq)
        and isinstance(test.left, ast.Name)
        and test.left.id == "__name__"
        and len(test.comparators) == 1
        and isinstance(test.comparators[0], ast.Constant)
        and test.comparators[0].value == "__main__"
    )


def entry_evidence_for_file(relative_file, path):
    """收集同文件中可由静态语法直接证明的外部入口。"""
    source = path.read_text(encoding="utf-8")
    tree = ast.parse(source, filename=str(path))
    evidence = {}
    functions = {
        node.name: node
        for node in tree.body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
    }

    for name, function in functions.items():
        for decorator in function.decorator_list:
            if not (
                isinstance(decorator, ast.Call)
                and isinstance(decorator.func, ast.Attribute)
                and decorator.func.attr in HTTP_ROUTE_METHODS
                and isinstance(decorator.func.value, ast.Name)
                and decorator.func.value.id in HTTP_ROUTE_OWNERS
            ):
                continue
            decorator_source = ast.get_source_segment(source, decorator) or "route decorator"
            evidence.setdefault(name, []).append({
                "kind": "http_route",
                "file": relative_file,
                "line": decorator.lineno,
                "reason": f"@{decorator_source} 注册该函数为 HTTP 入口",
            })

    for node in tree.body:
        if not is_main_guard(node):
            continue
        for nested in ast.walk(node):
            if not (
                isinstance(nested, ast.Call)
                and isinstance(nested.func, ast.Name)
                and nested.func.id in functions
            ):
                continue
            evidence.setdefault(nested.func.id, []).append({
                "kind": "script_entry",
                "file": relative_file,
                "line": nested.lineno,
                "reason": "if __name__ == '__main__' 直接调用该函数",
            })
    return evidence


def find_entry_evidence(after_root, changed_symbols):
    evidence_by_function = {}
    for relative_file, path in python_files(after_root).items():
        for name, entries in entry_evidence_for_file(relative_file, path).items():
            evidence_by_function[(relative_file, name)] = entries
    for item in changed_symbols:
        item["entry_evidence"] = evidence_by_function.get(
            (item["file"], item["symbol"]), []
        )
        item["reviewable"] = bool(item["consumers"] or item["entry_evidence"])


def direct_call_counts(source):
    """返回函数源码中直接 Name(...) 调用的计数，不分析属性调用或动态调用。"""
    tree = ast.parse(source)
    return Counter(
        node.func.id
        for node in ast.walk(tree)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
    )


def imported_functions(path):
    """解析 from module import symbol 的本地别名，作为可解析依赖的最小范围。"""
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    imports = {}
    for node in tree.body:
        if not isinstance(node, ast.ImportFrom) or node.level != 0 or not node.module:
            continue
        for imported in node.names:
            imports[imported.asname or imported.name] = (node.module, imported.name)
    return imports


def function_from_module(functions, module, name):
    """在快照函数索引中定位简单模块名对应的顶层函数定义。"""
    relative_file = module.replace(".", "/") + ".py"
    return functions.get(relative_file, {}).get(name)


def find_removed_dependency_evidence(before_root, changed_symbols):
    """为变更函数补充被删除的直接 import 调用及其 before 定义。"""
    before_root = Path(before_root)
    functions = snapshot_functions(before_root)
    files = python_files(before_root)
    for item in changed_symbols:
        item["removed_dependency_evidence"] = []
        if not item["before_source"] or not item["after_source"]:
            continue
        import_path = files.get(item["file"])
        if import_path is None:
            continue
        imports = imported_functions(import_path)
        before_calls = direct_call_counts(item["before_source"])
        after_calls = direct_call_counts(item["after_source"])
        for local_name, count in before_calls.items():
            if count <= after_calls[local_name] or local_name not in imports:
                continue
            module, original_name = imports[local_name]
            definition = function_from_module(functions, module, original_name)
            if definition is None:
                continue
            before_tree = ast.parse(item["before_source"])
            call_lines = [
                item["before_start_line"] + node.lineno - 1
                for node in ast.walk(before_tree)
                if isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
                and node.func.id == local_name
            ]
            item["removed_dependency_evidence"].append({
                "call_name": local_name,
                "call_file": item["file"],
                "call_lines": call_lines,
                "definition_file": definition.file,
                "definition_symbol": definition.name,
                "definition_start_line": definition.start_line,
                "definition_end_line": definition.end_line,
                "definition_source": definition.source,
            })


def build_review_context(before_root, after_root):
    before_root = Path(before_root)
    after_root = Path(after_root)
    if not before_root.is_dir() or not after_root.is_dir():
        raise ValueError("before 和 after 必须都是目录")
    symbols = []
    for old, new in changed_functions(before_root, after_root):
        current = new or old
        before_changed_lines, after_changed_lines = changed_line_numbers(old, new)
        symbols.append({
            "file": current.file,
            "module": current.module,
            "symbol": current.name,
            "before_source": old.source if old else None,
            "after_source": new.source if new else None,
            "before_start_line": old.start_line if old else None,
            "before_end_line": old.end_line if old else None,
            "before_changed_lines": before_changed_lines,
            "after_start_line": new.start_line if new else None,
            "after_end_line": new.end_line if new else None,
            "after_changed_lines": after_changed_lines,
        })
    find_consumers(after_root, symbols)
    find_entry_evidence(after_root, symbols)
    find_removed_dependency_evidence(before_root, symbols)
    return {"changed_symbols": symbols}


def unified_diff(before_root, after_root):
    before_root = Path(before_root)
    after_root = Path(after_root)
    before_files = python_files(before_root)
    after_files = python_files(after_root)
    chunks = []
    for relative_file in sorted(set(before_files) | set(after_files)):
        before_lines = (
            before_files[relative_file].read_text(encoding="utf-8").splitlines(keepends=True)
            if relative_file in before_files else []
        )
        after_lines = (
            after_files[relative_file].read_text(encoding="utf-8").splitlines(keepends=True)
            if relative_file in after_files else []
        )
        chunks.extend(difflib.unified_diff(
            before_lines, after_lines,
            fromfile=f"before/{relative_file}",
            tofile=f"after/{relative_file}",
        ))
    return "".join(chunks)


def context_as_json(before_root, after_root):
    context = build_review_context(before_root, after_root)
    context["diff"] = unified_diff(before_root, after_root)
    return json.dumps(context, ensure_ascii=False, indent=2)
