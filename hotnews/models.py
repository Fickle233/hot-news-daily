"""数据模型。"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class NewsItem:
    """一条新闻/热点。

    抓取阶段的字段由各 fetcher 填充，pipeline 阶段再补齐
    ``norm`` / ``sources_seen`` / ``consensus`` / ``score`` / ``section``。
    """

    title: str
    source: str                       # fetcher id，如 "weibo"
    platform: str = ""                # 平台显示名，如 "微博热搜"
    tier: str = "国内"                # 国内 / 海外 / 科技
    url: str = ""                     # 原文或搜索链接
    heat: str = ""                    # 平台热度原文，如 "125.8万"
    rank: int | None = None           # 在来源榜内的名次
    section: str = ""                 # 归入的栏目 key
    note: str = ""                    # 编辑补充的一句话说明

    # pipeline 派生字段
    norm: str = ""
    sources_seen: list[str] = field(default_factory=list)
    consensus: int = 1
    score: float = 0.0

    def __post_init__(self) -> None:
        self.title = (self.title or "").strip()
        if not self.platform:
            self.platform = self.source

    def to_dict(self) -> dict[str, Any]:
        return {
            "title": self.title,
            "source": self.source,
            "platform": self.platform,
            "tier": self.tier,
            "url": self.url,
            "heat": self.heat,
            "rank": self.rank,
            "section": self.section,
            "note": self.note,
            "consensus": self.consensus,
            "score": round(self.score, 2),
        }

    def __str__(self) -> str:  # 便于日志调试
        return f"[{self.platform}] {self.title}"


@dataclass
class Report:
    """一份完整的日报。"""

    date: str                                   # YYYY-MM-DD
    timezone: str = "Pacific/Auckland"
    sections: dict[str, list[NewsItem]] = field(default_factory=dict)
    meta: dict[str, Any] = field(default_factory=dict)

    @property
    def total(self) -> int:
        return sum(len(v) for v in self.sections.values())

    def section(self, key: str) -> list[NewsItem]:
        return self.sections.get(key, [])
