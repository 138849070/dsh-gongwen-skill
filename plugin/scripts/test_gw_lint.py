#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""gw_lint.py 的常用规则最小回归测试。

用法：python scripts/test_gw_lint.py
"""
from __future__ import annotations

import argparse
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gw_lint


def make_args(**overrides):
    values = dict(
        file="sample.md",
        doc_type=None,
        mode="draft",
        json=False,
        rule=[],
        checks=None,
        banned=None,
        allow=[],
        baseline=None,
    )
    values.update(overrides)
    return argparse.Namespace(**values)


class GwLintRegressionTests(unittest.TestCase):
    def test_title_infers_doc_type(self):
        doc_type, source = gw_lint.parse_doc_type("关于开展安全生产检查的通知\n\n各有关单位：", None)
        self.assertEqual(doc_type, "通知")
        self.assertEqual(source, "标题推断")

    def test_placeholder_severity_changes_in_release(self):
        text = "关于开展安全生产检查的通知\n\n请各单位【待补】报送材料。"
        draft = gw_lint.lint(text, make_args(checks="plh", mode="draft"))
        release = gw_lint.lint(text, make_args(checks="plh", mode="release"))
        self.assertEqual([(i["id"], i["level"]) for i in draft["issues"]], [("PLH-001", "P2")])
        self.assertEqual([(i["id"], i["level"]) for i in release["issues"]], [("PLH-001", "P1")])

    def test_body_verify_marker_is_reported_but_note_is_not(self):
        text = "关于开展安全生产检查的通知\n\n请各单位【待核实】后报送。\n\n起草说明\n\n【待核实】待核。"
        result = gw_lint.lint(text, make_args(checks="plh"))
        self.assertEqual([(i["id"], i["level"]) for i in result["issues"]], [("PLH-002", "P1")])
        self.assertEqual(result["markers"], {"待补": 0, "待核实": 2})

    def test_residue_only_checks_body_not_draft_notes(self):
        text = "关于开展安全生产检查的通知\n\n材料仅供参考。\n\n起草说明\n\n本稿仅供参考。"
        result = gw_lint.lint(text, make_args(checks="res"))
        self.assertEqual([(i["id"], i["level"], i["line"]) for i in result["issues"]],
                         [("RES-001", "P0", 3)])

    def test_strong_evaluation_needs_same_sentence_evidence(self):
        no_evidence = gw_lint.rule_style([(1, "本年度工作成效显著。")], 300, "报告", None)
        with_evidence = gw_lint.rule_style([(1, "本年度工作成效显著，同比增长12%。")], 300, "报告", None)
        self.assertEqual([i.id for i in no_evidence], ["EVD-001"])
        self.assertFalse(any(i.id == "EVD-001" for i in with_evidence))

    def test_allow_downgrades_rule_to_p2(self):
        text = "关于开展安全生产检查的通知\n\n材料仅供参考。"
        result = gw_lint.lint(text, make_args(checks="res", allow=["RES-001"]))
        self.assertEqual(result["issues"][0]["level"], "P2")
        self.assertIn("按本单位制度保留", result["issues"][0]["message"])

    def test_half_punctuation_only_reported_in_release(self):
        text = "关于开展安全生产检查的通知\n\n请对照模板,逐项填报。"
        draft = gw_lint.lint(text, make_args(checks="fmt", mode="draft"))
        release = gw_lint.lint(text, make_args(checks="fmt", mode="release"))
        self.assertFalse(any(i["id"] == "FMT-003" for i in draft["issues"]))
        self.assertTrue(any(i["id"] == "FMT-003" for i in release["issues"]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
