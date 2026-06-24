#!/usr/bin/env bash
#
# 把 week4 的必要文件同步到独立项目目录（默认 ~/etf-agent）
#
# 用法：
#   ./sync_to_agent.sh            # 同步到 ~/etf-agent
#   ./sync_to_agent.sh /目标/路径  # 同步到指定目录
#   ./sync_to_agent.sh --dry-run  # 只打印将要复制的文件，不实际复制
#
# 设计原则：白名单。只复制下面 FILES 里明确列出的文件。
#   - 不带 log/、cache/、__pycache__/、.venv/（运行时产物，缓存统一在 cache/）
#   - 不带 .env（含真实 API key，目标的 .env 由你手动维护）
#   - 不带 weekly_notes*.md、day1_architecture.md 等学习笔记
#   - 目标已有的 .env / .venv / cache 不会被动到，可放心反复执行

set -euo pipefail

# 需要同步的文件（相对 week4 目录）
FILES=(
  main.py
  etf_resolver.py
  etf_data.py
  etf_analyzer.py
  watchlist.py
  batch.py
  ui.py
  feeder.py
  test_etf.py
  README.md
  .gitignore
  .env.example
)

SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

DRY_RUN=0
DEST="$HOME/etf-agent"
for arg in "$@"; do
  if [[ "$arg" == "--dry-run" ]]; then
    DRY_RUN=1
  else
    DEST="$arg"
  fi
done

echo "源:   $SRC"
echo "目标: $DEST"
[[ $DRY_RUN -eq 1 ]] && echo "(dry-run，不实际复制)"
echo

if [[ $DRY_RUN -eq 0 ]]; then
  mkdir -p "$DEST"
fi

copied=0
missing=0
for f in "${FILES[@]}"; do
  if [[ ! -f "$SRC/$f" ]]; then
    echo "  ! 缺失，跳过: $f"
    missing=$((missing + 1))
    continue
  fi
  if [[ $DRY_RUN -eq 1 ]]; then
    echo "  → $f"
  else
    cp "$SRC/$f" "$DEST/$f"
    echo "  ✓ $f"
  fi
  copied=$((copied + 1))
done

echo
echo "完成：$copied 个文件$([[ $missing -gt 0 ]] && echo "，$missing 个缺失")"

if [[ $DRY_RUN -eq 0 && ! -f "$DEST/.env" ]]; then
  echo
  echo "提示：目标缺少 .env，首次部署请执行："
  echo "  cp $DEST/.env.example $DEST/.env   # 然后填入真实 key"
fi
