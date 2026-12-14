#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""md2docx.py 的最小回归测试。

用法：python scripts/test_md2docx.py
"""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

from docx import Document

sys.path.insert(0, str(Path(__file__).resolve().parent))
import md2docx


class Md2DocxRegressionTests(unittest.TestCase):
    def convert_text(self, text: str, title: str | None = None) -> list[str]:
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "in.md"
            out = Path(tmp) / "out.docx"
            src.write_text(text, encoding="utf-8")
            md2docx.convert(
                src,
                out,
                title,
                None,
                None,
                None,
                md2docx.BODY_FONT_DEFAULT,
                md2docx.TITLE_FONT_DEFAULT,
            )
            return [p.text for p in Document(out).paragraphs]

    def test_plain_first_line_is_title(self):
        paras = self.convert_text("关于开展冬季安全生产检查的通知\n\n正文第一段。")
        self.assertEqual(paras[0], "关于开展冬季安全生产检查的通知")
        self.assertEqual(paras.count("关于开展冬季安全生产检查的通知"), 1)

    def test_explicit_title_skips_same_markdown_first_line(self):
        paras = self.convert_text("# 关于开展冬季安全生产检查的通知\n\n正文第一段。", "关于开展冬季安全生产检查的通知")
        self.assertEqual(paras[0], "关于开展冬季安全生产检查的通知")
        self.assertEqual(paras.count("关于开展冬季安全生产检查的通知"), 1)
        self.assertNotIn("#", "\n".join(paras))

    def test_level_two_to_six_markdown_titles(self):
        for level in range(2, 7):
            with self.subTest(level=level):
                paras = self.convert_text(f"{'#' * level} 关于测试的通知\n\n正文第一段。")
                self.assertEqual(paras[0], "关于测试的通知")
                self.assertEqual(paras.count("关于测试的通知"), 1)
                self.assertNotIn("#", "\n".join(paras))

    def test_markdown_heading_in_body_is_stripped(self):
        paras = self.convert_text("关于测试的通知\n\n## 一、总体要求\n\n正文第一段。")
        self.assertEqual(paras[1], "一、总体要求")
        self.assertNotIn("#", "\n".join(paras))


if __name__ == "__main__":
    unittest.main(verbosity=2)
