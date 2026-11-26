"""微博热搜。

微博没有官方免费热搜 API，只能读第三方聚合页；
主地址挂了会自动切到备用地址（配置见 config/sources.json）。
"""

from __future__ import annotations

from ..models import NewsItem
from . import rddh
from .base import BaseFetcher, register


@register
class WeiboFetcher(BaseFetcher):
    id = "weibo"
    name = "微博热搜"
    tier = "国内"
    weight = 1.1

    def fetch(self) -> list[NewsItem]:
        urls = [self.cfg.get("primary", "https://www.rddh.cn/trending/weibo")]
        urls += self.cfg.get("fallback", [])
        limit = int(self.cfg.get("limit", 10))

        for url in [u for u in urls if u]:
            html = rddh.fetch_page(url)
            if not html:
                continue
            items = rddh.parse(html, source=self.id, tier=self.tier, platforms=["微博热搜"])
            if items:
                return items[:limit]
        return []
