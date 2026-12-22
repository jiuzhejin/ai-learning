#!/usr/bin/env python3
# 探针0：证明"function_call 往返"能用标准库跑通（骨架的心跳）
# 只用 stdlib：urllib + json。证明 agent 决策确实在云端 LLM，本地只负责执行+回传。
import os, json, urllib.request

KEY = os.environ.get("DEEPSEEK_API_KEY") or os.environ.get("LLM_API_KEY", "")
BASE = os.environ.get("DEEPSEEK_BASE_URL", "https://api.deepseek.com").rstrip("/")

def call(messages, tools):
    body = json.dumps({"model": "deepseek-chat", "messages": messages, "tools": tools}).encode()
    req = urllib.request.Request(BASE + "/chat/completions", data=body,
        headers={"Authorization": "Bearer " + KEY, "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)

tools = [{"type": "function", "function": {
    "name": "read_file",
    "description": "读取一个本地文件的内容",
    "parameters": {"type": "object", "properties": {"path": {"type": "string"}}, "required": ["path"]},
}}]

msgs = [{"role": "user", "content": "帮我读一下 /tmp/hello.txt 里写了什么"}]
resp = call(msgs, tools)
choice = resp["choices"][0]["message"]
print("=== 模型第一轮回复 ===")
print("content:", repr(choice.get("content")))
print("tool_calls:", json.dumps(choice.get("tool_calls"), ensure_ascii=False, indent=2))
