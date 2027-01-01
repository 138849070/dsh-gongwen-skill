#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""build_index.py 的最小回归测试。

用法：python scripts/test_build_index.py

覆盖点：
1. HEAD_RE 必须收 # / ## / ### 三级——只收 ## 和 ### 时，# 区块不切分，
   区块内最后一个 ### 会吞掉后续所有行，索引行号越界失真。
2. 生成的 _目录.md 里每条记录的行号，必须精确指向原文该行的真实标题。
3. 缺少四件套的空目录不生成 _目录.md。
"""
from __future__ import annotations

import os
import re
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_index


def _read(path):
    with open(path, encoding="utf-8", errors="replace") as fh:
        return fh.read()


def _write(path, text):
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)


LINES = [
    "# 句式库：讲话稿",              # 1  h1
    "",                              # 2
    "> 引言行。",                     # 3
    "",                              # 4
    "## 一、标题句式",                # 5  h2
    "",                              # 6
    "1. 甲。",                        # 7
    "2. 乙。",                        # 8
    "",                              # 9
    "## 二、开头句式",                # 10 h2
    "",                              # 11
    "- 丙。",                         # 12
    "",                              # 13
    "---",                           # 14
    "",                              # 15
    "# 附五：机关工作方法模板",        # 16 h1
    "",                              # 17
    "## 标题",                        # 18 h2
    "",                              # 19
    "[对象] 的标题",                  # 20
    "",                              # 21
    "## 正文",                        # 22 h2
    "",                              # 23
    "### 一、表达能力",               # 24 h3
    "",                              # 25
    "内容一。",                       # 26
    "",                              # 27
    "### 二、办事能力",               # 28 h3
    "",                              # 29
    "内容二。",                       # 30
    "",                              # 31
    "# 子类D3、年轻干部座谈会千字发言",  # 32 h1
    "",                              # 33
    "## 甲小节",                      # 34 h2
    "",                              # 35
    "内容三。",                       # 36
]
SAMPLE = "\n".join(LINES) + "\n"
EXPECT = [
    # (level, title, start)
    (1, "句式库：讲话稿", 1),
    (2, "一、标题句式", 5),
    (2, "二、开头句式", 10),
    (1, "附五：机关工作方法模板", 16),
    (2, "标题", 18),
    (2, "正文", 22),
    (3, "一、表达能力", 24),
    (3, "二、办事能力", 28),
    (1, "子类D3、年轻干部座谈会千字发言", 32),
    (2, "甲小节", 34),
]


class BuildIndexRegressionTests(unittest.TestCase):
    def test_head_re_accepts_all_three_levels(self):
        self.assertTrue(build_index.HEAD_RE.match("# 附五：模板"))
        self.assertTrue(build_index.HEAD_RE.match("## 一、标题句式"))
        self.assertTrue(build_index.HEAD_RE.match("### 一、表达能力"))
        self.assertFalse(build_index.HEAD_RE.match("#### 四级不收"))
        self.assertFalse(build_index.HEAD_RE.match("#没有空格"))

    def test_scan_records_h1_and_splits_blocks(self):
        with tempfile.TemporaryDirectory() as td:
            p = os.path.join(td, "句式库.md")
            _write(p, SAMPLE)
            heads, total = build_index.scan(p)
        self.assertEqual(total, len(LINES))
        self.assertEqual([(lv, t, s) for lv, t, s, _ in heads], EXPECT)
        # h2 一、标题句式的结束行必须是下一节开始行减 1，而不是被后续 h3 吞掉
        end_of_first_h2 = heads[1][3]
        self.assertEqual(end_of_first_h2, 9)

    def test_generated_index_lines_point_to_real_headings(self):
        with tempfile.TemporaryDirectory() as td:
            sub = os.path.join(td, "讲话稿")
            os.makedirs(sub)
            src = os.path.join(sub, "句式库.md")
            _write(src, SAMPLE)
            build_index.build(td)
            idx_path = os.path.join(sub, "_目录.md")
            self.assertTrue(os.path.exists(idx_path))
            idx = _read(idx_path).splitlines()
            lines = _read(src).splitlines()

        checked = 0
        for line in idx:
            m = re.match(r"^\| (\d+)–(\d+) \| h(\d) \| (?:└ )?(.*?)\s*\|$", line)
            if not m:
                continue
            start, end, level, title = int(m.group(1)), int(m.group(2)), int(m.group(3)), m.group(4)
            actual = lines[start - 1]
            self.assertTrue(re.match(r"^#{%d}\s" % level, actual), f"行号 {start} 不是 h{level}：{actual}")
            self.assertIn(title, actual)
            self.assertGreaterEqual(end, start)
            self.assertLessEqual(end, len(lines))
            checked += 1
        self.assertEqual(checked, len(EXPECT))

    def test_empty_dir_is_skipped(self):
        with tempfile.TemporaryDirectory() as td:
            os.makedirs(os.path.join(td, "_单篇"))
            os.makedirs(os.path.join(td, "空目录"))
            written = build_index.build(td)
        self.assertEqual(written, [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
