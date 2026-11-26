"""Markdown 完整版渲染（存档用，允许表格）。"""

from __future__ import annotations

from ..models import NewsItem, Report

SECTION_TITLES = {
    "mustknow": "今日必看",
    "domestic": "国内热点",
    "world": "海外局势",
    "xtrend": "X 全球趋势",
    "tech": "科技与 AI",
    "market": "市场行情",
}

SUMMARY_LABEL = "一句话总结"


def _link(item: NewsItem) -> str:
    if item.url:
        return f"[原文]({item.url})"
    return "—"


def render(report: Report, summary: str = "") -> str:
    lines: list[str] = []
    lines.append(f"# 全球热点速览 · {report.date}")
    lines.append("")
    lines.append(
        f"> 生成时间 {report.meta.get('generated_at', '')}｜时区 {report.timezone}"
        f"｜共 {report.total} 条"
    )
    lines.append("")

    must = report.section("mustknow")
    lines.append(f"## 一、{SECTION_TITLES['mustknow']}（{len(must)} 条）")
    lines.append("")
    for idx, item in enumerate(must, 1):
        lines.append(f"**{idx}. {item.title}**")
        meta = "｜".join(x for x in [item.platform, item.heat] if x)
        if meta:
            lines.append(f"`{meta}`")
        if item.note:
            lines.append(item.note)
        lines.append(f"{_link(item)}")
        lines.append("")

    order = ["domestic", "world", "xtrend", "tech", "market"]
    for n, key in enumerate(order, start=2):
        items = report.section(key)
        if not items:
            continue
        lines.append(f"## {n}、{SECTION_TITLES[key]}（{len(items)} 条）")
        lines.append("")
        lines.append("| # | 标题 | 来源 | 热度 | 链接 |")
        lines.append("|---|---|---|---|---|")
        for idx, item in enumerate(items, 1):
            title = item.title.replace("|", "／")
            lines.append(
                f"| {idx} | {title} | {item.platform} | {item.heat or '—'} | {_link(item)} |"
            )
        lines.append("")

    if summary:
        lines.append(f"## {SUMMARY_LABEL}")
        lines.append("")
        lines.append(summary)
        lines.append("")

    lines.append("---")
    lines.append("")
    lines.append(_source_footer(report))
    return "\n".join(lines)


def _source_footer(report: Report) -> str:
    stats = report.meta.get("stats", {})
    if not stats:
        return "数据来源见 config/sources.json"
    parts = [f"{name} {count} 条" for name, count in stats.items()]
    return "数据来源：" + "，".join(parts)
