"""HTML 阅读版渲染（单文件、无外部依赖、可直接双击打开或打印）。"""

from __future__ import annotations

from html import escape

from ..models import NewsItem, Report

CSS = """
:root{
  --bg:#f7f8fa; --card:#ffffff; --ink:#1a1d23; --ink-2:#5b6371; --ink-3:#8b93a1;
  --line:#e6e9ef; --brand:#c0392b; --brand-soft:#fdf0ee; --code:#f1f3f7;
}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);
  font:16px/1.7 -apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC",
  "Hiragino Sans GB","Microsoft YaHei",sans-serif;}
.wrap{max-width:820px;margin:0 auto;padding:40px 24px 64px}
header{border-bottom:3px solid var(--brand);padding-bottom:20px;margin-bottom:32px}
h1{margin:0 0 8px;font-size:30px;letter-spacing:-.5px}
.sub{color:var(--ink-2);font-size:14px}
.stats{display:flex;gap:18px;flex-wrap:wrap;margin-top:14px;font-size:13px;color:var(--ink-3)}
h2{font-size:19px;margin:44px 0 16px;padding-left:12px;border-left:4px solid var(--brand)}
h2 span{color:var(--ink-3);font-size:13px;font-weight:400;margin-left:8px}
ol.must{list-style:none;counter-reset:m;padding:0;margin:0}
ol.must li{counter-increment:m;background:var(--card);border:1px solid var(--line);
  border-radius:10px;padding:16px 18px 14px;margin-bottom:12px;position:relative}
ol.must li::before{content:counter(m);position:absolute;left:-1px;top:-1px;
  background:var(--brand);color:#fff;font-size:12px;font-weight:700;
  padding:3px 10px;border-radius:10px 0 10px 0}
ol.must h3{margin:2px 0 8px;font-size:17px;padding-left:26px}
.meta{color:var(--ink-3);font-size:12.5px;margin-bottom:4px;padding-left:26px}
.note{color:var(--ink-2);font-size:14.5px;padding-left:26px;margin:0 0 8px}
a{color:var(--brand);text-decoration:none;border-bottom:1px solid rgba(192,57,43,.3)}
a:hover{background:var(--brand-soft)}
table{width:100%;border-collapse:collapse;font-size:14.5px;background:var(--card);
  border:1px solid var(--line);border-radius:10px;overflow:hidden}
th{background:#fafbfc;text-align:left;font-weight:600;color:var(--ink-2);
  font-size:13px;padding:10px 12px;border-bottom:1px solid var(--line)}
td{padding:10px 12px;border-bottom:1px solid var(--line);vertical-align:top}
tr:last-child td{border-bottom:none}
td.idx{color:var(--ink-3);width:34px}
td.src{color:var(--ink-2);font-size:13px;white-space:nowrap}
code{background:var(--code);border-radius:4px;padding:1px 5px;font-size:13px;
  font-family:ui-monospace,SFMono-Regular,Consolas,monospace}
.summary{margin-top:44px;padding:18px 20px;background:var(--brand-soft);
  border-radius:10px;border:1px solid #f6ddd8}
.summary h2{margin:0 0 10px;border:none;padding:0;font-size:16px}
footer{margin-top:44px;padding-top:18px;border-top:1px solid var(--line);
  color:var(--ink-3);font-size:12.5px}
@media print{body{background:#fff}.wrap{padding:0}ol.must li{break-inside:avoid}}
"""

TITLES = {
    "mustknow": "今日必看",
    "domestic": "国内热点",
    "world": "海外局势",
    "xtrend": "X 全球趋势",
    "tech": "科技与 AI",
    "market": "市场行情",
}


def _link(url: str, label: str = "原文") -> str:
    if not url:
        return ""
    return f'<a href="{escape(url, quote=True)}" target="_blank" rel="noopener">{label}</a>'


def _row(idx: int, item: NewsItem) -> str:
    title = escape(item.title)
    return (
        "<tr>"
        f'<td class="idx">{idx}</td>'
        f"<td>{title}"
        + (f'<div class="meta">{escape(item.note)}</div>' if item.note else "")
        + "</td>"
        f'<td class="src">{escape(item.platform)}</td>'
        f'<td class="src">{escape(item.heat or "—")}</td>'
        f'<td class="src">{_link(item.url)}</td>'
        "</tr>"
    )


def render(report: Report, summary: str = "") -> str:
    must = report.section("mustknow")
    parts: list[str] = []
    parts.append("<!DOCTYPE html>")
    parts.append('<html lang="zh-CN">')
    parts.append("<head>")
    parts.append('<meta charset="utf-8">')
    parts.append('<meta name="viewport" content="width=device-width,initial-scale=1">')
    parts.append(f"<title>全球热点速览 · {escape(report.date)}</title>")
    parts.append(f"<style>{CSS}</style>")
    parts.append("</head><body><div class='wrap'>")

    parts.append("<header>")
    parts.append(f"<h1>全球热点速览 · {escape(report.date)}</h1>")
    parts.append(
        f'<div class="sub">生成于 {escape(str(report.meta.get("generated_at", "")))}'
        f"｜时区 {escape(report.timezone)}</div>"
    )
    stats = report.meta.get("stats", {})
    if stats:
        chips = "".join(f"<span>{escape(k)} {v} 条</span>" for k, v in stats.items())
        parts.append(f'<div class="stats">{chips}</div>')
    parts.append("</header>")

    if must:
        parts.append(f"<h2>今日必看<span>{len(must)} 条</span></h2>")
        parts.append('<ol class="must">')
        for item in must:
            parts.append("<li>")
            parts.append(f"<h3>{escape(item.title)}</h3>")
            meta = "｜".join(x for x in [item.platform, item.heat] if x)
            if meta:
                parts.append(f'<div class="meta">{escape(meta)}</div>')
            if item.note:
                parts.append(f'<p class="note">{escape(item.note)}</p>')
            link = _link(item.url)
            if link:
                parts.append(f'<div class="meta">{link}</div>')
            parts.append("</li>")
        parts.append("</ol>")

    for key in ["domestic", "world", "xtrend", "tech", "market"]:
        items = report.section(key)
        if not items:
            continue
        parts.append(f"<h2>{TITLES[key]}<span>{len(items)} 条</span></h2>")
        parts.append("<table><thead><tr><th>#</th><th>标题</th><th>来源</th>"
                     "<th>热度</th><th>链接</th></tr></thead><tbody>")
        for idx, item in enumerate(items, 1):
            parts.append(_row(idx, item))
        parts.append("</tbody></table>")

    if summary:
        parts.append(f'<div class="summary"><h2>一句话总结</h2><p>{escape(summary)}</p></div>')

    parts.append("<footer>")
    parts.append("数据来源：" + escape("，".join(f"{k} {v} 条" for k, v in stats.items())))
    parts.append("<br>由 hotnews 自动生成")
    parts.append("</footer>")
    parts.append("</div></body></html>")
    return "\n".join(parts)
