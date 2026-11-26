"""国际硬新闻：走 RSS，而不是抓首页。

原因很实在：路透社对无头请求返回 401（反爬），首页方案在生产环境跑不动。
RSS 是媒体自己提供的结构化出口，字段稳定、无需解析 DOM、不会因为改版失效。
默认订阅 BBC World / Al Jazeera / WSJ World / The Guardian World。
"""

from __future__ import annotations

import logging
import re
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime

from .. import net
from ..models import NewsItem
from .base import BaseFetcher, register

log = logging.getLogger(__name__)

DEFAULT_FEEDS = [
    "https://feeds.bbci.co.uk/news/world/rss.xml",
    "https://www.aljazeera.com/xml/rss/all.xml",
    "https://feeds.a.dj.com/rss/RSSWorldNews.xml",
    "https://www.theguardian.com/world/rss",
]

TAG_RE = re.compile(r"<[^>]+>")


def _text(node, tag: str) -> str:
    el = node.find(tag)
    return (el.text or "").strip() if el is not None else ""


def _short_name(title: str) -> str:
    """``Al Jazeera – Breaking News, World News...`` -> ``Al Jazeera``。"""
    cleaned = re.split(r"\s+[-–—|:]\s+|:\s+|^NYT > ", title.strip())[0]
    return cleaned.strip()[:24] or "RSS"


def _short_date(pub: str) -> str:
    """RFC822 / ISO 时间统一压成 ``MM-DD``，太长会撑爆微信版单行。"""
    pub = (pub or "").strip()
    if not pub:
        return ""
    try:
        return parsedate_to_datetime(pub).strftime("%m-%d")
    except (TypeError, ValueError):
        return pub[5:10] if re.match(r"\d{4}-\d{2}-\d{2}", pub) else pub[:10]


@register
class RssFetcher(BaseFetcher):
    id = "world-rss"
    name = "国际媒体"
    tier = "海外"
    weight = 1.3   # 硬新闻权重最高

    def fetch(self) -> list[NewsItem]:
        feeds = self.cfg.get("feeds", DEFAULT_FEEDS)
        per_feed = int(self.cfg.get("per_feed", 5))
        items: list[NewsItem] = []

        for feed in feeds:
            resp = net.get(feed, timeout=20)
            if resp is None:
                continue
            try:
                root = ET.fromstring(resp.content)
            except ET.ParseError as exc:
                log.warning("RSS 解析失败 %s：%s", feed, exc)
                continue

            channel = root.find("channel") or root
            feed_title = _short_name(_text(channel, "title") or feed)
            count = 0
            for entry in channel.findall("item") or channel.findall(
                "{http://www.w3.org/2005/Atom}entry"
            ):
                title = _text(entry, "title")
                if not title:
                    continue
                link = _text(entry, "link")
                if not link:  # Atom
                    link_el = entry.find("{http://www.w3.org/2005/Atom}link")
                    if link_el is not None:
                        link = link_el.get("href", "")
                pub = _text(entry, "pubDate") or _text(
                    entry, "{http://www.w3.org/2005/Atom}updated"
                )
                items.append(
                    NewsItem(
                        title=TAG_RE.sub("", title),
                        source=self.id,
                        platform=feed_title,
                        tier=self.tier,
                        url=link,
                        heat=_short_date(pub),
                    )
                )
                count += 1
                if count >= per_feed:
                    break
        return items
