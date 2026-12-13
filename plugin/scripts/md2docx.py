#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把公文纯文本转换成符合 GB/T 9704-2012 基本版式的 .docx。

用法：
  python md2docx.py --in 成稿/xxx.md --out 成稿/xxx.docx --title "关于……的通知"
  python md2docx.py --in draft.txt --out out.docx --recipient "各科室：" --signature "XX市XX局" --date "2026年12月4日"

识别规则：
  - 第一行非空文本，或 --title，作为标题（二号小标宋、居中）
  - 显式 --title 与正文首行标题相同时自动跳过首行，避免标题重复
  - Markdown 标题标记 `#` 到 `######` 会被去掉
  - `一、` 开头 -> 一级标题（三号黑体）
  - `（一）` 开头 -> 二级标题（三号楷体_GB2312）
  - `1.` / `1、` 开头 -> 三级标题（三号仿宋_GB2312 加粗）
  - `（1）` 开头 -> 四级标题（三号仿宋_GB2312）
  - 其余非空行 -> 正文（三号仿宋_GB2312、首行缩进 2 字符、固定行距 28 磅）
  - `---` 或 `***` -> 忽略
  - `主送：xxx` / `主送机关：xxx` -> 顶格主送
  - `落款：xxx` -> 右对齐
  - `日期：xxx` -> 右对齐
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_LINE_SPACING
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt

BODY_FONT_DEFAULT = "仿宋_GB2312"
TITLE_FONT_DEFAULT = "方正小标宋简体"
BODY_SIZE = Pt(16)  # 三号
TITLE_SIZE = Pt(22)  # 二号
LINE = Pt(28)


def set_run_font(run, east_asia: str, size: Pt, bold: bool = False) -> None:
    run.font.name = east_asia
    run.font.size = size
    run.font.bold = bold
    rpr = run._element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.append(rfonts)
    rfonts.set(qn("w:ascii"), "Times New Roman")
    rfonts.set(qn("w:hAnsi"), "Times New Roman")
    rfonts.set(qn("w:eastAsia"), east_asia)


def set_paragraph_format(p, first_line_indent: bool = True, align=WD_ALIGN_PARAGRAPH.JUSTIFY):
    pf = p.paragraph_format
    pf.alignment = align
    pf.space_before = Pt(0)
    pf.space_after = Pt(0)
    pf.line_spacing = LINE
    pf.line_spacing_rule = WD_LINE_SPACING.EXACTLY
    if first_line_indent:
        pf.first_line_indent = Pt(32)  # 2 字符 × 16 磅
        ppr = p._p.get_or_add_pPr()
        ind = ppr.find(qn("w:ind"))
        if ind is None:
            ind = OxmlElement("w:ind")
            ppr.append(ind)
        ind.set(qn("w:firstLine"), "640")  # 2 字符，单位 twip（16pt=320twip）
        ind.set(qn("w:firstLineChars"), "200")


def add_runs_with_bold(p, text: str, font: str, size: Pt, base_bold: bool = False):
    """支持 **加粗** 的极简内联解析。"""
    parts = re.split(r"(\*\*.+?\*\*)", text)
    for part in parts:
        if not part:
            continue
        bold = base_bold
        if part.startswith("**") and part.endswith("**") and len(part) >= 4:
            part = part[2:-2]
            bold = True
        run = p.add_run(part)
        set_run_font(run, font, size, bold=bold)


def add_page_number_footer(section):
    footer = section.footer
    p = footer.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run("— ")
    set_run_font(run, "宋体", Pt(9))
    fld_begin = OxmlElement("w:fldChar")
    fld_begin.set(qn("w:fldCharType"), "begin")
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = " PAGE "
    fld_sep = OxmlElement("w:fldChar")
    fld_sep.set(qn("w:fldCharType"), "separate")
    fld_end = OxmlElement("w:fldChar")
    fld_end.set(qn("w:fldCharType"), "end")
    run2 = p.add_run()
    run2._r.append(fld_begin)
    run2._r.append(instr)
    run2._r.append(fld_sep)
    run2._r.append(fld_end)
    run3 = p.add_run(" —")
    set_run_font(run3, "宋体", Pt(9))


def is_heading(text: str):
    if re.match(r"^[一二三四五六七八九十百]+、", text):
        return 1
    if re.match(r"^（[一二三四五六七八九十百]+）", text):
        return 2
    if re.match(r"^\d+[.、]", text):
        return 3
    if re.match(r"^（\d+）", text):
        return 4
    return 0


def convert(src: Path, out: Path, title: str | None, recipient: str | None,
            signature: str | None, date: str | None, body_font: str, title_font: str):
    text = src.read_text(encoding="utf-8")
    lines = [ln.rstrip() for ln in text.replace("\ufeff", "").splitlines()]

    doc = Document()
    section = doc.sections[0]
    section.page_width = Cm(21.0)
    section.page_height = Cm(29.7)
    section.top_margin = Cm(3.7)
    section.bottom_margin = Cm(3.5)
    section.left_margin = Cm(2.8)
    section.right_margin = Cm(2.6)

    normal = doc.styles["Normal"]
    normal.font.name = body_font
    normal.font.size = BODY_SIZE
    normal.element.rPr.rFonts.set(qn("w:eastAsia"), body_font)

    add_page_number_footer(section)

    # 过滤空行和水平线
    cleaned = []
    for ln in lines:
        s = ln.strip()
        if not s or s in {"---", "***", "___"}:
            continue
        cleaned.append(s)

    if not cleaned:
        raise ValueError("输入文件没有正文内容")

    idx = 0
    if title is not None and cleaned:
        # 显式 --title 且正文首行也是同一标题时，跳过首行，避免标题重复。
        first_text = re.sub(r"^#{1,6}\s+", "", cleaned[0]).strip()
        if first_text == title.strip():
            idx = 1
    elif title is None:
        first = cleaned[0]
        heading = re.match(r"^#{1,6}\s+(.*)$", first)
        if heading:
            title = heading.group(1).strip()
            idx = 1
        elif not re.match(r"^(主送|主送机关|落款|日期)[：:]", first):
            title = first
            idx = 1
    if title:
        p = doc.add_paragraph()
        set_paragraph_format(p, first_line_indent=False, align=WD_ALIGN_PARAGRAPH.CENTER)
        add_runs_with_bold(p, title, title_font, TITLE_SIZE)

    if recipient:
        p = doc.add_paragraph()
        set_paragraph_format(p, first_line_indent=False, align=WD_ALIGN_PARAGRAPH.LEFT)
        add_runs_with_bold(p, recipient.rstrip("：:") + "：", body_font, BODY_SIZE)
    elif idx < len(cleaned) and re.match(r"^[^，。；：]{2,30}[：:]$", cleaned[idx]):
        recipient = cleaned[idx]
        p = doc.add_paragraph()
        set_paragraph_format(p, first_line_indent=False, align=WD_ALIGN_PARAGRAPH.LEFT)
        add_runs_with_bold(p, recipient, body_font, BODY_SIZE)
        idx += 1

    body_signature = signature
    body_date = date

    for s in cleaned[idx:]:
        # 统一去掉 Markdown 标题标记，支持 # 到 ######，避免 ### 原样进入正文。
        s = re.sub(r"^#{1,6}\s+", "", s).strip()
        # 结构标记
        if re.match(r"^主送(机关)?[：:]", s):
            val = re.sub(r"^主送(机关)?[：:]\s*", "", s)
            p = doc.add_paragraph()
            set_paragraph_format(p, first_line_indent=False, align=WD_ALIGN_PARAGRAPH.LEFT)
            add_runs_with_bold(p, val, body_font, BODY_SIZE)
            continue
        if re.match(r"^落款[：:]", s):
            body_signature = re.sub(r"^落款[：:]\s*", "", s)
            continue
        if re.match(r"^日期[：:]", s):
            body_date = re.sub(r"^日期[：:]\s*", "", s)
            continue

        level = is_heading(s)
        p = doc.add_paragraph()
        if level == 1:
            set_paragraph_format(p, first_line_indent=False, align=WD_ALIGN_PARAGRAPH.LEFT)
            add_runs_with_bold(p, s, "黑体", BODY_SIZE)
        elif level == 2:
            set_paragraph_format(p, first_line_indent=False, align=WD_ALIGN_PARAGRAPH.LEFT)
            add_runs_with_bold(p, s, "楷体_GB2312", BODY_SIZE)
        elif level == 3:
            set_paragraph_format(p, first_line_indent=False, align=WD_ALIGN_PARAGRAPH.LEFT)
            add_runs_with_bold(p, s, body_font, BODY_SIZE, base_bold=True)
        elif level == 4:
            set_paragraph_format(p, first_line_indent=False, align=WD_ALIGN_PARAGRAPH.LEFT)
            add_runs_with_bold(p, s, body_font, BODY_SIZE)
        else:
            set_paragraph_format(p, first_line_indent=True, align=WD_ALIGN_PARAGRAPH.JUSTIFY)
            add_runs_with_bold(p, s, body_font, BODY_SIZE)

    for value, align in [(body_signature, WD_ALIGN_PARAGRAPH.RIGHT), (body_date, WD_ALIGN_PARAGRAPH.RIGHT)]:
        if value:
            p = doc.add_paragraph()
            set_paragraph_format(p, first_line_indent=False, align=align)
            add_runs_with_bold(p, value, body_font, BODY_SIZE)

    out.parent.mkdir(parents=True, exist_ok=True)
    doc.save(out)


def main(argv=None):
    ap = argparse.ArgumentParser(description="公文纯文本转 GB/T 9704 基本版式 docx")
    ap.add_argument("--in", dest="src", required=True, help="输入文本文件（utf-8）")
    ap.add_argument("--out", dest="out", required=True, help="输出 .docx 路径")
    ap.add_argument("--title", default=None, help="标题（不给则取正文第一行）")
    ap.add_argument("--recipient", default=None, help="主送机关，如：各科室")
    ap.add_argument("--signature", default=None, help="落款，如：XX市XX局")
    ap.add_argument("--date", default=None, help="成文日期，如：2026年12月4日")
    ap.add_argument("--body-font", default=BODY_FONT_DEFAULT)
    ap.add_argument("--title-font", default=TITLE_FONT_DEFAULT)
    args = ap.parse_args(argv)

    src = Path(args.src)
    out = Path(args.out)
    if not src.is_file():
        print(f"找不到输入文件：{src}", file=sys.stderr)
        return 2
    if out.suffix.lower() != ".docx":
        print("输出文件必须用 .docx 扩展名", file=sys.stderr)
        return 2
    try:
        convert(src, out, args.title, args.recipient, args.signature, args.date,
                args.body_font, args.title_font)
    except Exception as exc:
        print(f"生成失败：{exc}", file=sys.stderr)
        return 1
    print(f"OK {out} ({out.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
