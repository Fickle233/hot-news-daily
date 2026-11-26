"""命令行入口。

典型用法：

    python main.py                    # 抓取 -> 生成 -> 推送
    python main.py --dry-run          # 只生成不推送
    python main.py --only weibo,hn    # 只跑指定源，调试用
    python main.py --via webhook      # 走群机器人推送
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from . import interpret, pipeline
from .fetchers import build
from .push import wecom as push_wecom
from .render import html as render_html
from .render import markdown as render_md
from .render import wecom as render_wecom

log = logging.getLogger("hotnews")

ROOT = Path(__file__).resolve().parent.parent


def load_json(path: Path) -> dict:
    with path.open(encoding="utf-8") as fh:
        return json.load(fh)


def setup_logging(verbose: bool) -> None:
    logging.basicConfig(
        level=logging.DEBUG if verbose else logging.INFO,
        format="%(asctime)s %(levelname)-7s %(name)s: %(message)s",
        datefmt="%H:%M:%S",
    )


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description="全球热点日报生成器")
    p.add_argument("--config", default="config/sources.json", help="数据源配置")
    p.add_argument("--filters", default="config/filters.json", help="筛选规则配置")
    p.add_argument("--out-dir", default="output", help="输出目录")
    p.add_argument("--date", default=None, help="覆盖日期（YYYY-MM-DD），默认按配置时区取当天")
    p.add_argument("--only", default=None, help="只跑指定源，逗号分隔，如 weibo,hn")
    p.add_argument("--limit", type=int, default=None, help="覆盖 total 条数上限")
    p.add_argument("--dry-run", action="store_true", help="只生成文件，不推送")
    p.add_argument("--via", default="auto", choices=["auto", "webhook", "cli"], help="推送通道")
    p.add_argument("--no-enrich", action="store_true", help="禁用 LLM 增强")
    p.add_argument("-v", "--verbose", action="store_true")
    return p.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    setup_logging(args.verbose)

    config_path = Path(args.config)
    if not config_path.is_absolute():
        config_path = ROOT / config_path
    config = load_json(config_path)

    filters_path = Path(args.filters)
    if not filters_path.is_absolute():
        filters_path = ROOT / filters_path
    rules = load_json(filters_path) if filters_path.exists() else {}

    tz = ZoneInfo(config.get("timezone", "Pacific/Auckland"))
    date = args.date or datetime.now(tz).strftime("%Y-%m-%d")

    # ---------- 1. 抓取 ----------
    fetchers = build(config)
    if args.only:
        wanted = {s.strip() for s in args.only.split(",") if s.strip()}
        fetchers = [f for f in fetchers if f.id in wanted]
        if not fetchers:
            log.error("--only 没有匹配到任何源，可选：%s",
                      ", ".join(e["id"] for e in config.get("sources", [])))
            return 2

    raw = []
    for fetcher in fetchers:
        items = fetcher.run()
        if not items:
            log.warning("源 %s 无数据，继续其它源", fetcher.id)
        raw.extend(items)
    if not raw:
        log.error("所有源都没有抓到数据，请检查网络或页面结构")
        return 1
    log.info("原始条目 %d 条", len(raw))

    # ---------- 2. 清洗 / 去重 / 过滤 / 打分 ----------
    flt = pipeline.Filter(rules)
    stopwords = pipeline.DEFAULT_STOPWORDS | set(rules.get("dedupe_stopwords", []))
    merged = pipeline.dedupe(raw, stopwords=stopwords)
    kept, dropped = pipeline.apply_filter(merged, flt)
    weights = {f.id: f.weight for f in fetchers}
    pipeline.score(kept, weights, flt)
    log.info("去重后 %d 条，过滤掉 %d 条", len(merged), len(dropped))
    for title, reason in dropped[:5]:
        log.debug("剔除（%s）：%s", reason, title)

    limits = dict(config.get("output", {}).get("limits", {}))
    if args.limit:
        limits["mustknow"] = min(limits.get("mustknow", 10), args.limit)

    report = pipeline.build_report(
        kept, date=date, timezone=config.get("timezone", "Pacific/Auckland"),
        limits=limits, flt=flt,
    )
    report.meta["stats"] = pipeline.stats(kept)
    report.meta["generated_at"] = datetime.now(tz).strftime("%Y-%m-%d %H:%M %Z")

    # ---------- 3. 可选的编辑增强 ----------
    if not args.no_enrich:
        report = interpret.enrich(report)
    summary = report.meta.get("summary") or interpret.heuristic_summary(report)

    # ---------- 4. 渲染落盘 ----------
    out_dir = Path(args.out_dir)
    if not out_dir.is_absolute():
        out_dir = ROOT / out_dir
    out_dir.mkdir(parents=True, exist_ok=True)

    md_text = render_md.render(report, summary)
    html_text = render_html.render(report, summary)
    wecom_text = render_wecom.render(report, summary)

    paths = {
        "md": out_dir / f"{date}-热点日报.md",
        "html": out_dir / f"{date}-热点日报.html",
        "wecom": out_dir / f"{date}-企业微信版.md",
    }
    paths["md"].write_text(md_text, encoding="utf-8")
    paths["html"].write_text(html_text, encoding="utf-8")
    paths["wecom"].write_text(wecom_text, encoding="utf-8")

    for name, path in paths.items():
        size = path.stat().st_size
        log.info("已生成 %-5s %s（%d 字节）", name, path.name, size)

    # ---------- 5. 推送前自检 ----------
    problems = render_wecom.validate(wecom_text)
    if problems:
        for p in problems:
            log.error("企业微信版自检未通过：%s", p)
        log.error("已生成文件但拒绝推送，请先修复排版问题")
        return 3

    if args.dry_run:
        log.info("dry-run：跳过推送")
        return 0

    # ---------- 6. 推送 ----------
    chunks = render_wecom.split(wecom_text)
    log.info("分为 %d 段推送", len(chunks))
    sent = push_wecom.send(chunks, via=args.via)
    if sent == 0:
        log.error("推送失败，文件已生成在 %s", out_dir)
        return 4
    log.info("推送完成 %d/%d 段", sent, len(chunks))
    return 0


if __name__ == "__main__":
    sys.exit(main())
