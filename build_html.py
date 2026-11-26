# -*- coding: utf-8 -*-
"""Markdown -> 单文件 HTML（light 主题，条目可点击跳转）。仅支持本项目日报所用的 md 子集。"""
import re
import sys
import html
from pathlib import Path

SRC = Path(sys.argv[1])
DST = Path(sys.argv[2])
text = SRC.read_text(encoding="utf-8")

def inline(s: str) -> str:
    s = html.escape(s, quote=False)
    s = re.sub(r"\[([^\]]+)\]\((https?://[^)\s]+)\)",
               r'<a href="\2" target="_blank" rel="noopener">\1</a>', s)
    s = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", s)
    s = re.sub(r"`([^`]+)`", r"<code>\1</code>", s)
    return s

lines = text.split("\n")
out = []
i = 0
title = "热点日报"
body_started = False
toc = []

def slug(t):
    return "s" + str(abs(hash(t)) % 99991)

while i < len(lines):
    ln = lines[i].rstrip()
    if not ln.strip():
        i += 1
        continue
    if ln.startswith("# "):
        title = ln[2:].strip()
        out.append(f'<h1>{inline(title)}</h1>')
        i += 1
        continue
    if ln.startswith("## "):
        t = ln[3:].strip()
        sid = slug(t)
        toc.append((sid, t))
        out.append(f'<h2 id="{sid}">{inline(t)}</h2>')
        i += 1
        continue
    if ln.startswith("---"):
        out.append('<hr>')
        i += 1
        continue
    if ln.startswith("|"):
        rows = []
        while i < len(lines) and lines[i].startswith("|"):
            rows.append([c.strip() for c in lines[i].strip().strip("|").split("|")])
            i += 1
        head = rows[0]
        data = [r for r in rows[1:] if not re.match(r"^[-: ]+$", "".join(r))]
        tbl = ['<div class="tw"><table><thead><tr>']
        tbl += [f"<th>{inline(c)}</th>" for c in head]
        tbl.append("</tr></thead><tbody>")
        for r in data:
            tbl.append("<tr>" + "".join(f"<td>{inline(c)}</td>" for c in r) + "</tr>")
        tbl.append("</tbody></table></div>")
        out.append("".join(tbl))
        continue
    if ln.startswith("- "):
        items = []
        while i < len(lines) and lines[i].startswith("- "):
            items.append(lines[i][2:].strip())
            i += 1
        out.append("<ul>" + "".join(f"<li>{inline(x)}</li>" for x in items) + "</ul>")
        continue
    # 段落 / 条目块
    buf = [ln]
    i += 1
    while i < len(lines) and lines[i].strip() and not re.match(r"^(#{1,2} |---|\||- )", lines[i]):
        buf.append(lines[i].rstrip())
        i += 1
    chunk = buf
    first = chunk[0]
    if first.startswith("**") and first.rstrip().endswith("**") and len(chunk) > 1:
        out.append('<div class="item">')
        out.append(f'<p class="t">{inline(first)}</p>')
        for c in chunk[1:]:
            if re.match(r"^\[原文\]", c) or c.startswith("["):
                out.append(f'<p class="src">{inline(c)}</p>')
            elif c.startswith("**") and c.rstrip().endswith("**"):
                out.append(f'<p class="t2">{inline(c)}</p>')
            else:
                out.append(f"<p>{inline(c)}</p>")
        out.append("</div>")
    else:
        para = "<br>".join(inline(c) for c in chunk)
        cls = "note" if first.startswith("数据") or first.startswith("说明") or first.startswith("备注") else ""
        out.append(f'<p class="{cls}">{para}</p>')

nav = "".join(f'<a href="#{sid}">{html.escape(t)}</a>' for sid, t in toc)
doc = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(title)}</title>
<style>
  :root {{
    --bg:#f6f7f9; --card:#ffffff; --ink:#1a1d21; --sub:#5b6470;
    --line:#e3e6ea; --accent:#b3261e; --accent2:#0b6b62;
  }}
  * {{ box-sizing:border-box; }}
  body {{
    margin:0; background:var(--bg); color:var(--ink);
    font-family:-apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC","Microsoft YaHei",sans-serif;
    font-size:16px; line-height:1.75; -webkit-font-smoothing:antialiased;
  }}
  .wrap {{ max-width:820px; margin:0 auto; padding:28px 20px 72px; }}
  h1 {{ font-size:27px; line-height:1.35; margin:6px 0 10px; letter-spacing:-.2px; }}
  h1::after {{ content:""; display:block; width:56px; height:3px; background:var(--accent);
    margin-top:14px; border-radius:2px; }}
  h2 {{ font-size:19px; margin:38px 0 14px; padding-left:11px; border-left:4px solid var(--accent);
    line-height:1.4; }}
  p {{ margin:9px 0; }}
  a {{ color:#0b57d0; text-decoration:none; border-bottom:1px solid rgba(11,87,208,.28); }}
  a:hover {{ border-bottom-color:#0b57d0; }}
  ul {{ margin:10px 0 10px; padding-left:20px; }}
  li {{ margin:6px 0; }}
  hr {{ border:0; border-top:1px solid var(--line); margin:26px 0; }}
  code {{ background:#eef1f4; padding:1px 5px; border-radius:4px; font-size:14px;
    font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace; }}
  .tw {{ overflow-x:auto; background:var(--card); border:1px solid var(--line); border-radius:10px; }}
  table {{ border-collapse:collapse; width:100%; font-size:15px; }}
  th, td {{ text-align:left; padding:10px 13px; border-bottom:1px solid var(--line); vertical-align:top; }}
  th {{ background:#f0f2f5; font-weight:600; white-space:nowrap; }}
  tr:last-child td {{ border-bottom:0; }}
  .item {{ background:var(--card); border:1px solid var(--line); border-radius:12px;
    padding:15px 18px; margin:13px 0; }}
  .item .t {{ font-weight:700; font-size:16.5px; margin:0 0 8px; line-height:1.55; }}
  .item .t2 {{ font-weight:600; margin:10px 0 2px; }}
  .item p {{ margin:6px 0; color:#2b3138; }}
  .item .src {{ margin-top:10px; font-size:14px; color:var(--sub); }}
  .note {{ background:#fff; border:1px dashed var(--line); border-radius:10px;
    padding:12px 15px; color:var(--sub); font-size:14px; }}
  .nav {{ display:flex; flex-wrap:wrap; gap:8px; margin:18px 0 6px; }}
  .nav a {{ font-size:13.5px; background:var(--card); border:1px solid var(--line);
    border-radius:999px; padding:5px 12px; color:#3c4450; }}
  .nav a:hover {{ border-color:var(--accent); color:var(--accent); }}
  .meta {{ color:var(--sub); font-size:14px; margin:0 0 4px; }}
</style>
</head>
<body><div class="wrap">
<nav class="nav">{nav}</nav>
{chr(10).join(out)}
</div></body></html>
"""
DST.write_text(doc, encoding="utf-8")
print("OK", DST, len(doc))
