#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""gw_lint.py 的常用规则最小回归测试。

用法：python scripts/test_gw_lint.py
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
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

    def test_structure_level_jump_is_reported(self):
        ordered = [(1, "一、总体要求"), (2, "（一）主要任务"),
                   (3, "1. 工作措施"), (4, "（1）具体安排")]
        jumped = [(1, "一、总体要求"), (2, "1. 工作措施")]
        self.assertEqual(gw_lint.rule_structure(ordered), [])
        self.assertEqual([(i.id, i.level, i.line) for i in gw_lint.rule_structure(jumped)],
                         [("STR-001", "P1", 2)])

    def test_element_missing_recipient_colon_and_date(self):
        lines = [(1, "关于开展安全生产检查的通知"), (2, "各有关单位"), (3, "请报送材料。")]
        issues = gw_lint.rule_elements(lines, "通知")
        self.assertEqual([(i.id, i.level) for i in issues],
                         [("ELM-001", "P1"), ("ELM-003", "P2")])

    def test_qingshi_ending_required_and_date_accepted(self):
        lines = [(1, "关于申请经费的请示"), (2, "市财政局："), (3, "请拨付经费。"),
                 (4, "2026年12月16日")]
        self.assertEqual([i.id for i in gw_lint.rule_elements(lines, "请示")], ["ELM-002"])
        self.assertEqual(gw_lint.rule_elements(lines + [(5, "妥否，请批示。")], "请示"), [])

    def test_mobile_requires_digit_boundaries(self):
        hit = gw_lint.rule_privacy([(1, "联系电话：" + "139" + "0000" + "0000")])
        long_number = gw_lint.rule_privacy([(1, "订单号：1380013800012")])
        self.assertEqual([(i.id, i.level) for i in hit], [("PRV-001", "P1")])
        self.assertEqual(long_number, [])

    def test_id_card_is_prv002_not_mobile(self):
        issues = gw_lint.rule_privacy([(1, "身份证号：110101199001011234")])
        self.assertEqual([(i.id, i.level) for i in issues], [("PRV-002", "P0")])

    def test_privacy_suspected_name(self):
        issues = gw_lint.rule_privacy([(1, "联系人：" + "张三" + "，请于今日报送。")])
        self.assertEqual([(i.id, i.level) for i in issues], [("PRV-003", "P2")])

    def test_secret_marks_are_reported_without_crash(self):
        issues = gw_lint.rule_secret("机密★\n内部资料\n保密纪律")
        self.assertEqual([(i.id, i.level, i.line) for i in issues],
                         [("SEC-001", "P0", 1), ("SEC-002", "P0", 2)])

    def test_mobile_and_id_card_same_line_report_both(self):
        line = "联系电话：" + "139" + "0000" + "0000" + "，身份证号：110101199001011234"
        issues = gw_lint.rule_privacy([(1, line)])
        self.assertEqual([(i.id, i.level) for i in issues],
                         [("PRV-001", "P1"), ("PRV-002", "P0")])

    def test_doc_number_half_brackets_and_heading_period_are_fmt001_002(self):
        text = "关于开展安全生产检查的通知\n\n请按（2026）12号文件执行。\n\n一、总体要求。\n"
        result = gw_lint.lint(text, make_args(checks="fmt"))
        self.assertEqual([i["id"] for i in result["issues"]], ["FMT-001", "FMT-002"])
        good = "关于开展安全生产检查的通知\n\n请按〔2026〕12号文件执行。\n\n一、总体要求\n"
        self.assertEqual(gw_lint.lint(good, make_args(checks="fmt"))["issues"], [])

    def test_format_rules_only_check_body_not_draft_notes(self):
        text = (
            "关于开展安全生产检查的通知\n\n正文干净。\n\n起草说明\n\n"
            "一、示例标题。\n请对照模板,逐项填报。"
        )
        result = gw_lint.lint(text, make_args(checks="fmt", mode="release"))
        self.assertEqual(result["issues"], [])

    def test_duplicate_adjacent_paragraph_reported(self):
        body = "第一段内容。\n\n第一段内容。\n\n第二段内容。"
        issues = gw_lint.rule_duplicate(body)
        self.assertEqual([(i.id, i.level, i.line) for i in issues],
                         [("DUP-001", "P2", 0)])

    def test_banned_terms_load_and_report_by_level(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / "banned.txt"
            path.write_text("# 注释\n形式主义 禁用 力戒形式主义\n进一步 慎用 结合实际\n", encoding="utf-8")
            terms = gw_lint.load_banned(path)
            issues = gw_lint.rule_banned([(1, "杜绝形式主义。"), (2, "进一步细化措施。")], terms)
        self.assertEqual([(i.id, i.level, i.line) for i in issues],
                         [("BAN-001", "P1", 1), ("BAN-002", "P2", 2)])
        self.assertEqual(issues[0].suggestion, "力戒形式主义")

    def test_baseline_flags_volume_and_short_sentences(self):
        baseline = {"source": "测试基线", "groups": {"通知": {"n": 20,
                    "chars": {"p10": 1000, "p90": 2000},
                    "sent_len": {"p10": 30, "p90": 50}}}}
        short = gw_lint.rule_baseline(100, [(1, "短。")], baseline, "通知")
        long = gw_lint.rule_baseline(5000, [(1, "短。")], baseline, "通知")
        self.assertEqual([i.id for i in short], ["BSL-001"])
        self.assertIn("明显短于", short[0].message)
        self.assertEqual([i.id for i in long], ["BSL-001"])
        self.assertIn("明显长于", long[0].message)
        sentences = "这是一个用于测试基线均句长的短句子。" * 6
        issue = gw_lint.rule_baseline(800, [(1, sentences)], baseline, "通知")
        self.assertEqual([i.id for i in issue], ["BSL-002"])

    def test_mask_placeholder_is_plh003(self):
        lines = [(1, "请XX市按要求报送。")]
        draft = gw_lint.rule_placeholder(lines, lines, "draft", "通知")[0]
        release = gw_lint.rule_placeholder(lines, lines, "release", "通知")[0]
        self.assertEqual([(i.id, i.level, i.line) for i in draft], [("PLH-003", "P2", 1)])
        self.assertEqual([(i.id, i.level, i.line) for i in release], [("PLH-003", "P1", 1)])

    def test_ai_self_disclosure_is_res002(self):
        issues = gw_lint.rule_residue([(1, "本文由AI生成。")])
        self.assertEqual([(i.id, i.level, i.line) for i in issues], [("RES-002", "P0", 1)])

    def test_style_cliche_and_force_word_density(self):
        cliche = gw_lint.rule_style([(1, "综上所述，此项工作十分重要。")], 100, "通知", None)
        pattern = gw_lint.rule_style([(1, "此项工作不仅提升效率更是惠及群众。")], 100, "通知", None)
        dense = gw_lint.rule_style([(1, "切实抓好落实。")], 100, "通知", None)
        below_density = gw_lint.rule_style([(1, "切实抓好落实。")], 1000, "通知", None)
        self.assertEqual([(i.id, i.level, i.line) for i in cliche], [("STY-001", "P2", 1)])
        self.assertEqual([(i.id, i.level, i.line) for i in pattern], [("STY-001", "P2", 1)])
        self.assertEqual([(i.id, i.level, i.line) for i in dense], [("STY-002", "P2", 0)])
        self.assertEqual(below_density, [])

    def test_cli_mode_release_and_exit_code_end_to_end(self):
        script = Path(__file__).with_name("gw_lint.py")
        with tempfile.TemporaryDirectory() as td:
            sample = Path(td) / "sample.md"
            sample.write_text("关于检查的通知\n\n请XX市按要求报送。", encoding="utf-8")
            results = {}
            for mode in ("draft", "release"):
                run = subprocess.run(
                    [sys.executable, str(script), str(sample), "--checks", "plh",
                     "--mode", mode, "--json"],
                    capture_output=True, text=True, encoding="utf-8")
                self.assertEqual(run.returncode, 0, run.stderr)
                data = json.loads(run.stdout)
                results[mode] = (data["summary"],
                                 [(i["id"], i["level"], i["line"]) for i in data["issues"]])
            self.assertEqual(results["draft"], ({"P0": 0, "P1": 0, "P2": 1},
                                                  [("PLH-003", "P2", 3)]))
            self.assertEqual(results["release"], ({"P0": 0, "P1": 1, "P2": 0},
                                                    [("PLH-003", "P1", 3)]))

            sample.write_text("关于检查的通知\n\n身份证号：110101199001011234", encoding="utf-8")
            run = subprocess.run(
                [sys.executable, str(script), str(sample), "--checks", "prv", "--json"],
                capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(run.returncode, 1, run.stderr)
            self.assertEqual(json.loads(run.stdout)["summary"], {"P0": 1, "P1": 0, "P2": 0})

    def test_cli_json_output_contract(self):
        script = Path(__file__).with_name("gw_lint.py")
        with tempfile.TemporaryDirectory() as td:
            sample = Path(td) / "sample.md"
            sample.write_text("关于检查的通知\n\n请XX市按要求报送。", encoding="utf-8")
            run = subprocess.run(
                [sys.executable, str(script), str(sample), "--checks", "plh", "--json"],
                capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(run.returncode, 0, run.stderr)
            data = json.loads(run.stdout)
            self.assertEqual(set(data), {"file", "mode", "doc_type", "doc_type_source", "chars",
                                         "summary", "markers", "issues", "notes",
                                         "baseline_used", "engine_version"})
            self.assertEqual(data["file"], str(sample))
            self.assertEqual(data["mode"], "draft")
            self.assertEqual(data["doc_type"], "通知")
            self.assertEqual(data["doc_type_source"], "标题推断")
            self.assertEqual(data["chars"], 17)
            self.assertEqual(set(data["summary"]), {"P0", "P1", "P2"})
            self.assertEqual(data["markers"], {"待补": 0, "待核实": 0})
            self.assertEqual(set(data["issues"][0]), {"id", "level", "check", "line",
                                                        "message", "sample", "suggestion"})
            self.assertEqual(data["notes"], ["文书类型：通知（标题推断）；正文约 17 字"])
            self.assertFalse(data["baseline_used"])
            self.assertEqual(data["engine_version"], gw_lint.VERSION)

            sample.write_text("关于检查的通知\n\n请按要求报送材料。", encoding="utf-8")
            run = subprocess.run(
                [sys.executable, str(script), str(sample), "--checks", "plh", "--json"],
                capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(run.returncode, 0, run.stderr)
            data = json.loads(run.stdout)
            self.assertEqual(data["summary"], {"P0": 0, "P1": 0, "P2": 0})
            self.assertEqual(data["issues"], [])
            self.assertEqual(len(data["notes"]), 2)
            self.assertTrue(data["notes"][1].startswith("未发现问题"))

    def test_render_text_output_golden(self):
        text = "关于检查的通知\n\n请XX市按要求报送。"
        result = gw_lint.lint(text, make_args(checks="plh"))
        result["baseline_used"] = True
        result["issues"][0]["basis"] = "测试依据"
        expected = "\n".join([
            "机检结果：sample.md（文种：通知，标题推断；mode=draft；正文约 17 字）",
            "P0 0 处｜P1 0 处｜P2 1 处｜待补 0、待核实 0",
            "基线对照：已启用（build_index.py --baseline 生成，源自本单位蒸馏库）",
            "[P2] L3 PLH-003 plh：匿名单位/掩码占位（XX市、0XX- 等），定稿态不允许｜XX市",
            "    建议：替换为真实名称或删除该句",
            "    依据：测试依据",
            "提示：文书类型：通知（标题推断）；正文约 17 字",
        ])
        self.assertEqual(gw_lint.render(result), expected)

    def test_cli_baseline_end_to_end(self):
        script = Path(__file__).with_name("gw_lint.py")
        baseline = {"source": "测试基线", "groups": {"通知": {"n": 20,
                    "chars": {"p10": 1000, "p90": 2000},
                    "sent_len": {"p10": 30, "p90": 50}}}}
        with tempfile.TemporaryDirectory() as td:
            bpath = Path(td) / "baseline.json"
            bpath.write_text(json.dumps(baseline, ensure_ascii=False), encoding="utf-8")
            sample = Path(td) / "sample.md"
            sample.write_text("关于检查的通知\n\n请报送材料。", encoding="utf-8")
            args = [sys.executable, str(script), str(sample), "--checks", "bsl",
                    "--baseline", str(bpath)]
            run = subprocess.run(args + ["--json"], capture_output=True, text=True,
                                 encoding="utf-8")
            self.assertEqual(run.returncode, 0, run.stderr)
            data = json.loads(run.stdout)
            self.assertTrue(data["baseline_used"])
            self.assertEqual([i["id"] for i in data["issues"]], ["BSL-001"])
            self.assertIn("明显短于", data["issues"][0]["message"])

            sample.write_text("关于检查的通知\n\n" +
                              "这是一个用于测试基线均句长的短句子。" * 40,
                              encoding="utf-8")
            run = subprocess.run(args + ["--json"], capture_output=True, text=True,
                                 encoding="utf-8")
            self.assertEqual(run.returncode, 0, run.stderr)
            data = json.loads(run.stdout)
            self.assertTrue(data["baseline_used"])
            self.assertEqual(data["chars"], 727)
            self.assertEqual([i["id"] for i in data["issues"]], ["BSL-002"])
            self.assertIn("均句长 17.0 字", data["issues"][0]["message"])

            text_run = subprocess.run(args, capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(text_run.returncode, 0, text_run.stderr)
            self.assertIn("基线对照：已启用", text_run.stdout)
            self.assertIn("BSL-002", text_run.stdout)

    def test_cli_banned_end_to_end(self):
        script = Path(__file__).with_name("gw_lint.py")
        with tempfile.TemporaryDirectory() as td:
            bpath = Path(td) / "banned.txt"
            bpath.write_text("# 注释\n形式主义 禁用 力戒形式主义\n进一步 慎用 结合实际\n",
                             encoding="utf-8")
            sample = Path(td) / "sample.md"
            sample.write_text("关于检查的通知\n\n杜绝形式主义。\n进一步细化措施。",
                              encoding="utf-8")
            args = [sys.executable, str(script), str(sample), "--checks", "ban",
                    "--banned", str(bpath)]
            run = subprocess.run(args + ["--json"], capture_output=True, text=True,
                                 encoding="utf-8")
            self.assertEqual(run.returncode, 0, run.stderr)
            data = json.loads(run.stdout)
            self.assertEqual(data["summary"], {"P0": 0, "P1": 1, "P2": 1})
            self.assertEqual([(i["id"], i["level"], i["line"]) for i in data["issues"]],
                             [("BAN-001", "P1", 3), ("BAN-002", "P2", 4)])
            self.assertEqual(data["issues"][0]["suggestion"], "力戒形式主义")
            self.assertEqual(data["issues"][1]["suggestion"], "结合实际")
            self.assertEqual(data["issues"][0]["basis"], "本单位禁用词表")

            text_run = subprocess.run(args, capture_output=True, text=True, encoding="utf-8")
            self.assertEqual(text_run.returncode, 0, text_run.stderr)
            self.assertIn("BAN-001", text_run.stdout)
            self.assertIn("BAN-002", text_run.stdout)
            self.assertIn("建议：力戒形式主义", text_run.stdout)


if __name__ == "__main__":
    unittest.main(verbosity=2)
