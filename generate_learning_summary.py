#!/usr/bin/env python3
"""Build a compact, searchable HTML index for the learning notes.

The page intentionally contains summaries and outlines, not a copy of every
markdown file. Source links remain relative so the generated page works when
opened directly from Finder or a browser.
"""

from __future__ import annotations

import html
import json
import re
from pathlib import Path

from markdown_it import MarkdownIt


ROOT = Path(__file__).resolve().parent
OUTPUT = ROOT / "learning_summary.html"
WEEK_RE = re.compile(r"^week(\d+)$", re.IGNORECASE)
MARKDOWN = MarkdownIt("commonmark", {"html": True, "breaks": True}).enable(
    ["table", "strikethrough"]
)


def clean_inline(text: str) -> str:
    text = re.sub(r"!\[([^]]*)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"\[([^]]+)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"[`*_>#]", "", text)
    return re.sub(r"\s+", " ", text).strip()


def title_for(path: Path, lines: list[str]) -> str:
    for line in lines[:30]:
        if line.startswith("# "):
            return clean_inline(line[2:])
    stem = path.stem.replace("_", " ").replace("-", " ")
    return stem.title()


def extract(path: Path) -> dict:
    text = path.read_text(encoding="utf-8", errors="replace")
    lines = text.splitlines()
    headings = [clean_inline(line.lstrip("#").strip()) for line in lines if re.match(r"^#{2,4}\s+", line)]
    paragraphs: list[str] = []
    current: list[str] = []
    for line in lines:
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or stripped.startswith("```"):
            if current:
                paragraphs.append(clean_inline(" ".join(current)))
                current = []
            continue
        if stripped.startswith(">"):
            stripped = stripped.lstrip("> ")
        if stripped.startswith("-") or stripped.startswith("*") or re.match(r"^\d+[.)]\s", stripped):
            stripped = re.sub(r"^(?:[-*]|\d+[.)])\s+", "", stripped)
        if stripped and not stripped.startswith("|"):
            current.append(stripped)
    if current:
        paragraphs.append(clean_inline(" ".join(current)))
    summary = next((p for p in paragraphs if len(p) >= 24), "暂无摘要")
    summary = summary[:260] + ("…" if len(summary) > 260 else "")
    # Keep the outline useful without reproducing the document.
    outline = []
    for heading in headings:
        if heading and heading not in outline:
            outline.append(heading)
        if len(outline) == 4:
            break
    kind = "日记"
    lower = path.name.lower()
    if "weekend" in lower or "weekly" in lower or "summary" in lower:
        kind = "周总结"
    elif "readme" in lower:
        kind = "计划说明"
    elif not re.search(r"day\d", lower):
        kind = "专题"
    return {
        "title": title_for(path, lines),
        "summary": summary,
        "outline": outline,
        "kind": kind,
        "source": path.relative_to(ROOT).as_posix(),
        "source_html": MARKDOWN.render(text),
        # Search data stays compact; the page is an index, not a hidden copy of
        # every source document.
        "search": clean_inline(" ".join([title_for(path, lines), summary, *outline, *headings[:8]])[:1400]).lower(),
    }


def discover() -> tuple[list[dict], list[dict]]:
    weeks = []
    overviews = []
    for directory in ROOT.iterdir():
        match = WEEK_RE.match(directory.name) if directory.is_dir() else None
        if not match:
            continue
        entries = []
        for path in sorted(directory.glob("*.md")):
            # README is useful as context, while raw datasets and demo HTML are
            # deliberately excluded from the learning-log index. The
            # *_xiaohongshu files are social-media rewrites of the same notes,
            # so indexing them would make the timeline look artificially large.
            if path.name.endswith("_xiaohongshu.md"):
                continue
            entries.append(extract(path))
        if entries:
            weeks.append({"number": int(match.group(1)), "entries": entries})
    # Week 14 currently has a root-level note rather than a week14 directory.
    root_week14 = ROOT / "week14_prompt_tuning_notes.md"
    if root_week14.exists():
        weeks.append({"number": 14, "entries": [extract(root_week14)]})
    for path in sorted(ROOT.glob("week[0-9]*-[0-9]*_summary.md")):
        overviews.append(extract(path))
    return sorted(weeks, key=lambda item: item["number"]), overviews


def render(weeks: list[dict], overviews: list[dict]) -> str:
    total_files = sum(len(w["entries"]) for w in weeks)
    total_weeks = len(weeks)
    week_cards = []
    overview_cards = []
    source_docs = {}
    for item in overviews:
        source_docs[item["source"]] = item["source_html"]
        outline = "".join(f"<li>{html.escape(x)}</li>" for x in item["outline"])
        overview_cards.append(
            f'''<article class="note overview-card" data-search="{html.escape(item["search"], quote=True)}">
              <div class="note-head"><span class="kind">阶段总览</span><a href="#reader" class="open-source" data-source="{html.escape(item["source"], quote=True)}">打开原文 ↗</a></div>
              <h3>{html.escape(item["title"])}</h3><p>{html.escape(item["summary"])}</p>
              {f'<ul class="outline">{outline}</ul>' if outline else ''}
            </article>'''
        )
    for week in weeks:
        entries = []
        for item in week["entries"]:
            source_docs[item["source"]] = item["source_html"]
            outline = "".join(f"<li>{html.escape(x)}</li>" for x in item["outline"])
            entries.append(
                f'''<article class="note" data-search="{html.escape(item["search"], quote=True)}">
                  <div class="note-head"><span class="kind">{html.escape(item["kind"])}</span>
                    <a href="#reader" class="open-source" data-source="{html.escape(item["source"], quote=True)}">打开原文 ↗</a></div>
                  <h3>{html.escape(item["title"])}</h3>
                  <p>{html.escape(item["summary"])}</p>
                  {f'<ul class="outline">{outline}</ul>' if outline else ''}
                </article>'''
            )
        week_cards.append(
            f'''<section class="week" data-search="week {week["number"]} {' '.join(e["search"] for e in week["entries"])}">
              <div class="week-title"><div><span class="eyebrow">WEEK {week["number"]:02d}</span>
                <h2>第 {week["number"]} 周</h2></div><span class="count">{len(week["entries"])} 份笔记</span></div>
              <div class="notes">{"".join(entries)}</div>
            </section>'''
        )
    generated = __import__("datetime").datetime.now().strftime("%Y-%m-%d %H:%M")
    source_docs_json = json.dumps(source_docs, ensure_ascii=False).replace("</", "<\\/")
    overview_section = f'''<section class="overview"><div class="week-title"><div><span class="eyebrow">ROADMAP</span><h2>阶段总览</h2></div><span class="count">{len(overviews)} 份跨周总结</span></div><div class="notes">{"".join(overview_cards)}</div></section>''' if overview_cards else ""
    return f'''<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>AI 学习日志 · 周汇总</title>
<style>
:root {{ --bg:#f4f6fa; --ink:#172033; --muted:#6b7280; --line:#e5e7eb; --card:#fff; --accent:#2563eb; --soft:#eff6ff; }}
* {{ box-sizing:border-box }} body {{ margin:0; background:var(--bg); color:var(--ink); font:14px/1.65 -apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC",sans-serif }}
main {{ max-width:1380px; margin:0 auto; padding:34px 24px 64px }} header {{ display:flex; align-items:flex-end; justify-content:space-between; gap:24px; margin-bottom:24px }}
h1 {{ margin:0 0 6px; font-size:30px; letter-spacing:-.03em }} .subtitle {{ color:var(--muted); margin:0 }}
.stamp {{ color:var(--muted); font-size:12px; white-space:nowrap }} .stats {{ display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); gap:12px; margin-bottom:22px }}
.stat,.week,.note {{ background:var(--card); border:1px solid var(--line); border-radius:12px; box-shadow:0 5px 18px #1118270a }} .stat {{ padding:15px 17px }} .stat b {{ display:block; font-size:24px; line-height:1.2 }} .stat span {{ color:var(--muted); font-size:12px }}
.toolbar {{ display:flex; gap:12px; align-items:center; margin-bottom:22px }} input {{ width:min(520px,100%); border:1px solid var(--line); border-radius:9px; padding:11px 13px; font:inherit; background:white; outline:none }} input:focus {{ border-color:var(--accent); box-shadow:0 0 0 3px #2563eb22 }}
.hint {{ color:var(--muted); font-size:12px }} .week {{ padding:20px; margin-bottom:16px }} .week-title {{ display:flex; justify-content:space-between; align-items:center; margin-bottom:15px }} .eyebrow,.kind {{ color:var(--accent); font-size:11px; font-weight:700; letter-spacing:.1em }}
h2 {{ margin:1px 0 0; font-size:21px }} .count {{ color:var(--muted); font-size:12px }} .notes {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(285px,1fr)); gap:12px }} .note {{ padding:16px; box-shadow:none }} .note-head {{ display:flex; justify-content:space-between; align-items:center; gap:8px }} .note-head a {{ color:var(--accent); text-decoration:none; font-size:12px }} h3 {{ font-size:16px; line-height:1.4; margin:9px 0 8px }} .note p {{ margin:0; color:#4b5563 }} .outline {{ margin:12px 0 0; padding:10px 0 0 18px; border-top:1px solid #eef0f3; color:#6b7280; font-size:12px }} .outline li {{ margin:2px 0 }}
.empty {{ display:none; color:var(--muted); text-align:center; padding:28px }} footer {{ color:var(--muted); font-size:12px; margin-top:28px }}
.reader {{ display:none; position:fixed; inset:0; z-index:10; background:#0008; padding:4vh 5vw; overscroll-behavior:contain; }}
.reader.open {{ display:block }} body.reader-open {{ overflow:hidden }} .reader-panel {{ height:92vh; max-width:980px; margin:auto; overflow:auto; overscroll-behavior:contain; background:white; border-radius:14px; padding:34px 44px 54px; box-shadow:0 20px 70px #0005; }}
.reader-toolbar {{ position:sticky; top:-34px; display:flex; justify-content:space-between; align-items:center; margin:-34px -44px 28px; padding:13px 18px; background:#fffffff2; border-bottom:1px solid var(--line); backdrop-filter:blur(8px); }}
.reader-title {{ color:var(--muted); font-size:12px; overflow:hidden; text-overflow:ellipsis; white-space:nowrap }} .reader-close {{ border:0; border-radius:7px; padding:6px 11px; background:var(--soft); color:var(--accent); cursor:pointer; font:inherit }}
.reader-content {{ color:#263247; font-size:15px }} .reader-content h1,.reader-content h2,.reader-content h3 {{ color:var(--ink); line-height:1.35; margin:1.5em 0 .55em }} .reader-content h1 {{ font-size:29px }} .reader-content h2 {{ font-size:23px }} .reader-content h3 {{ font-size:18px }}
.reader-content table {{ border-collapse:collapse; width:100%; margin:16px 0; display:block; overflow:auto }} .reader-content th,.reader-content td {{ border:1px solid var(--line); padding:7px 10px; text-align:left; vertical-align:top }} .reader-content th {{ background:var(--soft) }} .reader-content pre {{ overflow:auto; padding:14px; border-radius:8px; background:#172033; color:#e5e7eb }} .reader-content code {{ font-family:ui-monospace,SFMono-Regular,Menlo,monospace }} .reader-content :not(pre)>code {{ background:#f1f5f9; padding:2px 5px; border-radius:4px }} .reader-content blockquote {{ border-left:4px solid #bfdbfe; margin-left:0; padding-left:16px; color:var(--muted) }}
@media (max-width:700px) {{ main {{ padding:24px 14px 48px }} header {{ display:block }} .stamp {{ display:block; margin-top:8px }} .stats {{ grid-template-columns:1fr 1fr }} .toolbar {{ display:block }} .hint {{ display:block; margin-top:7px }} }}
</style></head><body><main>
<header><div><h1>AI 学习日志 · 周汇总</h1><p class="subtitle">按周浏览学习轨迹，按需打开单篇原文；页面只保留摘要和提纲。</p></div><div class="stamp">生成于 {generated}</div></header>
<div class="stats"><div class="stat"><b>{total_weeks}</b><span>周学习记录</span></div><div class="stat"><b>{total_files}</b><span>篇可索引笔记</span></div><div class="stat"><b>搜索</b><span>标题、摘要、提纲和正文片段</span></div></div>
<div class="toolbar"><input id="search" type="search" placeholder="搜索：Ship、RAG、状态机、Oncall…" autocomplete="off"><span class="hint" id="result">显示全部周记录</span></div>
<div id="weeks">{overview_section}{"".join(week_cards)}</div><div class="empty" id="empty">没有匹配的笔记，换个关键词试试。</div>
<div class="reader" id="reader" aria-hidden="true"><div class="reader-panel" role="dialog" aria-modal="true" aria-label="Markdown 原文预览"><div class="reader-toolbar"><span class="reader-title" id="reader-title"></span><button class="reader-close" id="reader-close" type="button">关闭</button></div><article class="reader-content" id="reader-content"></article></div></div>
<footer>这是由 <code>generate_learning_summary.py</code> 生成的本地索引，不替代原始笔记。新增或修改笔记后重新运行生成器即可刷新。</footer>
</main><script>
const input=document.querySelector('#search'), sections=[...document.querySelectorAll('.week,.overview')], empty=document.querySelector('#empty'), result=document.querySelector('#result');
function filter() {{ const q=input.value.trim().toLowerCase(); let weeks=0, notes=0; sections.forEach(s=>{{ const match=!q||s.dataset.search.includes(q); s.style.display=match?'block':'none'; if(match){{weeks++;notes+=s.querySelectorAll('.note').length;}} }}); empty.style.display=weeks?'none':'block'; result.textContent=q?`找到 ${{weeks}} 周 / ${{notes}} 篇笔记`:'显示全部周记录'; }}
input.addEventListener('input',filter);
const sourceDocs={source_docs_json}, reader=document.querySelector('#reader'), readerPanel=document.querySelector('.reader-panel'), readerTitle=document.querySelector('#reader-title'), readerContent=document.querySelector('#reader-content');
function closeReader() {{ reader.classList.remove('open'); document.body.classList.remove('reader-open'); reader.setAttribute('aria-hidden','true'); location.hash=''; }}
document.querySelectorAll('.open-source').forEach(link=>link.addEventListener('click',event=>{{ event.preventDefault(); const path=link.dataset.source; readerTitle.textContent=path; readerContent.innerHTML=sourceDocs[path]||'<p>找不到这篇原文。</p>'; readerPanel.scrollTop=0; reader.classList.add('open'); document.body.classList.add('reader-open'); reader.setAttribute('aria-hidden','false'); }}));
document.querySelector('#reader-close').addEventListener('click',closeReader); reader.addEventListener('click',event=>{{ if(event.target===reader) closeReader(); }}); document.addEventListener('keydown',event=>{{ if(event.key==='Escape') closeReader(); }});
</script></body></html>'''


def main() -> None:
    weeks, overviews = discover()
    OUTPUT.write_text(render(weeks, overviews), encoding="utf-8")
    print(f"wrote {OUTPUT} ({OUTPUT.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
