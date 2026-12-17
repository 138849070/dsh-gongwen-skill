#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""gw_lint.py — 公文机检（零依赖，Python 3.10+）

设计立场：可机械判定的规则交给机器硬检查，模型只负责内容判断。
分级借鉴 dyz-gongwen-skills 的思路（P0/P1/P2、文种感知、【起草说明】分界、
评价证据、语料基线），按本项目场景精简：单文件、仅标准库、不做表格核算。

用法：
  python gw_lint.py <文件> [--doc-type 文种] [--mode draft|release] [--json]
                    [--rule ID]... [--checks 类别,...] [--banned 禁用词.md]
                    [--allow ID,...] [--baseline baseline.json]

参数：
  file          待检查的 .md / .txt 文件（UTF-8，兼容 BOM）
  --doc-type    文书类型；不填时按标题尾词推断
  --mode draft  起草态（默认）：【待补】记 P2，掩码占位记 P2
  --mode release 定稿态：【待补】【待核实】残留与掩码占位升级为 P1
  --json        机器可读输出
  --rule ID     只跑指定规则（可重复）
  --checks      只跑指定类别（逗号分隔）：plh,sec,res,fmt,str,elm,sty,prv,dup,ban,bsl
  --banned      本单位禁用词表：每行「词 [禁用|慎用] [建议替换]」，# 开头为注释
  --allow       规则 ID 列表：本单位制度明文允许的写法，命中时降为 P2
  --baseline    语料基线 JSON（build_index.py --baseline 生成，源自本单位蒸馏库）

分级：
  P0 必改——保密、隐私、正文残留免责/AI 自述，不改不能发
  P1 建议改——格式硬伤、要素缺失、发文字号、评价无据、禁用词
  P2 提示——AI 腔、基线偏离、待补标记、慎用词、疑似实名

退出码：0 = 无 P0；1 = 存在 P0；2 = 输入错误。
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

VERSION = "2.0.0"

# ---------- 词表（与 build_index.py 的 FORCE_WORDS 保持一致） ----------

CJK = "\\u4e00-\\u9fff"

AI_CLICHE = [
    "综上所述", "总而言之", "由此可见", "不难看出",
    "值得注意的是", "众所周知", "概而言之", "一言以蔽之",
]
AI_PATTERN = re.compile(r"不仅[^。]{2,40}(?:更是|而且是|也更是)")

# 强制词（STY-002 密度检查与基线统计同口径）
FORCE_WORDS = re.compile("切实|确保|抓好|坚决|大力|着力|扎实|牢牢")

# 强评价词（EVD-001：回顾性文书里强评价同句无数字证据）
EVD_WORDS = re.compile(
    "显著|大幅|成效显著|成绩突出|重大突破|突飞猛进|跨越式|质的飞跃|快速增长|迅猛增长"
    "|明显(?:提升|提高|增强|改善|下降|减少)|全面(?:提升|提高|增强|改善)"
)
EVD_EVIDENCE = re.compile(r"\d|%|％|倍|百分点|百分之|位次|排名")

RES_DISCLAIMER = re.compile(
    "仅供参考|请结合(?:实际|自身|工作)情况|请根据实际情况|酌情(?:调整|修改|使用)"
    "|根据实际情况(?:调整|修改|完善)|以上内容仅供|希望对(?:您|你)有帮助"
    "|如有(?:其他)?(?:问题|需要)，?请随时"
)
RES_AI_SELF = re.compile(
    "作为(?:一个)?(?:AI|人工智能|大语言模型|语言模型)|我是(?:AI|人工智能|大语言模型)"
    "|(?:由|借助|使用)AI(?:生成|撰写|辅助)|本文(?:由|系)AI"
    "|(?:以下|以上)是为您(?:撰写|生成|准备|整理)"
)

SECRET_MARK = re.compile(r"[机秘绝]密[\s]*[★☆]?[（(]?\d*[)）]?")
INNER_MARK = re.compile(r"内部资料|工作秘密|不得外传|内部使用，注意保密")

DOC_NUMBER_HALF = re.compile(r"[（(]\s*20\d{2}\s*[)）]\s*第?\s*\d+\s*号")

HALF_PUNCT = re.compile("[" + CJK + "][,;:?!()]")
ASCII_RUN = re.compile(r"[A-Za-z]{3,}")  # 行内含英文长词则跳过半角标点检查

HEADING = re.compile(r"^(#{1,6}\s|[一二三四五六七八九十]+、|（[一二三四五六七八九十]+）)")
L1 = re.compile(r"^\s*[一二三四五六七八九十]+、")
L2 = re.compile(r"^\s*（[一二三四五六七八九十]+）")
L3 = re.compile(r"^\s*\d+[.．]\s*")
L4 = re.compile(r"^\s*（\d{1,2}）")  # 限 1–2 位数字，避免匹配发文字号「（2026）5号」
LEVELS = [(L1, 1), (L2, 2), (L3, 3), (L4, 4)]

PLACEHOLDER_DRAFT = re.compile(r"【待补[：:]?[^】]{0,30}】|【待核实[：:]?[^】]{0,30}】")
PLACEHOLDER_RELEASE = re.compile(r"XX[市区县局校中心司]|0XX[-—]|〔20[xX][xX]〕|某某单位")

# 前后不能紧邻数字：否则 18 位身份证号里的 11 位片段会被抢先判成手机号
MOBILE = re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)")
ID_CARD = re.compile(r"\b\d{17}[\dXx]\b")

ORG_SUFFIX = re.compile(
    "(?:单位|部门|政府|委办局|厅|局|委|办|部|处|科|室|院|校|所|站|队|中心|公司|集团"
    "|学校|街道|乡镇|社区|村|镇|乡|区|县|市|省|委员会|党组|党委|机关|办事处|指挥部|领导小组)$"
)

DATE_CN = re.compile(r"\d{4}\s*年|[一二三四五六七八九〇○零]{4}\s*年")

# 常见姓氏（PRV-003 疑似实名，精简自常用姓氏表）
SURNAMES = (
    "王李张刘陈杨黄赵吴周徐孙马朱胡郭何高林罗郑梁谢宋唐许韩冯邓曹彭曾肖田董袁潘于蒋蔡余杜"
    "叶程苏魏吕丁任沈姚卢姜崔钟谭陆汪范金石廖贾夏韦付方白邹孟熊秦邱江尹薛闫段雷侯龙史陶黎"
    "贺顾毛郝龚邵万钱严覃武戴莫孔向汤常温康施文牛樊葛邢安齐易乔伍庞颜倪庄聂章鲁岳翟殷詹申"
    "欧耿关兰焦俞左柳甘祝包宁尚符舒阮柯纪梅童凌毕单季裴霍涂成苗谷盛曲翁冉骆蓝路游辛靳管柴"
    "蒙鲍华喻祁蒲房滕屈饶解牟艾尤阳时穆农司卓古吉缪简车项连芦麦褚娄窦戚岑景党宫费卜冷晏席"
)
COLON_EXCLUDE = {
    "如下", "以下", "日期", "时间", "地点", "地址", "电话", "邮箱", "传真", "网址", "链接",
    "账号", "单位", "部门", "标题", "文号", "主题", "密级", "附件", "抄送", "签发", "会签",
    "说明", "示例", "例如", "格式", "文种", "事由", "标题",
}

# ---------- 文种体系 ----------

DOC_TYPES = (
    "决议", "决定", "命令", "公报", "公告", "通告", "意见", "通知", "通报", "报告", "请示",
    "批复", "议案", "函", "纪要",
    "总结", "汇报材料", "实施方案", "调研报告", "工作要点", "信息", "讲话稿", "其他",
)

# 标题尾词 → 文种（长词在前）
TITLE_SUFFIX = (
    ("调研报告", "调研报告"), ("调查报告", "调研报告"), ("汇报材料", "汇报材料"),
    ("工作汇报", "汇报材料"), ("汇报", "汇报材料"),
    ("实施方案", "实施方案"), ("工作方案", "实施方案"), ("工作要点", "工作要点"),
    ("工作总结", "总结"), ("讲话稿", "讲话稿"), ("讲课稿", "讲话稿"),
    ("主持词", "讲话稿"), ("会议纪要", "纪要"),
    ("发言稿", "讲话稿"), ("发言", "讲话稿"), ("致辞", "讲话稿"), ("讲话", "讲话稿"), ("讲课", "讲话稿"),
    ("请示", "请示"), ("报告", "报告"), ("通知", "通知"), ("通报", "通报"),
    ("通告", "通告"), ("公告", "公告"), ("公报", "公报"), ("批复", "批复"),
    ("意见", "意见"), ("决定", "决定"), ("决议", "决议"), ("命令", "命令"),
    ("议案", "议案"), ("纪要", "纪要"), ("函", "函"), ("总结", "总结"),
    ("要点", "工作要点"), ("方案", "实施方案"), ("信息", "信息"), ("简报", "信息"),
)

REVIEW_TYPES = {"报告", "总结", "通报", "汇报材料", "调研报告", "信息"}   # EVD 查回顾性
ZHUSONG_TYPES = {"通知", "通报", "报告", "请示", "批复", "函", "意见", "决定"}
DATE_TYPES = {"通知", "通报", "报告", "请示", "批复", "函", "意见", "决定", "纪要"}

QINGSHI_ENDING = re.compile(r"妥否，请批示|以上请示，请批复|请审批|特此请示|请批示")

# ---------- 分界：正文 / 起草说明·核稿清单 ----------

NOTE_HEADS = ("起草说明", "核稿清单", "待核实清单", "修改说明", "改动说明")


def is_note_head(line: str) -> bool:
    t = re.sub(r"^\s*(?:#{1,6}\s*)?(?:\*\*|__)?", "", line)
    t = re.sub(r"^[【\[]|[】\]]$", "", t.strip())  # 剥【】包裹
    return any(t.startswith(h) and len(t) <= 30 for h in NOTE_HEADS)


# ---------- 数据结构 ----------

class Issue:
    __slots__ = ("id", "level", "check", "line", "message", "sample", "suggestion", "basis")

    def __init__(self, rid, level, check, line, message, sample="", suggestion="", basis=""):
        self.id, self.level, self.check = rid, level, check
        self.line, self.message, self.sample = line, message, sample[:60]
        self.suggestion, self.basis = suggestion, basis

    def as_row(self):
        d = {"id": self.id, "level": self.level, "check": self.check,
             "line": self.line, "message": self.message, "sample": self.sample}
        if self.suggestion:
            d["suggestion"] = self.suggestion
        if self.basis:
            d["basis"] = self.basis
        return d


LEVEL_RANK = {"P0": 0, "P1": 1, "P2": 2}


def apply_allow(issues, allow_ids):
    if not allow_ids:
        return issues
    for i in issues:
        if i.id.split("-")[0] in allow_ids or i.id in allow_ids:
            i.level = "P2"
            i.message += "（按本单位制度保留）"
    return issues


# ---------- 通用工具 ----------

def clip(s, n=60):
    return s.strip()[:n]


def split_sentences(text):
    """按。！？；切句，返回句片段列表（供 EVD 同句证据、均句长使用）。"""
    return [p for p in re.split(r"[。！？；]", text) if p.strip()]


def sentence_lengths(paras):
    """均句长口径（与 build_index.py 一致）：段内按。！？；切句，末尾 <8 字残句不计。"""
    lens = []
    for p in paras:
        if not re.search(r"[。！？；]", p):
            continue
        parts = re.split(r"[。！？；]", p)
        for k, seg in enumerate(parts):
            n = len(re.sub(r"\s+", "", seg))
            if n == 0:
                continue
            if k == len(parts) - 1 and n < 8:
                continue
            lens.append(n)
    return lens


def parse_doc_type(text, explicit):
    """返回 (doc_type, source)。explicit 非空优先；否则按标题、副标题尾词推断。"""
    if explicit:
        return (explicit if explicit in DOC_TYPES else "其他"), "参数"
    heads = []
    in_comment = False
    for raw in text.splitlines():
        s = raw.strip()
        if in_comment:
            if "-->" in s:
                in_comment = False
            continue
        if s.startswith("<!--"):
            if "-->" not in s:
                in_comment = True
            continue
        s = re.sub(r"^\s*#{1,6}\s*", "", s)
        if not s:
            continue
        heads.append(s)
        if len(heads) >= 3:
            break
    for i, s in enumerate(heads):
        if i > 0 and not s.startswith(("——", "—", "--")):
            break  # 第一行没命中时，只继续看副标题行，避免正文误判
        for suf, dt in TITLE_SUFFIX:
            if s.endswith(suf):
                return dt, "标题推断"
    return "其他", "默认"


def infer_title_and_recipient(body_lines):
    """返回 (title_line_no, title_text, recipient_line_no, recipient_text)。"""
    title = recipient = None
    t_no = r_no = 0
    for no, raw in body_lines:
        s = raw.strip()
        if not s or s.startswith(("```", "|", "---", ">")):
            continue
        if title is None:
            title = re.sub(r"^#{1,6}\s*", "", s)
            t_no = no
            continue
        recipient = s
        r_no = no
        break
    return t_no, title or "", r_no, recipient or ""


# ---------- 规则实现（输入：正文区行列表 [(line_no, text)]、全文文本、上下文） ----------

def _clean_body_text(body_lines):
    """把正文行拼回文本，同时返回 fence 区行号集合（供按行规则跳过）。"""
    fence = set()
    in_fence = False
    for no, raw in body_lines:
        if raw.strip().startswith("```"):
            in_fence = not in_fence
            fence.add(no)
            continue
        if in_fence:
            fence.add(no)
    return fence


def rule_placeholder(full_lines, body_lines, mode, doc_type):
    """PLH-001 待补未补 / PLH-002 正文出现待核实 / PLH-003 掩码占位。"""
    out = []
    # 全文数 marker（起草说明/核稿清单里的也算待办）
    n_todo = len(re.findall(r"【待补", "\n".join(t for _, t in full_lines)))
    n_verify = len(re.findall(r"【待核实", "\n".join(t for _, t in full_lines)))
    # PLH-002：正文区出现【待核实】→ P1（应移到起草说明/核稿清单）
    for no, raw in body_lines:
        if re.search(r"【待核实", raw):
            out.append(Issue("PLH-002", "P1", "marker", no,
                             "正文出现【待核实】；正文采用材料中最可靠写法，核实项移入起草说明/核稿清单",
                             raw, "改为【待补】或在附属清单列出", "红线：正文干净，提示外置"))
    if n_todo:
        out.append(Issue("PLH-001", "P1" if mode == "release" else "P2", "marker", 0,
                         f"【待补】未补 {n_todo} 处（起草期正常，定稿前补齐）", ""))
    # 【待核实】残留不在此报：正文区命中已由 PLH-002 逐处上报；
    # 核稿清单/起草说明里的【待核实】是正常交付形态（提示外置），不算残留。
    # PLH-003 掩码占位（正文区）
    for no, raw in body_lines:
        m = PLACEHOLDER_RELEASE.search(raw)
        if m:
            out.append(Issue("PLH-003", "P1" if mode == "release" else "P2", "plh", no,
                             "匿名单位/掩码占位（XX市、0XX- 等），定稿态不允许",
                             m.group(0), "替换为真实名称或删除该句"))
    return out, {"待补": n_todo, "待核实": n_verify}


def rule_secret(full_text):
    out = []
    for i, line in enumerate(full_text.splitlines(), 1):
        m = SECRET_MARK.search(line)
        if m:
            out.append(Issue("SEC-001", "P0", "secret", i,
                             "疑似涉密标记（机密/秘密/绝密）。涉密材料禁止进入联网环境",
                             m.group(0), "停止处理该文件，咨询本单位保密部门", "保密先于生成"))
        else:
            m = INNER_MARK.search(line)
            if m:
                out.append(Issue("SEC-002", "P0", "secret", i,
                                 "材料带「内部资料/工作秘密」类标识，须先确认可否处理",
                                 m.group(0), "确认非涉密后再继续，或移入内网处理", "保密先于生成"))
    return out


def rule_residue(body_lines):
    """RES-001 免责声明 / RES-002 AI 自述：只查正文区。"""
    out = []
    fence = _clean_body_text(body_lines)
    for no, raw in body_lines:
        if no in fence or raw.strip().startswith((">", "|")):
            continue
        m = RES_DISCLAIMER.search(raw)
        if m:
            out.append(Issue("RES-001", "P0", "residue", no,
                             "免责声明残留在正文（「仅供参考」「请结合实际情况」类），删除并移入起草说明",
                             m.group(0), "直接删除；确需说明的写进【起草说明】", "红线：正文干净"))
            continue
        m = RES_AI_SELF.search(raw)
        if m:
            out.append(Issue("RES-002", "P0", "residue", no,
                             "AI 自述残留在正文，删除", m.group(0),
                             "直接删除该句", "红线：正文干净"))
    return out


def rule_format(body_text, full_text, mode):
    """FMT-001 发文字号（只查正文区，附属区的教学引用不算）
    / FMT-002 标题句读 / FMT-003 半角标点。"""
    out = []
    m = DOC_NUMBER_HALF.search(body_text)
    if m:
        out.append(Issue("FMT-001", "P1", "format", _line_of(full_text, m.start()),
                         "发文字号应用六角括号：〔2026〕12号（全角〔〕）",
                         m.group(0), "改为〔年份〕序号", "GB/T 9704-2012"))
    in_fence = False
    for i, line in enumerate(full_text.splitlines(), 1):
        s = line.strip()
        if s.startswith("```"):
            in_fence = not in_fence
            continue
        if in_fence or s.startswith((">", "|", "- [", "* [")):
            continue
        md = re.match(r"^(#{1,6})\s*(.*)$", s)
        if md:
            if re.search(r"[，。；,;]$", md.group(2)):
                out.append(Issue("FMT-002", "P1", "format", i,
                                 "标题行结尾不应加句号/逗号", md.group(2), "删除尾句读",
                                 "GB/T 9704-2012"))
            continue
        if not HEADING.match(s):
            continue
        if not re.search(r"[，。；,;]$", s):
            continue
        core = s[:-1]
        prefix = re.match(r"^([一二三四五六七八九十]+、|（[一二三四五六七八九十]+）)", core)
        rest = core[prefix.end():] if prefix else core
        # 依据 GB/T 9704—2012 与《秘书工作》：一级标题单独成行末尾不加句号；
        # 二级标题换行分段时末尾不加句号——若带句号则应与正文接排
        # （「（一）××。深入学习……」同段接排合法，rest 含句读即接排，不报）。
        if not re.search(r"[。；，,;：:]", rest):
            out.append(Issue("FMT-002", "P1", "format", i,
                             "标题单独成行时末尾不加句号：(一)型若接排正文应写「（一）××。内容……」不换行",
                             s, "删尾句号；或把标题与正文接排为一段",
                             "GB/T 9704-2012；秘书工作《公文写作中标点，用对了吗》"))
        # rest 含句读 = 标题与正文接排段（列举收口），合法不报
    if mode == "release":
        for i, line in enumerate(full_text.splitlines(), 1):
            s = line.strip()
            if s.startswith(("```", ">", "|", "- [", "* [")) or ASCII_RUN.search(s):
                continue
            m = HALF_PUNCT.search(s)
            if m:
                out.append(Issue("FMT-003", "P2", "format", i,
                                 "中文后使用半角标点，应为全角", m.group(0), "改全角",
                                 "GB/T 15834-2011"))
                break  # 只报第一处提示
    return out


def rule_structure(body_lines):
    """STR-001 层级跳级（沿用 v1 逻辑，剥 markdown 前缀）。"""
    out = []
    last = 0
    for no, raw in body_lines:
        s = re.sub(r"^#{1,6}\s*", "", raw.rstrip())
        if not s or s.lstrip().startswith((">", "|", "-")):
            continue
        for rx, lvl in LEVELS:
            if rx.match(s):
                if lvl > last + 1:
                    out.append(Issue("STR-001", "P1", "structure", no,
                                     "层级跳级：一、→（一）→1.→（1），不得越过中间层",
                                     s, "补齐中间层或改序号", "公文层次序数惯例"))
                last = lvl
                break
    return out


def rule_elements(body_lines, doc_type):
    """ELM-001 主送缺冒号 / ELM-002 请示缺结语 / ELM-003 成文日期缺失。"""
    out = []
    if doc_type in ZHUSONG_TYPES:
        _, _, r_no, rec = infer_title_and_recipient(body_lines)
        if rec and r_no:
            if not rec.endswith(("：", ":")) and len(rec) <= 40:
                m = ORG_SUFFIX.search(rec.rstrip("。，, "))
                if m and "关于" not in rec:
                    out.append(Issue("ELM-001", "P1", "element", r_no,
                                     "主送机关后缺全角冒号", rec,
                                     "主送机关顶格、后加全角冒号", "GB/T 9704-2012"))
    if doc_type == "请示":
        joined = "\n".join(t for _, t in body_lines)
        if not QINGSHI_ENDING.search(joined):
            out.append(Issue("ELM-002", "P1", "element", 0,
                             "请示缺结语（妥否，请批示 / 以上请示，请批复）", "",
                             "补文种结语", "党政机关公文处理工作条例"))
    if doc_type in DATE_TYPES:
        tail = [t for _, t in body_lines[-8:]]
        if not any(DATE_CN.search(t) for t in tail):
            out.append(Issue("ELM-003", "P2", "element", 0,
                             "末尾未见成文日期（签发日填写，可留「2026年　月　日」式）", "",
                             "落款处补成文日期", "GB/T 9704-2012 7.3.5"))
    return out


def rule_style(body_lines, chars, doc_type, baseline):
    """STY-001 AI 腔 / STY-002 强制词密度 / EVD-001 强评价无证据。"""
    out = []
    fence = _clean_body_text(body_lines)
    for no, raw in body_lines:
        s = raw.strip()
        if no in fence or s.startswith((">", "|", "- [", "* [")):
            continue
        for phrase in AI_CLICHE:
            col = raw.find(phrase)
            if col >= 0:
                out.append(Issue("STY-001", "P2", "style", no,
                                 f"疑似 AI 味短语（详见 gw-polish/AI味清单）：{phrase}",
                                 raw[col:col + 30], "改公文惯用衔接", ""))
                break
        m = AI_PATTERN.search(raw)
        if m:
            out.append(Issue("STY-001", "P2", "style", no,
                             "「不仅……更是」AI 排比句式", raw[m.start():m.start() + 30],
                             "改平实陈述", ""))
    # STY-002 强制词密度：基线 p90 优先，否则固定 6/千字
    hits = 0
    for no, raw in body_lines:
        if no in fence or raw.strip().startswith((">", "|")):
            continue
        hits += len(FORCE_WORDS.findall(raw))
    per_k = round(hits * 1000.0 / chars, 2) if chars else 0.0
    threshold = 6.0
    thr_src = "通用参考值"
    if baseline and baseline.get("force_per_1000", {}).get("p90"):
        threshold = float(baseline["force_per_1000"]["p90"])
        thr_src = f"本单位蒸馏库基线 P90（n={baseline.get('n', '?')}）"
    if hits >= 2 and per_k > threshold:
        out.append(Issue("STY-002", "P2", "style", 0,
                         f"强制词（切实/确保/坚决等）每千字 {per_k} 处，超阈值 {threshold:g}（{thr_src}），堆砌削弱分量",
                         "", "只把强制词留给红线条款，其余改「要+具体动作」", ""))
    # EVD-001 强评价无数字证据（仅回顾性文种）
    if doc_type in REVIEW_TYPES and chars >= 200:
        for no, raw in body_lines:
            if no in fence or raw.strip().startswith((">", "|", "- [", "* [")):
                continue
            for seg in split_sentences(raw):
                for m in EVD_WORDS.finditer(seg):
                    pre = seg[max(0, m.start() - 2):m.start()]
                    if re.search(r"不|没有|未", pre):
                        continue
                    if not EVD_EVIDENCE.search(seg):
                        out.append(Issue("EVD-001", "P1", "style", no,
                                         f"强评价「{m.group(0)}」同句无数字/对比证据",
                                         seg[:60], "补数据或改中性表述（如「有序推进」）",
                                         "评价强度与证据匹配"))
                    break
    return out


def rule_privacy(body_lines):
    """PRV-001 手机号 / PRV-002 身份证号 / PRV-003 疑似实名。"""
    out = []
    fence = _clean_body_text(body_lines)
    sx = "[" + SURNAMES + "]"
    r1 = re.compile(r"[：:]\s*(" + sx + r")([\u4e00-\u9fa5]{1,2})(?=[，。,;、\s（]|$)")
    r2 = re.compile(r"(" + sx + r")([\u4e00-\u9fa5]{1,2})(?:同志们?|局长|书记|校长|院长|总监|经理|主任|部长|科长|处长|队长|支书|董事长)")
    for no, raw in body_lines:
        if no in fence or raw.strip().startswith((">", "|")):
            continue
        if MOBILE.search(raw):
            out.append(Issue("PRV-001", "P1", "privacy", no,
                             "疑似手机号，确认是否应脱敏（工作联系手机可保留，归档稿建议打码）",
                             raw.strip()[:50], "138****0000 式遮蔽或确认可保留", ""))
        if ID_CARD.search(raw):
            out.append(Issue("PRV-002", "P0", "privacy", no,
                             "疑似身份证号，必须脱敏", raw.strip()[:50],
                             "删除或只留前 3 后 2 位", "个人信息保护"))
        # PRV-003 疑似实名
        for m in r1.finditer(raw):
            colon_word = raw[:m.start()].rstrip("：: ")
            last_word = re.split(r"[，。,;、\s]", colon_word)[-1]
            if last_word in COLON_EXCLUDE:
                continue
            name = m.group(1) + m.group(2)
            if any(c in name for c in "某×X＊*"):
                continue
            if name[1:].startswith(("负责", "责任", "同志", "领导", "干部")):
                continue
            out.append(Issue("PRV-003", "P2", "privacy", no,
                             f"疑似实名「{name}」（冒号字段）；机关干部署名可按本单位惯例保留，"
                             "群众/患者等个人改「王某」式遮蔽", raw.strip()[:50], "", ""))
        for m in r2.finditer(raw):
            name = m.group(1) + m.group(2)
            if any(c in name for c in "某×X＊*"):
                continue
            if name[1:].startswith(("负责", "责任", "同志", "领导", "干部")):
                continue
            # 名字非姓氏单字时，「主要/分管/相关/有关」等修饰词已含其中 → 跳过
            # （如「主要领导」「负责同志」：姓并不独立出现）
            tail_text = m.group(0)[len(name):len(name) + 2]
            if name[0] + "同志" == m.group(0)[:len(name) + 2] or name[1] in "同負负":
                continue
            out.append(Issue("PRV-003", "P2", "privacy", no,
                             f"疑似实名「{name}{m.group(0)[len(name):len(name)+2]}」；"
                             "领导实名按本单位惯例可保留，其他个人建议遮蔽", raw.strip()[:50], "", ""))
    return out


def rule_duplicate(body_text):
    out = []
    paras = [p.strip() for p in re.split(r"\n\s*\n", body_text) if p.strip()]
    for a, b in zip(paras, paras[1:]):
        if a == b:
            out.append(Issue("DUP-001", "P2", "dup", 0, "相邻段落完全重复", a, "删除重复段", ""))
    return out


def rule_baseline(chars, body_lines, baseline, doc_type):
    """BSL-001 篇幅 / BSL-002 均句长：与本单位蒸馏库基线对照，只提示不判错。"""
    if not baseline:
        return []
    out = []
    group = baseline.get("groups", {}).get(doc_type) or baseline.get("groups", {}).get("全部")
    if not group:
        return out
    gname = doc_type if baseline.get("groups", {}).get(doc_type) else "全部"
    note = f"（{gname}，n={group.get('n', '?')}，{baseline.get('source', '蒸馏库')}）"
    low_sample = group.get("low_sample")
    if low_sample:
        note += "（样本偏少，仅方向参考）"
    cs = group.get("chars", {})
    if cs.get("p10") and cs.get("p90"):
        if chars < cs["p10"] * 0.6:
            out.append(Issue("BSL-001", "P2", "baseline", 0,
                             f"正文 {chars} 字，明显短于本单位同文种 P10（{cs['p10']:g} 字）{note}",
                             "", "以上级要求、既有模板和事项复杂度为准，有理由可不改", ""))
        elif chars > cs["p90"] * 1.5:
            out.append(Issue("BSL-001", "P2", "baseline", 0,
                             f"正文 {chars} 字，明显长于本单位同文种 P90（{cs['p90']:g} 字）{note}，"
                             "注意减负上限（部署综合 ≤5000 字、专项 ≤4000 字）",
                             "", "可压缩背景意义段，保留任务措施", "整治形式主义为基层减负若干规定 第2条"))
    paras = []
    cur = []
    for _, t in body_lines:
        if t.strip():
            cur.append(t.strip())
        elif cur:
            paras.append("".join(cur))
            cur = []
    if cur:
        paras.append("".join(cur))
    lens = sentence_lengths(paras)
    sl = group.get("sent_len", {})
    if len(lens) >= 6 and chars >= 300 and sl.get("p10") and sl.get("p90"):
        avg = sum(lens) / len(lens)
        if avg < sl["p10"] - 3:
            out.append(Issue("BSL-002", "P2", "baseline", 0,
                             f"均句长 {avg:.1f} 字，低于本单位基线 P10 {sl['p10']:g} 字{note}，读感偏碎",
                             "", "关联短句可合并为带并列成分的公文长句", ""))
        elif avg > sl["p90"] + 5:
            out.append(Issue("BSL-002", "P2", "baseline", 0,
                             f"均句长 {avg:.1f} 字，高于本单位基线 P90 {sl['p90']:g} 字{note}，"
                             "可能影响宣讲节奏", "", "在语义完整处断句，穿插短句收口", ""))
    return out


def _line_of(text, offset):
    return text.count("\n", 0, offset) + 1


# ---------- 禁用词表 ----------

def load_banned(path):
    terms = []
    for raw in Path(path).read_text(encoding="utf-8-sig").splitlines():
        s = raw.strip()
        if not s or s.startswith("#"):
            continue
        parts = s.split()
        if not parts:
            continue
        term = parts[0]
        level = "禁用"
        suggest = ""
        if len(parts) >= 2 and parts[1] in ("禁用", "慎用"):
            level = parts[1]
            suggest = " ".join(parts[2:])
        elif len(parts) >= 2:
            suggest = " ".join(parts[1:])
        terms.append({"term": term, "banned": level == "禁用",
                      "suggest": suggest, "regex": re.compile(re.escape(term))})
    return terms


def rule_banned(body_lines, terms):
    out = []
    if not terms:
        return out
    fence = _clean_body_text(body_lines)
    seen = set()
    for no, raw in body_lines:
        if no in fence:
            continue
        for t in terms:
            if t["regex"].search(raw) and t["term"] not in seen:
                seen.add(t["term"])
                rid = "BAN-001" if t["banned"] else "BAN-002"
                msg = f"本单位{'禁用' if t['banned'] else '慎用'}词：{t['term']}"
                sug = t["suggest"] or ("按禁用词表替换" if t["banned"] else "酌情替换")
                out.append(Issue(rid, "P1" if t["banned"] else "P2", "banned", no,
                                 msg, raw.strip()[:50], sug, "本单位禁用词表"))
    return out


# ---------- 主流程 ----------

def lint(text, args):
    lines_all = [(i, ln) for i, ln in enumerate(text.splitlines(), 1)]
    # 分界：第一个「起草说明/核稿清单/…」行之前为正文区
    split_at = len(lines_all)
    for k, (_, ln) in enumerate(lines_all):
        if is_note_head(ln):
            split_at = k
            break
    body_lines = lines_all[:split_at]
    full_lines = lines_all
    body_text = "\n".join(t for _, t in body_lines)

    doc_type, dt_src = parse_doc_type(text, args.doc_type)
    chars = len(re.sub(r"\s+", "", body_text))

    baseline = None
    if args.baseline:
        try:
            baseline = json.loads(Path(args.baseline).read_text(encoding="utf-8-sig"))
        except (OSError, ValueError) as exc:
            raise InputError(f"基线文件读取失败：{exc}")

    banned = load_banned(args.banned) if args.banned else []
    checks = set(args.checks.split(",")) if args.checks else None
    issues = []

    def want(cat):
        return checks is None or cat in checks

    markers = {"待补": 0, "待核实": 0}
    if want("plh"):
        sub, markers = rule_placeholder(full_lines, body_lines, args.mode, doc_type)
        issues += sub
    if want("sec"):
        issues += rule_secret(text)
    if want("res"):
        issues += rule_residue(body_lines)
    if want("fmt"):
        issues += rule_format(body_text, text, args.mode)
    if want("str"):
        issues += rule_structure(body_lines)
    if want("elm"):
        issues += rule_elements(body_lines, doc_type)
    if want("sty"):
        issues += rule_style(body_lines, chars, doc_type, baseline)
    if want("prv"):
        issues += rule_privacy(body_lines)
    if want("dup"):
        issues += rule_duplicate(body_text)
    if want("ban") and banned:
        issues += rule_banned(body_lines, banned)
    if want("bsl") and baseline:
        issues += rule_baseline(chars, body_lines, baseline, doc_type)

    issues = apply_allow(issues, args.allow)
    if args.rule:
        issues = [i for i in issues if i.id.split("-")[0] in args.rule or i.id in args.rule]
    issues.sort(key=lambda x: (LEVEL_RANK.get(x.level, 9), x.line, x.id))

    summary = {lv: sum(1 for i in issues if i.level == lv) for lv in ("P0", "P1", "P2")}
    notes = [f"文书类型：{doc_type}（{dt_src}）；正文约 {chars} 字"]
    if not issues:
        notes.append("未发现问题。机检只覆盖可规则化的项目，内容、提法、行文规则仍需人工审读。")
    return {
        "file": str(args.file), "mode": args.mode, "doc_type": doc_type,
        "doc_type_source": dt_src, "chars": chars, "summary": summary,
        "markers": markers, "issues": [i.as_row() for i in issues],
        "notes": notes, "baseline_used": bool(baseline), "engine_version": VERSION,
    }


class InputError(Exception):
    pass


def render(result):
    s = result["summary"]
    m = result["markers"]
    out = [
        f"机检结果：{result['file']}（文种：{result['doc_type']}，{result['doc_type_source']}；"
        f"mode={result['mode']}；正文约 {result['chars']} 字）",
        f"P0 {s['P0']} 处｜P1 {s['P1']} 处｜P2 {s['P2']} 处｜待补 {m['待补']}、待核实 {m['待核实']}",
    ]
    if result.get("baseline_used"):
        out.append("基线对照：已启用（build_index.py --baseline 生成，源自本单位蒸馏库）")
    for it in result["issues"]:
        loc = f"L{it['line']}" if it["line"] else "-"
        out.append(f"[{it['level']}] {loc} {it['id']} {it['check']}：{it['message']}｜{it['sample']}")
        if it.get("suggestion"):
            out.append(f"    建议：{it['suggestion']}")
        if it.get("basis"):
            out.append(f"    依据：{it['basis']}")
    for n in result["notes"]:
        out.append(f"提示：{n}")
    return "\n".join(out)


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    ap = argparse.ArgumentParser(add_help=True, description="公文机检（P0/P1/P2 三级，文种感知，基线对照）")
    ap.add_argument("file")
    ap.add_argument("--doc-type", default=None, help="文书类型，不填按标题推断")
    ap.add_argument("--mode", choices=["draft", "release"], default="draft")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--rule", action="append", help="只跑指定规则 ID 前缀，如 PLH、EVD-001")
    ap.add_argument("--checks", default=None, help="类别逗号分隔：plh,sec,res,fmt,str,elm,sty,prv,dup,ban,bsl")
    ap.add_argument("--banned", default=None, help="本单位禁用词表（词 [禁用|慎用] [建议替换]）")
    ap.add_argument("--allow", default=None, help="制度白名单规则 ID，逗号分隔")
    ap.add_argument("--baseline", default=None, help="语料基线 JSON（build_index.py --baseline 生成）")
    args = ap.parse_args()
    args.allow = [x.strip() for x in args.allow.split(",")] if args.allow else []
    args.rule = args.rule or []

    path = Path(args.file)
    try:
        raw = path.read_bytes()
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = raw.decode("gb18030")
    except (OSError, UnicodeError) as exc:
        print(f"ERR 无法读取 {path}：{exc}", file=sys.stderr)
        return 2

    try:
        result = lint(text, args)
    except InputError as exc:
        print(f"ERR {exc}", file=sys.stderr)
        return 2
    except re.error as exc:
        print(f"ERR 规则解析失败（多为禁用词表含特殊字符）：{exc}", file=sys.stderr)
        return 2

    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(render(result))
    return 1 if result["summary"]["P0"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
