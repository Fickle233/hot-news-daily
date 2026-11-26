"""Hacker News 首页热帖。

免费、无鉴权、结构二十年不变，是科技线最省事的源。
只保留分数达到阈值的条目，避免小话题占版面。
"""

from __future__ import annotations

from bs4 import BeautifulSoup

from .. import net
from ..models import NewsItem
from .base import BaseFetcher, register


@register
class HackerNewsFetcher(BaseFetcher):
    id = "hn"
    name = "Hacker News"
    tier = "科技"
    weight = 1.0

    def fetch(self) -> list[NewsItem]:
        url = self.cfg.get("primary", "https://news.ycombinator.com/")
        scan = int(self.cfg.get("scan", 30))
        min_score = int(self.cfg.get("min_score", 100))
        limit = int(self.cfg.get("limit", 8))

        html = net.get_text(url)
        if not html:
            return []

        soup = BeautifulSoup(html, "html.parser")
        items: list[NewsItem] = []
        for row in soup.select("tr.athing")[:scan]:
            link = row.select_one("span.titleline > a") or row.select_one("td.title > a")
            if link is None:
                continue
            title = link.get_text(strip=True)
            href = link.get("href", "")
            if href.startswith("item?id="):
                href = "https://news.ycombinator.com/" + href

            score = 0
            subtext = row.find_next_sibling("tr")
            if subtext is not None:
                score_el = subtext.select_one("span.score")
                if score_el:
                    digits = "".join(c for c in score_el.get_text() if c.isdigit())
                    score = int(digits) if digits else 0

            if score < min_score:
                continue
            rank_el = row.select_one("span.rank")
            items.append(
                NewsItem(
                    title=title,
                    source=self.id,
                    platform=self.name,
                    tier=self.tier,
                    url=href,
                    heat=f"{score} 分",
                    rank=int(rank_el.get_text(strip=True).rstrip(".")) if rank_el else None,
                )
            )
            if len(items) >= limit:
                break
        return items
