#!/bin/bash
# Day1 穿插: 用 curl 观察 SSE streaming 输出

curl https://api.ofox.io/anthropic/v1/messages \
  -N \
  -H "x-api-key: sk-of-hkMVQyFAnhLReadYGfHPuBnIaJwYNFUitdOkUdSUiAYTdiXtXWmjRfBjGiQldvwY" \
  -H "anthropic-version: 2023-06-01" \
  -H "content-type: application/json" \
  -d '{
    "model": "claude-sonnet-4-6-20250627",
    "max_tokens": 256,
    "stream": true,
    "messages": [{"role": "user", "content": "Count from 1 to 10 slowly"}]
  }'
