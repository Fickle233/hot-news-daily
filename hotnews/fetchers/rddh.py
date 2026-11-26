"""rddh.cn 聚合站解析器（微博热搜、澎湃/新浪/网易等共用同一套 DOM）。

页面结构（2026-11 实测）：

    <a href="...">
      <span class="hot-rank top1">1</span>
      <div class="hot-content"><h3 class="hot-title">标题</h3></div>
      <span class="hot-tag">125.8万</span>
    </a>

各平台板块被 ``<h3 class="hot-panel-title">平台名</h3>`` 分隔，
因此按文档顺序遍历即可把条目归到对应平台。
"""

from __future__ import annotations

import logging

from bs4 import BeautifulSoup

from ..models import NewsItem
from .. import net

log = logging.getLogger(__name__)


def _rank_of(el) -> int | None:
    text = (el.get_text() or "").strip()
    digits = "".join(c for c in text if c.isdigit())
    return int(digits) if digits else None


def parse(html: str, *, source: str, tier: str, platforms: list[str] | None = None) -> list[NewsItem]:
    """解析聚合站页面。

    Args:
        platforms: 只保留这些平台板块；None 表示全收。
    """
    soup = BeautifulSoup(html, "html.parser")
    nodes = soup.select("h3.hot-panel-title, h3.hot-title")
    if not nodes:
        log.warning("%s 页面结构未命中，可能已改版", source)
        return []

    items: list[NewsItem] = []
    current = ""
    default_platform = platforms[0] if platforms else source
    for node in nodes:
        classes = node.get("class") or []
        if "hot-panel-title" in classes:
            current = node.get_text(strip=True)
            continue
        # 单平台页（如 /trending/weibo）没有板块标题，此时 current 为空，
        # 不能因此把整页都过滤掉
        if platforms and current and current not in platforms:
            continue

        title = node.get_text(strip=True)
        if not title:
            continue

        anchor = node.find_parent("a")
        url = anchor.get("href", "") if anchor else ""
        heat = ""
        rank = None
        if anchor is not None:
            tag = anchor.select_one(".hot-tag")
            if tag:
                heat = tag.get_text(strip=True)
            rank_el = anchor.select_one(".hot-rank")
            if rank_el:
                rank = _rank_of(rank_el)

        items.append(
            NewsItem(
                title=title,
                source=source,
                platform=current or default_platform,
                tier=tier,
                url=url,
                heat=heat,
                rank=rank,
            )
        )
    return items


def fetch_page(url: str, **kwargs) -> str | None:
    """按 cfg 里的主/备地址顺序尝试，返回第一个成功的 HTML。"""
    html = net.get_text(url, **kwargs)
    return html
