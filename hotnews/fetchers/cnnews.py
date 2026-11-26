"""国内综合热榜：知乎 / 百度 / 新浪 / 今日头条。

注意：聚合站的 ``?category=all`` 汇总页是前端渲染的，静态 HTML 里没有条目，
直接抓只会拿到空列表。所以这里逐个平台抓它们的独立页面
（``/trending/<slug>``），每个平台的页面是服务端渲染的。
"""

from __future__ import annotations

import logging

from ..models import NewsItem
from . import rddh
from .base import BaseFetcher, register

log = logging.getLogger(__name__)

DEFAULT_ENDPOINTS = [
    {"slug": "zhihu", "name": "知乎热榜"},
    {"slug": "baidu", "name": "百度热搜"},
    {"slug": "sina", "name": "新浪热点"},
    {"slug": "toutiao", "name": "今日头条"},
]


@register
class CnNewsFetcher(BaseFetcher):
    id = "cn-news"
    name = "国内综合热榜"
    tier = "国内"
    weight = 1.0

    def fetch(self) -> list[NewsItem]:
        base = self.cfg.get("base", "https://www.rddh.cn/trending").rstrip("/")
        endpoints = self.cfg.get("endpoints", DEFAULT_ENDPOINTS)
        per_platform = int(self.cfg.get("per_platform", 4))

        items: list[NewsItem] = []
        for ep in endpoints:
            slug, name = ep.get("slug"), ep.get("name", ep.get("slug", ""))
            if not slug:
                continue
            html = rddh.fetch_page(f"{base}/{slug}")
            if not html:
                continue
            parsed = rddh.parse(html, source=self.id, tier=self.tier, platforms=[name])
            if not parsed:
                log.warning("板块 %s 无数据（可能已改版）", name)
                continue
            for item in parsed[:per_platform]:
                item.platform = name
                items.append(item)
        return items
