"""可选：用 LLM 补齐「编辑判断」。

纯代码能排序、能去重，但做不了两件事：

1. 「今日必看」每条的一句话点评；
2. 把 X 趋势榜的**词**还原成**事件**（``Lammens`` + ``#MUFC`` + ``#SPOMUN``
   背后其实是「曼联欧冠 2-2 葡体、门将送礼」一件事）。

这里是可插拔的：没有配 ``OPENAI_API_KEY`` 就整体跳过，日报照常生成，
只是没有点评、趋势栏保持原始词条。任何 OpenAI 兼容端点都能用。
"""

from __future__ import annotations

import json
import logging
import os

from . import net
from .models import NewsItem, Report

log = logging.getLogger(__name__)

PROMPT = """你是资深新闻编辑。基于给定的榜单数据，完成三件事，只输出 JSON。

1. mustknow_notes：为「今日必看」每条写一句中文点评（30 字以内，说清影响或看点，不下价值判断）。
2. trend_groups：把 X 趋势词按事件归并。同一件事的多个词必须合并成一条；
   看不懂、查不出背景的词直接丢弃，绝不猜测。event 写清「谁、发生了什么」，
   words 列出被归并的原词。
3. summary：用 80 字以内概括今天全球舆情的整体倾向。

输出格式（严格 JSON，不要 markdown 代码块）：
{"mustknow_notes":{"标题原文":"点评"},
 "trend_groups":[{"words":["词1","词2"],"event":"事件描述","url":""}],
 "summary":"总结"}

待处理数据：
"""


def available() -> bool:
    return bool(os.getenv("OPENAI_API_KEY"))


def _chat(payload: str) -> dict | None:
    base = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
    model = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
    body = {
        "model": model,
        "temperature": 0.3,
        "messages": [
            {"role": "system", "content": "你只输出合法 JSON，不输出任何解释。"},
            {"role": "user", "content": PROMPT + payload},
        ],
    }
    try:
        resp = net.session().post(
            f"{base}/chat/completions",
            json=body,
            timeout=90,
            headers={"Authorization": f"Bearer {os.getenv('OPENAI_API_KEY', '')}"},
        )
        data = resp.json()
        content = data["choices"][0]["message"]["content"].strip()
        content = content.removeprefix("```json").removeprefix("```").removesuffix("```")
        return json.loads(content)
    except Exception as exc:  # 网络、格式、配额，一律降级
        log.warning("LLM 增强跳过：%s", exc)
        return None


def enrich(report: Report) -> Report:
    """就地补充点评与趋势解读，失败时原样返回。"""
    if not available():
        return report

    must = report.section("mustknow")
    trends = report.section("xtrend")
    payload = json.dumps(
        {
            "mustknow": [i.title for i in must],
            "x_trends": [i.title for i in trends],
            "date": report.date,
        },
        ensure_ascii=False,
    )
    data = _chat(payload)
    if not data:
        return report

    notes = data.get("mustknow_notes") or {}
    for item in must:
        if not item.note and item.title in notes:
            item.note = str(notes[item.title])[:80]

    groups = data.get("trend_groups") or []
    if groups:
        grouped: list[NewsItem] = []
        for g in groups:
            event = str(g.get("event", "")).strip()
            words = g.get("words") or []
            if not event:
                continue
            grouped.append(
                NewsItem(
                    title=event,
                    source="x-trends",
                    platform="X 趋势",
                    tier="海外",
                    url=g.get("url", "") or f"https://x.com/search?q={words[0] if words else ''}",
                    heat="、".join(words[:4]),
                    note="相关热词：" + "、".join(words[:6]) if words else "",
                )
            )
        if grouped:
            report.sections["xtrend"] = grouped

    summary = data.get("summary")
    if summary:
        report.meta["summary"] = summary
    return report


def heuristic_summary(report: Report) -> str:
    """没接 LLM 时的兜底总结：只陈述结构，不编内容。"""
    counts = {k: len(v) for k, v in report.sections.items() if v}
    if not counts:
        return "今日未抓到有效数据。"
    top = report.section("mustknow")[:3]
    head = "；".join(i.title for i in top)
    return f"今日共 {report.total} 条，重点集中在：{head}。"
