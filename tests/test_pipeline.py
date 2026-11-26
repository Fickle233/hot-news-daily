"""pipeline 单测：去重、过滤、打分、分栏。

运行：python -m unittest discover -s tests -v
"""

from __future__ import annotations

import unittest

from hotnews import pipeline
from hotnews.models import NewsItem


def item(title: str, source: str = "weibo", platform: str = "微博热搜",
         rank: int | None = 1, heat: str = "") -> NewsItem:
    return NewsItem(title=title, source=source, platform=platform, rank=rank, heat=heat)


class TestNormalize(unittest.TestCase):
    def test_strip_punctuation_and_space(self):
        self.assertEqual(pipeline.normalize("武大 教师，被免职！"), "武大教师被免职")

    def test_lowercase_latin(self):
        self.assertEqual(pipeline.normalize("OpenAI Releases GPT"), "openaireleasesgpt")

    def test_fullwidth_normalized(self):
        self.assertEqual(pipeline.normalize("ＡＢＣ测试"), "abc测试")


class TestSimilar(unittest.TestCase):
    def test_truncated_title_matches(self):
        a = pipeline.normalize("武大教师曾某某被举报事件调查结果")
        b = pipeline.normalize("武大教师曾某某被举报事件调查结果公布")
        self.assertTrue(pipeline.similar(a, b))

    def test_unrelated_not_matching(self):
        a = pipeline.normalize("现货黄金跌破3500美元")
        b = pipeline.normalize("神舟二十四号乘组公布")
        self.assertFalse(pipeline.similar(a, b))

    def test_length_guard(self):
        self.assertFalse(pipeline.similar("金价", "金价创一年新低并引发市场连锁反应"))


class TestDedupe(unittest.TestCase):
    def test_same_event_across_sources_merged(self):
        items = [
            item("武大教师曾某某被举报事件调查结果", source="weibo", platform="微博热搜"),
            item("武大通报：教师曾某某被免职", source="cn-news", platform="百度热搜"),
            item("董明珠称汽车行业有老鼠", source="weibo", platform="微博热搜"),
        ]
        merged = pipeline.dedupe(items)
        self.assertEqual(len(merged), 2)
        wuda = [m for m in merged if "武大" in m.title][0]
        self.assertEqual(wuda.consensus, 2)
        self.assertEqual(wuda.sources_seen, ["cn-news", "weibo"])

    def test_unrelated_kept_separate(self):
        items = [
            item("现货黄金跌破3500美元创一年多新低"),
            item("英伟达两月蒸发近3万亿美元"),
            item("神舟二十四号乘组公布"),
        ]
        self.assertEqual(len(pipeline.dedupe(items)), 3)

    def test_english_titles_not_merged_by_bigrams(self):
        items = [
            item("Leading China Property Developer Reports Huge Loss", source="world-rss",
                 platform="WSJ"),
            item("China Property Prices Fall Again in November", source="world-rss",
                 platform="WSJ"),
        ]
        self.assertEqual(len(pipeline.dedupe(items)), 2)


class TestFilter(unittest.TestCase):
    def setUp(self):
        self.flt = pipeline.Filter({
            "exclude": [
                {"pattern": "恋情|官宣|生图", "reason": "娱乐八卦"},
                {"pattern": "^(点赞|致敬)", "reason": "宣传口号"},
            ],
            "exclude_exceptions": ["国家队"],
            "boost": [{"pattern": "火灾|地震", "weight": 0.9}],
            "market_pattern": "金价|股市",
        })

    def test_entertainment_excluded(self):
        self.assertTrue(self.flt.is_excluded("某明星官宣恋情")[0])

    def test_slogan_excluded(self):
        self.assertTrue(self.flt.is_excluded("点赞长春大冬会")[0])

    def test_exception_overrides_exclude(self):
        # 标题命中「恋情」但同时是国家队赛事，应保留
        self.assertFalse(self.flt.is_excluded("国家队官宣恋情？不实")[0])

    def test_boost_applied(self):
        self.assertAlmostEqual(self.flt.boost_score("某地发生火灾"), 0.9)
        self.assertEqual(self.flt.boost_score("某公司发布新品"), 0.0)

    def test_market_detection(self):
        self.assertTrue(self.flt.is_market("金价创新高"))
        self.assertFalse(self.flt.is_market("神舟升空"))


class TestScoreAndReport(unittest.TestCase):
    def _pool(self):
        weights = {"weibo": 1.1, "world-rss": 1.3, "hn": 1.0}
        items = [
            item("跨源热点", source="weibo", platform="微博热搜", rank=1),
            item("跨源热点事件通报", source="world-rss", platform="BBC", rank=1),
            item("微博独家", source="weibo", platform="微博热搜", rank=2),
            item("微博第二", source="weibo", platform="微博热搜", rank=3),
            item("微博第三", source="weibo", platform="微博热搜", rank=4),
            item("微博第四", source="weibo", platform="微博热搜", rank=5),
        ]
        merged = pipeline.dedupe(items)
        flt = pipeline.Filter({})
        pipeline.score(merged, weights, flt)
        return merged, flt

    def test_consensus_raises_score(self):
        merged, _ = self._pool()
        top = max(merged, key=lambda x: x.score)
        self.assertGreaterEqual(top.consensus, 2)

    def test_report_sections_exclusive(self):
        merged, flt = self._pool()
        report = pipeline.build_report(
            merged, date="2026-11-27", timezone="Pacific/Auckland",
            limits={"mustknow": 3, "domestic": 5}, flt=flt,
        )
        ids = [id(i) for sec in report.sections.values() for i in sec]
        self.assertEqual(len(ids), len(set(ids)), "条目不能同时出现在两个栏目")

    def test_per_platform_cap(self):
        merged, flt = self._pool()
        report = pipeline.build_report(
            merged, date="2026-11-27", timezone="Pacific/Auckland",
            limits={"mustknow": 5, "mustknow_per_platform": 2}, flt=flt,
        )
        platforms = [i.platform for i in report.section("mustknow")]
        self.assertLessEqual(platforms.count("微博热搜"), 2)


if __name__ == "__main__":
    unittest.main()
