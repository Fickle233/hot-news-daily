"""X（Twitter）全球趋势。

官方 API 已收费，这里读第三方趋势镜像的 JSON-LD：

    <script type="application/ld+json">
      {"@type":"ItemList","itemListElement":[
        {"position":1,"name":"Thanksgiving","url":"https://x.com/search?q=..."}]}
    </script>

注意：趋势榜给的只是「词」，不是事件。原样罗列对读者没有价值，
事件还原见 hotnews/interpret.py（可选 LLM 环节）与 README 说明。
"""

from __future__ import annotations

import json
import logging
import re

from bs4 import BeautifulSoup

from .. import net
from ..models import NewsItem
from .base import BaseFetcher, register

log = logging.getLogger(__name__)

DEFAULT_REGIONS = {
    "worldwide": "全球",
    "united-states": "美国",
    "united-kingdom": "英国",
}


@register
class XTrendsFetcher(BaseFetcher):
    id = "x-trends"
    name = "X 全球趋势"
    tier = "海外"
    weight = 0.6   # 社交热度，不作为硬新闻权重

    def fetch(self) -> list[NewsItem]:
        base = self.cfg.get("base", "https://endless.app/radar/trends")
        regions = self.cfg.get("regions", list(DEFAULT_REGIONS))
        limit = int(self.cfg.get("limit", 10))

        items: list[NewsItem] = []
        for region in regions:
            url = f"{base}/{region}"
            list_data = self._parse(url)
            if not list_data:
                continue
            label = DEFAULT_REGIONS.get(region, region)
            for entry in list_data[:limit]:
                name = (entry.get("name") or "").strip()
                if not name:
                    continue
                items.append(
                    NewsItem(
                        title=name,
                        source=self.id,
                        platform=f"X {label}",
                        tier=self.tier,
                        url=entry.get("url", ""),
                        rank=entry.get("position"),
                    )
                )
            if items:      # 拿到主区就不再抓更多区域，避免刷屏
                break
        return items

    def _parse(self, url: str) -> list[dict]:
        html = net.get_text(url)
        if not html:
            return []
        soup = BeautifulSoup(html, "html.parser")
        for script in soup.find_all("script", {"type": "application/ld+json"}):
            raw = script.string or script.get_text()
            if not raw or "itemListElement" not in raw:
                continue
            try:
                data = json.loads(raw)
            except json.JSONDecodeError:
                # 有些页面 JSON 里混了未转义字符，退化成正则提取
                return self._regex_fallback(raw)
            if data.get("@type") == "ItemList":
                return data.get("itemListElement") or []
        return []

    @staticmethod
    def _regex_fallback(raw: str) -> list[dict]:
        pattern = re.compile(
            r'\{"@type":"ListItem","position":(\d+),"name":"(.*?)","url":"(.*?)"\}'
        )
        out = []
        for pos, name, url in pattern.findall(raw):
            out.append({"position": int(pos), "name": name, "url": url})
        return out
