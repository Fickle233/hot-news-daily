"""三种输出格式。

- ``markdown``：完整存档版，允许表格
- ``html``：阅读版，单文件、可点击、可打印
- ``wecom``：企业微信推送版，禁用表格与 ``#`` 行首
"""

from . import html, markdown, wecom

__all__ = ["html", "markdown", "wecom"]
