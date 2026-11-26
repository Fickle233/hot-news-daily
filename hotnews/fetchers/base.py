"""fetcher 基类与注册表。"""

from __future__ import annotations

import logging
from typing import Any

from ..models import NewsItem

log = logging.getLogger(__name__)

REGISTRY: dict[str, type["BaseFetcher"]] = {}


def register(cls: type["BaseFetcher"]) -> type["BaseFetcher"]:
    """把 fetcher 注册进全局表，CLI 用 --only 选择执行。"""
    REGISTRY[cls.id] = cls
    return cls


class BaseFetcher:
    id: str = ""
    name: str = ""
    tier: str = "国内"
    # 该源在评分中的权重，硬新闻 > 社交热度
    weight: float = 1.0

    def __init__(self, cfg: dict[str, Any] | None = None) -> None:
        self.cfg = cfg or {}

    def fetch(self) -> list[NewsItem]:  # pragma: no cover - 抽象方法
        raise NotImplementedError

    def run(self) -> list[NewsItem]:
        """带异常兜底的执行入口：单源失败不影响整体。"""
        try:
            items = self.fetch()
        except Exception as exc:
            log.error("[%s] 抓取异常：%s", self.id, exc)
            return []
        for item in items:
            if not item.source:
                item.source = self.id
            if not item.platform:
                item.platform = self.name
            if not item.tier:
                item.tier = self.tier
        log.info("[%s] 抓到 %d 条", self.id, len(items))
        return items
