"""pipeline：清洗 -> 去重 -> 过滤 -> 打分 -> 分栏。

这一层是纯函数式的，不碰网络也不碰文件，因此可以完整单测。
"""

from __future__ import annotations

import re
import unicodedata
from collections import defaultdict
from difflib import SequenceMatcher

from .models import NewsItem, Report

# 归一化时剔除的字符：标点、符号、空白
_STRIP_RE = re.compile(r"[\s\u3000·・｜|、，。！？：；“”‘’（）()\[\]【】《》\"'`~!@#$%^&*_+=\-—–/\\<>,.?:;]+")


def normalize(title: str) -> str:
    """把标题压成可比较的骨架。

    中文没有词边界，用「去标点 + 去空白 + 小写」后的字符序列做相似度，
    比分词更稳，也不引入额外依赖。
    """
    text = unicodedata.normalize("NFKC", title or "")
    text = _STRIP_RE.sub("", text)
    return text.lower()


def similar(a: str, b: str, threshold: float = 0.82) -> bool:
    """两条标题是否指同一件事。

    先做长度粗筛（差一倍以上必然不是同一条），再算字符级相似度。
    """
    if not a or not b:
        return False
    if a == b:
        return True
    short, long = sorted((len(a), len(b)))
    if short == 0 or short / long < 0.55:
        return False
    if a in b or b in a:  # 一条是另一条的子串（标题被截断很常见）
        return True
    return SequenceMatcher(None, a, b).ratio() >= threshold


# 实体词匹配的默认停用词：高频通用词会把无关新闻串成一条，必须排除
DEFAULT_STOPWORDS: set[str] = {
    "中国", "美国", "全球", "世界", "今日", "昨天", "消息", "记者", "报道", "新闻",
    "事件", "通报", "回应", "官方", "网友", "如何", "什么", "为什么", "可以", "已经",
    "公司", "市场", "经济", "政治", "政府", "国家", "城市", "地区", "发布", "宣布",
    "表示", "认为", "认为", "进行", "出现", "发生", "今年", "去年", "明年", "今天",
    "我们", "他们", "自己", "这个", "那个", "一个", "两个", "第一", "最大", "最新",
    "视频", "图片", "现场", "情况", "问题", "方面", "工作", "发展", "建设", "重要",
    "书记", "市长", "总统", "总理", "部长", "主席", "主任", "教授", "大学", "学生",
}


class Filter:
    """关键词黑白名单。

    微博/抖音热榜里娱乐与常规体育赛果占比经常超过六成，
    不过滤这份日报就退化成娱乐榜。
    """

    def __init__(self, rules: dict) -> None:
        self.exclude = [
            (re.compile(r["pattern"]), r.get("reason", "排除规则"))
            for r in rules.get("exclude", [])
        ]
        self.exceptions = [re.compile(p) for p in rules.get("exclude_exceptions", [])]
        self.boost = [
            (re.compile(b["pattern"]), float(b.get("weight", 0.5)))
            for b in rules.get("boost", [])
        ]
        self.market = re.compile(rules.get("market_pattern", r"$^"))

    def is_excluded(self, title: str) -> tuple[bool, str]:
        if any(p.search(title) for p in self.exceptions):
            return False, ""
        for pattern, reason in self.exclude:
            if pattern.search(title):
                return True, reason
        return False, ""

    def boost_score(self, title: str) -> float:
        return sum(w for pattern, w in self.boost if pattern.search(title))

    def is_market(self, title: str) -> bool:
        return bool(self.market.search(title))


def _bigrams(text: str) -> set[str]:
    return {text[i: i + 2] for i in range(len(text) - 1)}


def dice(a: str, b: str) -> float:
    """字符二元组的 Dice 系数，对中文短标题比编辑距离更稳。"""
    if not a or not b:
        return 0.0
    sa, sb = _bigrams(a), _bigrams(b)
    if not sa or not sb:
        return 0.0
    return 2 * len(sa & sb) / (len(sa) + len(sb))


def dedupe(items: list[NewsItem], threshold: float = 0.82, stopwords: set[str] | None = None) -> list[NewsItem]:
    """跨源合并同一条新闻，并统计「几个源同时报了」。

    中文标题的难点是同一件事的写法差别极大：
    「武大教师曾某某被举报事件调查结果」和「遭举报的武大女教授已被免职」
    字面相似度极低，编辑距离判不出来。所以用双判据：

    1. **字面**：SequenceMatcher 相似度（抓同一标题的不同截断/标点）；
    2. **稀有实体词**：在全量标题里出现 2~4 次的 2-5 字片段，
       且不在停用词表里——这类片段通常是机构名、人名、事件代号。

    两条任一命中即合并。停用词表在 config/filters.json 的
    ``dedupe_stopwords``，可按自己的领域调整。
    """
    if stopwords is None:
        stopwords = DEFAULT_STOPWORDS

    for item in items:
        item.norm = item.norm or normalize(item.title)

    norms = [i.norm for i in items]

    # 统计候选实体片段的出现次数
    freq: dict[str, int] = defaultdict(int)
    for text in norms:
        seen: set[str] = set()
        for n in (2, 3, 4, 5):
            for i in range(len(text) - n + 1):
                gram = text[i: i + n]
                if gram in stopwords or gram.isdigit():
                    continue
                seen.add(gram)
        for gram in seen:
            freq[gram] += 1
    rare = {g for g, c in freq.items() if 2 <= c <= 4}

    parent = list(range(len(items)))

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a: int, b: int) -> None:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    for i in range(len(items)):
        for j in range(i + 1, len(items)):
            if _same_story(norms[i], norms[j], rare, threshold):
                union(i, j)

    groups: dict[int, list[NewsItem]] = defaultdict(list)
    for idx, item in enumerate(items):
        groups[find(idx)].append(item)

    merged: list[NewsItem] = []
    for cluster in groups.values():
        # 代表条：优先保留信息更全的（有链接、标题更长）
        cluster.sort(key=lambda x: (bool(x.url), len(x.title)), reverse=True)
        head = cluster[0]
        head.sources_seen = sorted({c.source for c in cluster})
        head.consensus = len(head.sources_seen)
        if head.consensus > 1:
            heats = [c.heat for c in cluster if c.heat]
            if heats:
                head.heat = "；".join(dict.fromkeys(heats))[:40]
        merged.append(head)
    return merged


def _rare_overlap(a: str, b: str, rare: set[str]) -> set[str]:
    """两条标题共享的稀有片段（取最长，避免 2 字片段误判）。"""
    shared: set[str] = set()
    short, long_ = (a, b) if len(a) <= len(b) else (b, a)
    for n in (5, 4, 3, 2):
        for i in range(len(short) - n + 1):
            gram = short[i: i + n]
            if gram in rare and gram in long_:
                shared.add(gram)
        if shared:
            break   # 有更长的匹配就不再退回短片段
    return shared


CJK_RE = re.compile(r"[\u4e00-\u9fff]")
LATIN_WORD_RE = re.compile(r"[a-z]{4,}")
EN_STOP = {
    "that", "this", "with", "from", "have", "will", "been", "were", "they",
    "their", "after", "over", "into", "says", "said", "amid", "what", "when",
    "more", "than", "about", "could", "would", "should", "there", "these",
}


def _token_jaccard(a: str, b: str) -> float:
    """英文标题用实词集合重合度，字符二元组对英文没有意义。"""
    ta = set(LATIN_WORD_RE.findall(a)) - EN_STOP
    tb = set(LATIN_WORD_RE.findall(b)) - EN_STOP
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / len(ta | tb)


def _same_story(a: str, b: str, rare: set[str], threshold: float) -> bool:
    """判断两条归一化标题是否同一件事。

    阈值刻意偏保守：把两条无关新闻合成一条，比漏合并更糟——
    读者会看到一条逻辑不通的「必看」。
    """
    if not a or not b:
        return False
    if similar(a, b, threshold):
        return True
    if CJK_RE.search(a) or CJK_RE.search(b):
        if dice(a, b) >= 0.45:
            return True
        shared = _rare_overlap(a, b, rare)
        # 3 字以上的稀有片段基本就是机构名/人名/事件代号
        return any(len(g) >= 3 for g in shared)
    return _token_jaccard(a, b) >= 0.6


def score(items: list[NewsItem], weights: dict[str, float], flt: "Filter | None" = None) -> None:
    """打分：来源权重 + 榜内名次 + 跨源共识 + 事件类型加权。"""
    for item in items:
        base = weights.get(item.source, 1.0)
        rank_bonus = 0.0
        if item.rank:
            rank_bonus = max(0.0, (21 - item.rank)) / 20.0      # 第 1 名 1.0 分
        consensus_bonus = (item.consensus - 1) * 1.2
        type_bonus = flt.boost_score(item.title) if flt else 0.0
        item.score = base + rank_bonus + consensus_bonus + type_bonus


def apply_filter(items: list[NewsItem], flt: Filter) -> tuple[list[NewsItem], list[tuple[str, str]]]:
    """返回 (保留条目, 被剔除条目清单)。剔除清单用于审计，不写进日报。"""
    kept: list[NewsItem] = []
    dropped: list[tuple[str, str]] = []
    for item in items:
        excluded, reason = flt.is_excluded(item.title)
        if excluded:
            dropped.append((item.title, reason))
            continue
        kept.append(item)
    return kept, dropped


def build_report(
    items: list[NewsItem],
    *,
    date: str,
    timezone: str,
    limits: dict[str, int],
    flt: Filter,
    section_titles: dict[str, str] | None = None,
) -> Report:
    """把已打分的条目切到各栏目。"""
    limits = limits or {}
    report = Report(date=date, timezone=timezone)

    pool = sorted(items, key=lambda x: x.score, reverse=True)

    # 1) 今日必看：优先跨源共识，其次纯分数；同一平台最多占 3 条，
    #    否则微博热搜会霸占整屏（它的体感分本来就高）
    target = limits.get("mustknow", 10)
    per_platform = int(limits.get("mustknow_per_platform", 3))
    counter: dict[str, int] = defaultdict(int)
    must: list[NewsItem] = []

    def pick(limit_per_platform: int | None) -> None:
        for item in pool:
            if len(must) >= target:
                return
            if item in must:
                continue
            if limit_per_platform is not None and counter[item.platform] >= limit_per_platform:
                continue
            must.append(item)
            counter[item.platform] += 1

    ranked = sorted(pool, key=lambda x: (x.consensus >= 2, x.score), reverse=True)
    pool = ranked
    pick(per_platform)
    if len(must) < target:      # 平台太集中时放宽，保证条数
        pick(None)
    report.sections["mustknow"] = must

    used = {id(i) for i in must}

    def take(predicate, key: str, n: int) -> list[NewsItem]:
        out = []
        for item in pool:
            if len(out) >= n:
                break
            if id(item) in used:
                continue
            if predicate(item):
                out.append(item)
                used.add(id(item))
        return out

    report.sections["domestic"] = take(lambda i: i.tier == "国内", "domestic", limits.get("domestic", 8))
    report.sections["world"] = take(lambda i: i.tier == "海外" and i.source != "x-trends", "world", limits.get("world", 6))
    report.sections["tech"] = take(lambda i: i.tier == "科技", "tech", limits.get("tech", 6))
    report.sections["market"] = take(lambda i: flt.is_market(i.title), "market", limits.get("market", 5))
    report.sections["xtrend"] = take(lambda i: i.source == "x-trends", "xtrend", limits.get("xtrend", 8))

    report.meta["section_titles"] = section_titles or {}
    return report


def stats(items: list[NewsItem]) -> dict[str, int]:
    """按来源统计条数，用于日报脚注与自检。"""
    counter: dict[str, int] = defaultdict(int)
    for item in items:
        counter[item.platform or item.source] += 1
    return dict(sorted(counter.items(), key=lambda kv: kv[1], reverse=True))
