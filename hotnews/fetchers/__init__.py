"""fetcher 注册表入口。

新增数据源只需在本目录建一个文件、用 ``@register`` 装饰类，
再在 config/sources.json 里加一段配置即可，无需改动其它代码。
"""

from .base import REGISTRY, BaseFetcher
from .cnnews import CnNewsFetcher
from .hackernews import HackerNewsFetcher
from .rss import RssFetcher
from .weibo import WeiboFetcher
from .xtrends import XTrendsFetcher

__all__ = [
    "REGISTRY",
    "BaseFetcher",
    "WeiboFetcher",
    "CnNewsFetcher",
    "XTrendsFetcher",
    "HackerNewsFetcher",
    "RssFetcher",
]


def build(config: dict) -> list[BaseFetcher]:
    """按配置顺序实例化所有启用的 fetcher。"""
    instances: list[BaseFetcher] = []
    for entry in config.get("sources", []):
        sid = entry.get("id")
        if not entry.get("enabled", True):
            continue
        cls = REGISTRY.get(sid)
        if cls is None:
            continue
        instances.append(cls(entry))
    return instances
