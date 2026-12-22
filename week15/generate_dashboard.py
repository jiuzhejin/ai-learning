#!/usr/bin/env python3
"""从 mini-agent JSONL 观测生成一个离线 HTML 报告。"""

import argparse
import html
import json
from collections import Counter
from pathlib import Path


def load_events(path):
    events = []
    with path.open("r", encoding="utf-8") as stream:
        for line_no, line in enumerate(stream, 1):
            if not line.strip():
                continue
            try:
                events.append(json.loads(line))
            except json.JSONDecodeError as exc:
                raise ValueError(f"{path} 第 {line_no} 行不是合法 JSON：{exc}") from exc
    return events


def input_files(source):
    source = Path(source)
    if source.is_file():
        return [source]
    if source.is_dir():
        return sorted(source.glob("session_*.jsonl"))
    raise FileNotFoundError(f"输入路径不存在：{source}")


def number(value, default=0):
    return value if isinstance(value, (int, float)) and not isinstance(value, bool) else default


def money(value):
    return "unknown" if value is None else f"${value:.6f}"


def aggregate(path):
    events = load_events(path)
    model_events = [event for event in events if event.get("event") == "model_call"]
    tool_events = [event for event in events if event.get("event") == "tool_call"]
    summary = next(
        (event for event in reversed(events) if event.get("event") == "session_summary"),
        {},
    )
    known_cost = sum(
        number(event.get("estimated_cost"))
        for event in model_events
        if isinstance(event.get("estimated_cost"), (int, float))
    )
    cache_hit = sum(number(event.get("cache_hit_tokens")) for event in model_events)
    cache_miss = sum(number(event.get("cache_miss_tokens")) for event in model_events)
    return {
        "file": path.name,
        "session_id": summary.get("session_id") or next(
            (event.get("session_id") for event in events if event.get("session_id")),
            path.stem,
        ),
        "status": summary.get("status", "incomplete"),
        "turns": summary.get("turns", "unknown"),
        "attempted_turns": summary.get("attempted_turns", "unknown"),
        "model_calls": summary.get("model_calls", len(model_events)),
        "failed_model_calls": summary.get("failed_model_calls", 0),
        "tool_calls": summary.get("tool_calls", len(tool_events)),
        "known_cost": summary.get("known_cost", known_cost),
        "unknown_cost_calls": summary.get("unknown_cost_calls", 0),
        "billing_status": summary.get("billing_status", "unknown"),
        "cache_hit_tokens": cache_hit,
        "cache_miss_tokens": cache_miss,
        "latency_ms": summary.get("latency_ms", "unknown"),
        "models": Counter(event.get("model", "unknown") for event in model_events),
        "routes": Counter(event.get("route_source", "unknown") for event in model_events),
        "events": Counter(event.get("event", "unknown") for event in events),
    }


def esc(value):
    return html.escape(str(value), quote=True)


def table_rows(items):
    return "\n".join(
        "<tr>" + "".join(f"<td>{esc(value)}</td>" for value in row) + "</tr>"
        for row in items
    )


def breakdown(counter):
    if not counter:
        return "<span class=muted>暂无</span>"
    return "<br>".join(f"{esc(key)}: {value}" for key, value in sorted(counter.items()))


def build_html(reports, source):
    totals = {
        "sessions": len(reports),
        "turns": sum(number(item["turns"]) for item in reports),
        "model_calls": sum(number(item["model_calls"]) for item in reports),
        "tool_calls": sum(number(item["tool_calls"]) for item in reports),
        "known_cost": sum(number(item["known_cost"]) for item in reports),
        "unknown_cost_calls": sum(number(item["unknown_cost_calls"]) for item in reports),
        "cache_hit_tokens": sum(item["cache_hit_tokens"] for item in reports),
    }
    cards = [
        ("Sessions", totals["sessions"]),
        ("Completed turns", totals["turns"]),
        ("Model calls", totals["model_calls"]),
        ("Tool calls", totals["tool_calls"]),
        ("Known cost", money(totals["known_cost"])),
        ("Unknown-cost calls", totals["unknown_cost_calls"]),
        ("Cache hit tokens", totals["cache_hit_tokens"]),
    ]
    card_html = "\n".join(
        f'<div class="card"><div class="label">{esc(label)}</div><div class="value">{esc(value)}</div></div>'
        for label, value in cards
    )
    rows = table_rows(
        (
            item["session_id"],
            item["status"],
            item["turns"],
            item["attempted_turns"],
            item["model_calls"],
            item["failed_model_calls"],
            item["tool_calls"],
            money(item["known_cost"]),
            item["unknown_cost_calls"],
            item["cache_hit_tokens"],
            item["billing_status"],
            breakdown(item["models"]),
            breakdown(item["routes"]),
        )
        for item in reports
    )
    event_counts = Counter()
    model_counts = Counter()
    route_counts = Counter()
    for item in reports:
        event_counts.update(item["events"])
        model_counts.update(item["models"])
        route_counts.update(item["routes"])
    return f'''<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>mini-agent observability dashboard</title>
<style>
body {{ margin: 0; background: #f4f6fa; color: #1f2937; font: 14px -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif; }}
main {{ max-width: 1500px; margin: 0 auto; padding: 28px; }}
h1 {{ margin: 0 0 6px; font-size: 25px; }}
h2 {{ margin: 28px 0 12px; font-size: 18px; }}
.muted, .subtitle {{ color: #6b7280; }}
.cards {{ display: grid; grid-template-columns: repeat(auto-fit,minmax(145px,1fr)); gap: 12px; margin-top: 22px; }}
.card, .panel {{ background: white; border: 1px solid #e5e7eb; border-radius: 10px; box-shadow: 0 2px 7px #1118270d; }}
.card {{ padding: 16px; }}
.label {{ color: #6b7280; font-size: 12px; }}
.value {{ margin-top: 8px; font-size: 23px; font-weight: 650; }}
.grid {{ display: grid; grid-template-columns: repeat(auto-fit,minmax(250px,1fr)); gap: 14px; }}
.panel {{ padding: 16px; }}
.panel h3 {{ margin: 0 0 12px; font-size: 15px; }}
table {{ width: 100%; border-collapse: collapse; background: white; font-size: 12px; }}
th, td {{ border-bottom: 1px solid #edf0f4; padding: 9px 8px; text-align: left; vertical-align: top; white-space: nowrap; }}
th {{ background: #f8fafc; color: #4b5563; position: sticky; top: 0; }}
.table-wrap {{ overflow: auto; border: 1px solid #e5e7eb; border-radius: 10px; }}
code {{ color: #374151; }}
</style></head><body><main>
<h1>mini-agent observability dashboard</h1>
<div class="subtitle">离线报告 · 输入源：{esc(Path(source).name)} · 生成时间由命令执行时确定</div>
<section class="cards">{card_html}</section>
<h2>Aggregate breakdown</h2>
<section class="grid">
<div class="panel"><h3>Models</h3>{breakdown(model_counts)}</div>
<div class="panel"><h3>Route sources</h3>{breakdown(route_counts)}</div>
<div class="panel"><h3>Event types</h3>{breakdown(event_counts)}</div>
</section>
<h2>Session details</h2>
<div class="table-wrap"><table><thead><tr>
<th>session</th><th>status</th><th>turns</th><th>attempted</th><th>model calls</th><th>failed model</th><th>tool calls</th><th>known cost</th><th>unknown cost</th><th>cache hit</th><th>billing</th><th>models</th><th>routes</th>
</tr></thead><tbody>{rows or '<tr><td colspan="13" class="muted">没有找到 session_*.jsonl</td></tr>'}</tbody></table></div>
<p class="subtitle">本页面只展示聚合观测字段，不展示命令、文件内容或模型响应。</p>
</main></body></html>'''


def main():
    parser = argparse.ArgumentParser(description="从 mini-agent JSONL 生成离线 HTML 面板")
    parser.add_argument("source", help="session JSONL 文件或 runs 目录")
    parser.add_argument("-o", "--output", help="输出 HTML 路径，默认写到 week15/dashboard.html")
    args = parser.parse_args()
    source = Path(args.source)
    output = Path(args.output) if args.output else Path(__file__).with_name("dashboard.html")
    try:
        reports = [aggregate(path) for path in input_files(source)]
        output.write_text(build_html(reports, source), encoding="utf-8")
    except (OSError, ValueError, FileNotFoundError) as exc:
        parser.error(str(exc))
    print(f"已生成：{output}")
    print(f"sessions={len(reports)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
