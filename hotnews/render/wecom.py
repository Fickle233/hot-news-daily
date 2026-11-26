"""企业微信 Markdown 渲染版。

企业微信用的是一套「阉割版」Markdown，三个坑必须绕开：

1. **不支持表格**。发过去会显示成一堆竖线，所以全部改成短行列表。
2. **任何以 ``#`` 开头的正文行会被当成标题**，单行整行消失。
   X 话题标签（如 ``#SPOMUN``）最容易踩，必须塞进反引号。
3. **单条消息上限 20480 字节**，超了要按章节拆分连发。
"""

from __future__ import annotations

import re

from ..models import NewsItem, Report

MAX_BYTES = 20480
SAFE_BYTES = 19000          # 留余量，中文 3 字节/字符容易估小

SECTION_TITLES = {
    "mustknow": "今日必看",
    "domestic": "国内热点",
    "world": "海外局势",
    "xtrend": "X 全球趋势",
    "tech": "科技与 AI",
    "market": "市场行情",
}

# 行首的 #话题 或 >引用
BAD_HEAD_RE = re.compile(r"^[#>](?!#)")
HASHTAG_RE = re.compile(r"(?<![`\w])#([\w\u4e00-\u9fff][\w\u4e00-\u9fff_\-]*)")
# markdown 链接：标签里出现 # 是安全的，不能包反引号，否则链接会失效
LINK_RE = re.compile(r"\[[^\]]*\]\([^)]*\)")


def _escape_plain(segment: str) -> str:
    """对非代码、非链接的片段做 hashtag 转义。"""
    parts: list[str] = []
    last = 0
    for match in LINK_RE.finditer(segment):
        parts.append(HASHTAG_RE.sub(r"`#\1`", segment[last:match.start()]))
        parts.append(match.group(0))
        last = match.end()
    parts.append(HASHTAG_RE.sub(r"`#\1`", segment[last:]))
    return "".join(parts)


def escape_hashtags(line: str) -> str:
    """把行内 hashtag 包进反引号，避免被解析成标题。

    已是行内代码、或位于 ``[标签](链接)`` 内部的，跳过不处理。
    """
    if "`" not in line and "](" not in line:
        return HASHTAG_RE.sub(r"`#\1`", line)
    segments = line.split("`")
    return "`".join(
        segment if idx % 2 else _escape_plain(segment)
        for idx, segment in enumerate(segments)
    )


def sanitize(text: str) -> str:
    """把任意 markdown 变成企业微信安全格式。"""
    out: list[str] = []
    for raw in text.splitlines():
        line = raw.rstrip()
        if not line.strip():
            out.append("")
            continue
        # 表格行直接丢弃（由调用方保证不生成）
        if line.lstrip().startswith("|"):
            continue
        # 二级标题放行，其余以 # 开头的行降级为普通文本
        if line.startswith("## "):
            out.append(line)
            continue
        if line.startswith("#"):
            line = line.lstrip("# ").strip()
        # 引用块降级为普通段落，避免整行被吞
        if line.startswith(">"):
            line = line.lstrip("> ").strip()
        out.append(escape_hashtags(line))
    # 压缩多余空行
    collapsed: list[str] = []
    for line in out:
        if line == "" and collapsed and collapsed[-1] == "":
            continue
        collapsed.append(line)
    return "\n".join(collapsed).strip() + "\n"


def validate(text: str) -> list[str]:
    """自检：返回发现的问题列表，空列表表示可安全发送。"""
    problems: list[str] = []
    for i, line in enumerate(text.splitlines(), 1):
        if BAD_HEAD_RE.match(line):
            problems.append(f"第 {i} 行以 {line[0]} 开头，会被吞掉：{line[:40]}")
        if line.lstrip().startswith("|"):
            problems.append(f"第 {i} 行是表格，企业微信不渲染：{line[:40]}")
    if len(text.encode("utf-8")) > MAX_BYTES:
        problems.append(f"总长 {len(text.encode('utf-8'))} 字节，超过单条上限 {MAX_BYTES}")
    return problems


def _item_line(idx: int, item: NewsItem) -> str:
    title = item.title
    if item.url:
        return f"{idx}. [{title}]({item.url})  `{item.platform}`"
    return f"{idx}. {title}  `{item.platform}`"


def render(report: Report, summary: str = "") -> str:
    """整份日报 -> 企业微信 markdown（自动分章节拼装）。"""
    blocks: list[str] = []
    blocks.append(f"## 全球热点速览 · {report.date}\n共 {report.total} 条，{report.timezone} 每日 09:00 推送")

    must = report.section("mustknow")
    if must:
        rows = ["## 一、今日必看"]
        for idx, item in enumerate(must, 1):
            line = f"**{idx}. {item.title}**"
            if item.url:
                line += f" [原文]({item.url})"
            rows.append(line)
            if item.platform or item.heat:
                rows.append(f"  {item.platform}｜{item.heat}".rstrip("｜"))
            if item.note:
                rows.append(f"  {item.note}")
        blocks.append("\n".join(rows))

    order = [("domestic", "国内热点"), ("world", "海外局势"),
             ("xtrend", "X 全球趋势"), ("tech", "科技与 AI"), ("market", "市场行情")]
    for key, title in order:
        items = report.section(key)
        if not items:
            continue
        rows = [f"## {title}（{len(items)} 条）"]
        for idx, item in enumerate(items, 1):
            rows.append(_item_line(idx, item))
        blocks.append("\n".join(rows))

    if summary:
        blocks.append(f"## 一句话总结\n{summary}")

    blocks.append("数据来源：" + "，".join(
        f"{k} {v} 条" for k, v in report.meta.get("stats", {}).items()
    ))

    return sanitize("\n\n".join(blocks))


def split(text: str, limit: int = SAFE_BYTES) -> list[str]:
    """按 ``## `` 章节切块，保证每块不超限。

    单章节本身就超限时（极少见），退化为按行硬切。
    """
    if len(text.encode("utf-8")) <= limit:
        return [text]

    chunks: list[str] = []
    current: list[str] = []
    size = 0

    def flush() -> None:
        nonlocal current, size
        if current:
            chunks.append("\n".join(current).strip() + "\n")
        current, size = [], 0

    for line in text.splitlines():
        line_bytes = len(line.encode("utf-8")) + 1
        if size + line_bytes > limit:
            flush()
        current.append(line)
        size += line_bytes
    flush()
    return chunks or [text]
