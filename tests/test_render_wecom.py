"""企业微信渲染单测：三个坑（表格、行首 #、字节上限）逐个验证。"""

from __future__ import annotations

import unittest

from hotnews import pipeline
from hotnews.models import NewsItem, Report
from hotnews.render import wecom


class TestSanitize(unittest.TestCase):
    def test_hashtag_wrapped_in_code(self):
        out = wecom.sanitize("今天 #SPOMUN 上榜了")
        self.assertIn("`#SPOMUN`", out)

    def test_leading_hash_line_demoted(self):
        out = wecom.sanitize("#Thanksgiving · #JordanLove")
        self.assertFalse(out.lstrip().startswith("#"), "行首 # 会被当成标题吞掉")

    def test_blockquote_stripped(self):
        out = wecom.sanitize("> 本周硬新闻占比低")
        self.assertIn("本周硬新闻占比低", out)
        self.assertFalse(out.startswith(">"))

    def test_section_heading_kept(self):
        out = wecom.sanitize("## 一、今日必看")
        self.assertTrue(out.startswith("## "))

    def test_table_rows_dropped(self):
        out = wecom.sanitize("| a | b |\n|---|---|\n| 1 | 2 |")
        self.assertNotIn("|", out)

    def test_backtick_content_untouched(self):
        out = wecom.sanitize("标签 `#Signal` 不要在内部再包一层")
        self.assertEqual(out.count("`"), 2)


class TestValidate(unittest.TestCase):
    def test_detects_bad_line(self):
        problems = wecom.validate("#NotAHeading")
        self.assertTrue(any("开头" in p for p in problems))

    def test_detects_table(self):
        problems = wecom.validate("| a | b |")
        self.assertTrue(any("表格" in p for p in problems))

    def test_clean_text_passes(self):
        self.assertEqual(wecom.validate("## 标题\n普通正文 `#tag`"), [])


class TestSplit(unittest.TestCase):
    def _long_text(self, sections: int = 12) -> str:
        body = []
        for i in range(sections):
            body.append(f"## 第 {i} 节")
            for j in range(30):
                body.append(f"- 第 {i} 节第 {j} 条新闻标题，包含一些中文用来凑字节数")
        return "\n".join(body)

    def test_short_text_single_chunk(self):
        self.assertEqual(len(wecom.split("## 标题\n内容")), 1)

    def test_long_text_split_under_limit(self):
        chunks = wecom.split(self._long_text())
        self.assertGreater(len(chunks), 1)
        for chunk in chunks:
            self.assertLessEqual(len(chunk.encode("utf-8")), wecom.SAFE_BYTES)

    def test_no_content_lost(self):
        text = self._long_text(6)
        joined = "".join(wecom.split(text))
        for line in text.splitlines():
            self.assertIn(line, joined)


class TestRenderReport(unittest.TestCase):
    def _report(self) -> Report:
        report = Report(date="2026-11-27", timezone="Pacific/Auckland")
        report.sections["mustknow"] = [
            NewsItem(title="某地发生火灾", source="weibo", platform="微博热搜",
                     url="https://example.com/a", heat="100万", note="已扑灭"),
        ]
        report.sections["xtrend"] = [
            NewsItem(title="#SPOMUN", source="x-trends", platform="X 全球",
                     url="https://example.com/b"),
        ]
        report.meta["stats"] = {"微博热搜": 1}
        return report

    def test_render_passes_validation(self):
        text = wecom.render(self._report(), summary="一句话总结")
        self.assertEqual(wecom.validate(text), [])

    def test_links_preserved(self):
        text = wecom.render(self._report())
        self.assertIn("(https://example.com/a)", text)
        # 链接标签里的 # 不能包反引号，否则链接会失效
        self.assertIn("[#SPOMUN](https://example.com/b)", text)

    def test_bare_hashtag_escaped(self):
        out = wecom.sanitize("1. 今日热门 #SPOMUN 讨论热烈")
        self.assertIn("`#SPOMUN`", out)

    def test_note_included(self):
        text = wecom.render(self._report())
        self.assertIn("已扑灭", text)


if __name__ == "__main__":
    unittest.main()
