"""HTTP 工具：统一 UA、超时、重试、编码修正。

所有抓取都经过这里，便于集中处理反爬和网络抖动。
"""

from __future__ import annotations

import logging
import time

import requests

log = logging.getLogger(__name__)

UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
)

DEFAULT_HEADERS = {
    "User-Agent": UA,
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
    "Cache-Control": "no-cache",
}

_session: requests.Session | None = None


def session() -> requests.Session:
    global _session
    if _session is None:
        _session = requests.Session()
        _session.headers.update(DEFAULT_HEADERS)
    return _session


def get(url: str, *, timeout: int = 20, retries: int = 2, **kwargs) -> requests.Response | None:
    """GET 请求，失败返回 None（不抛异常，由调用方降级）。"""
    last: Exception | None = None
    for attempt in range(retries + 1):
        try:
            resp = session().get(url, timeout=timeout, **kwargs)
            if resp.status_code == 200:
                return resp
            last = RuntimeError(f"HTTP {resp.status_code}")
            # 4xx 大多是反爬/不存在，重试无意义
            if 400 <= resp.status_code < 500:
                break
        except requests.RequestException as exc:  # 连接超时、DNS、SSL
            last = exc
        if attempt < retries:
            time.sleep(1.5 * (attempt + 1))
    log.warning("抓取失败 %s：%s", url, last)
    return None


def get_text(url: str, **kwargs) -> str | None:
    resp = get(url, **kwargs)
    if resp is None:
        return None
    if not resp.encoding or resp.encoding.lower() == "iso-8859-1":
        resp.encoding = resp.apparent_encoding or "utf-8"
    return resp.text
