#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""为蒸馏库每个文种目录生成 _目录.md，并可选产出语料基线 baseline.json。

一、目录索引（默认行为）
  python build_index.py --root <蒸馏库根目录>
  列出四件套（风格卡/结构模板/句式库/高频词表）的章节与行号，
  供模型按需定点读取，不整篇加载。

二、语料基线（--baseline）
  python build_index.py --root <蒸馏库根目录> --baseline baseline.json
  从蒸馏库语料统计每个文种的篇幅、均句长、强制词密度分布，生成基线文件，
  供 gw_lint.py --baseline 做 BSL/STY 检查时对照。

  统计口径（正文行，跳过代码块/引用/表格）：
    段落 = 空行分隔的连续文字；句子 = 按。！？；切分，末尾 <8 字残句不计；
    强制词 = 切实|确保|抓好|坚决|大力|着力|扎实|牢牢（与 gw_lint.py 同表）。
    篇幅 = 去空白字符数。

  分组：目录名（文件夹名与文种名一致时直接对应 gw_lint 的文种）；
  样本 <3 篇的组 deep_sample=false、正文合并统计但 gw_lint 只做方向参考。

基线 JSON 结构：
  {
    "version": 1, "source": "蒸馏库路径", "generated": "ISO 时间",
    "groups": {"文种名": {"n": 篇数, "low_sample": true|false,
                          "chars": {"p10": x, "p50": x, "p90": x},
                          "sent_len": {"p10": x, "p90": x},
                          "force_per_1000": {"p90": x}}},
    "all": {...同结构, n 合计}
  }
"""

import argparse
import datetime
import io
import json
import os
import re
import sys

FILES = ["风格卡.md", "结构模板.md", "句式库.md", "高频词表.md"]
# 三级标题都收：# 切“附N”“子类X…”区块，## 切小节，### 是子类条目。
# 旧版只收 ##/###，导致 # 区块边界不参与切块，小节行号越界失真。
HEAD_RE = re.compile(r"^(#{1,3})\s+(.*)$")

# 与 gw_lint.py 保持同一词表，改一处必须同步另一处
FORCE_WORDS = re.compile("切实|确保|抓好|坚决|大力|着力|扎实|牢牢")

SPLIT_SENT = re.compile(r"[。！？；]")


def workspace_root() -> str:
    root = os.environ.get("GONGWEN_WORKSPACE")
    if root:
        return root
    cwd = os.getcwd()
    if os.path.isdir(os.path.join(cwd, "蒸馏库")):
        return cwd
    return os.path.join(os.path.expanduser("~"), "Documents", "gw-workspace")


def scan(path):
    """返回 [(level, title, start_line, end_line)]，行号从 1 开始，及总行数。

    收录 # / ## / ### 三级：四件套用 # 切“附N”“子类X…”区块，用 ## 切区块内小节。
    只收 ## 和 ### 时 # 不参与切块，区块边界错位、小节被合并，索引行号对不上原文。
    """
    lines = io.open(path, encoding="utf-8", errors="replace").read().splitlines()
    total = len(lines)
    heads = []
    for idx, line in enumerate(lines, start=1):
        m = HEAD_RE.match(line)
        if m:
            heads.append([len(m.group(1)), m.group(2).strip(), idx])
    result = []
    for i, (level, title, start) in enumerate(heads):
        end = total
        for level2, _, start2 in heads[i + 1:]:
            if level2 <= level:
                end = start2 - 1
                break
        result.append((level, title, start, end))
    return result, total


# ---------- 基线统计 ----------

DT_SAMPLE_SLICE = 4000  # 单篇最多读前 4000 行，防超大文件


def _read_text(path):
    with io.open(path, encoding="utf-8", errors="replace") as fh:
        return fh.readlines()[:DT_SAMPLE_SLICE]


def _is_content_line(line):
    s = line.strip()
    if not s or s.startswith(("```", "#", ">", "|", "---", "- [", "* [")):
        return False
    return True


def _paragraphs(lines):
    paras, cur = [], []
    for ln in lines:
        if _is_content_line(ln):
            # 目录索引里的「| 行号 |」表格行已过滤；正则行剥 markdown 前缀
            cur.append(re.sub(r"^[一二三四五六七八九十]+、\s*", "", ln.strip()))
        elif cur:
            paras.append("".join(cur))
            cur = []
    if cur:
        paras.append("".join(cur))
    return paras


def _sentence_lengths(paras):
    lens = []
    for p in paras:
        if not SPLIT_SENT.search(p):
            continue
        parts = SPLIT_SENT.split(p)
        for k, seg in enumerate(parts):
            n = len(re.sub(r"\s+", "", seg))
            if n == 0:
                continue
            if k == len(parts) - 1 and n < 8:
                continue
            lens.append(n)
    return lens


def _pct(sorted_vals, q):
    if not sorted_vals:
        return None
    n = len(sorted_vals)
    if n == 1:
        return sorted_vals[0]
    pos = min(max(q * (n - 1), 0), n - 1)
    lo = int(pos)
    hi = min(lo + 1, n - 1)
    frac = pos - lo
    return round(sorted_vals[lo] * (1 - frac) + sorted_vals[hi] * frac, 1)


def _stats_from_docs(chars_list, lens_list, forces, char_counts):
    chars_sorted = sorted(chars_list)
    lens_sorted = sorted(lens_list)
    per_k_list = []
    for f, c in zip(forces, char_counts):
        if c > 0:
            per_k_list.append(round(f * 1000.0 / c, 2))
    per_k_sorted = sorted(per_k_list)
    return {
        "chars": {"p10": _pct(chars_sorted, 0.10), "p50": _pct(chars_sorted, 0.5),
                  "p90": _pct(chars_sorted, 0.90)},
        "sent_len": {"p10": _pct(lens_sorted, 0.10), "p50": _pct(lens_sorted, 0.5),
                     "p90": _pct(lens_sorted, 0.90)},
        "force_per_1000": {"p90": _pct(per_k_sorted, 0.90)},
    }


def _iter_sample_files(root, group):
    for name in sorted(os.listdir(os.path.join(root, group))):
        if name.lower().endswith((".md", ".txt")) and not name.startswith("_"):
            yield os.path.join(root, group, name)


def build_baseline(root):
    """遍历蒸馏库每个文种目录下的【原稿/语料】样本，统计篇幅/句长/强制词密度。

    语料来源优先级：目录根下直接放 .md/.txt（用户丢范文处）；
    没有独立语料文件时，跳过该组（不拿四件套当样本）。
    """
    groups = {}
    total_chars = total_forces = 0
    all_chars, all_lens, all_forces, all_counts = [], [], [], []
    for group in sorted(os.listdir(root)):
        sub = os.path.join(root, group)
        if not os.path.isdir(sub) or group.startswith("_"):
            continue
        # 单篇语料：目录里非四件套文件（_目录.md 排除在外）
        quartet = set(FILES) | {"_目录.md"}
        samples = [f for f in _iter_sample_files(root, group)
                   if os.path.basename(f) not in quartet]
        chars_list, lens_list, forces, counts = [], [], [], []
        for path in samples:
            lines = _read_text(path)
            paras = _paragraphs(lines)
            flat = "\n".join(paras)
            c = len(re.sub(r"\s+", "", flat))
            if c < 100:
                continue  # 太短不算样本
            lens = _sentence_lengths(paras)
            fcount = len(FORCE_WORDS.findall(flat))
            chars_list.append(c)
            lens_list.extend(lens)
            forces.append(fcount)
            counts.append(c)
        if not chars_list:
            continue
        chars_sorted = sorted(chars_list)
        lens_sorted = sorted(lens_list)
        per_k_list = []
        for f, c2 in zip(forces, counts):
            if c2 > 0:
                per_k_list.append(round(f * 1000.0 / c2, 2))
        per_k_sorted = sorted(per_k_list)
        n = len(chars_list)
        groups[group] = {
            "n": n,
            "low_sample": n < 3,
            "_样本局面_": f"{n} 篇样本（来源：{group}/ 目录非四件套 .md/.txt）",
            **_stats_from_docs(chars_list, lens_list, forces, counts),
        }
        all_chars.extend(chars_list)
        all_lens.extend(lens_sorted)
        all_forces.extend(forces)
        all_counts.extend(counts)

    result = {
        "version": 1,
        "source": root,
        "generated": datetime.datetime.now().isoformat(timespec="seconds"),
        "groups": groups,
    }
    if all_chars:
        result["all"] = {
            "n": len(all_chars), "low_sample": len(all_chars) < 3,
            **_stats_from_docs(all_chars, all_lens, all_forces, all_counts),
        }
    if not groups:
        # 降级：目录里没有独立语料文件时，从风格卡提取粗粒度基线。
        # 风格卡的「平均字数/单句约 N—M 字」是蒸馏时统计的真实数据，粒度粗但可用；
        # 提取失败就跳过，宁缺毋滥。
        for group in sorted(os.listdir(root)):
            card = os.path.join(root, group, "风格卡.md")
            if not os.path.isfile(card):
                continue
            st = _baseline_from_stylecard(card)
            if st:
                groups[group] = st
        if groups:
            result["source_mode"] = "风格卡引导（粗粒度，原文语料缺失时的降级路径）"
    return result


# 风格卡数字形态：「平均字数：单篇7543字」「平均字数：约3800字」「平均字数：单篇约1200—2000字」
_CHARS_LINE = re.compile(r"平均字数[：:]\s*([^\n]{0,40})")
_NUM = re.compile(r"[\d][\d,]*(?:\.\d+)?")
_SENT_RANGE = re.compile(r"单句约?\s*(\d+)\s*[—–\-]\s*(\d+)\s*字")


def _nums_from(text):
    """一行里的数字（去千分位）；两个数字视为区间取中点。"""
    vals = [float(v.replace(",", "")) for v in _NUM.findall(text)]
    if len(vals) >= 2:
        return [(vals[0] + vals[1]) / 2]
    return vals[:1]


def _baseline_from_stylecard(card_path):
    chars_vals, lo_vals, hi_vals = [], [], []
    with io.open(card_path, encoding="utf-8", errors="replace") as fh:
        for line in fh:
            m = _CHARS_LINE.search(line)
            if m:
                chars_vals.extend(_nums_from(m.group(1)))
                continue
            m = _SENT_RANGE.search(line)
            if m:
                lo_vals.append(float(m.group(1)))
                hi_vals.append(float(m.group(2)))
    chars_sorted = sorted(chars_vals)
    if len(chars_sorted) < 2:
        return None
    n = len(chars_sorted)
    sent = {}
    if lo_vals:
        lo_s, hi_s = sorted(lo_vals), sorted(hi_vals)
        sent = {"p10": _pct(lo_s, 0.10), "p50": _pct(lo_s, 0.5), "p90": _pct(hi_s, 0.90)}
    out = {
        "n": n,
        "low_sample": True,
        "_样本局面_": f"风格卡引导：{n} 条「平均字数」记录（粗粒度，建议往该目录放原文重跑）",
        "chars": {"p10": _pct(chars_sorted, 0.10), "p50": _pct(chars_sorted, 0.5),
                  "p90": _pct(chars_sorted, 0.90)},
    }
    if sent:
        out["sent_len"] = sent
    return out


def build(root):
    written = []
    for entry in sorted(os.listdir(root)):
        sub = os.path.join(root, entry)
        if not os.path.isdir(sub) or entry.startswith("_"):
            continue
        present = [f for f in FILES if os.path.exists(os.path.join(sub, f))]
        if not present:
            continue

        out = [f"# {entry} · 读取索引", ""]
        out.append("> 这个文件是给模型看的导航，不是给人读的正文。写这个文种时，先读本文件确定章节行号，再用 read 的 offset/limit 定点读，不要整篇加载。")
        out.append("")

        for name in present:
            path = os.path.join(sub, name)
            heads, total = scan(path)
            size_kb = round(os.path.getsize(path) / 1024)
            out.append(f"## {name}（{total} 行 / {size_kb} KB）")
            out.append("")
            out.append("| 行号 | 层级 | 章节 |")
            out.append("|---:|---:|---|")
            for level, title, start, end in heads:
                indent = "└ " if level in (2, 3) else ""
                out.append(f"| {start}–{end} | h{level} | {indent}{title} |")
            out.append("")

        target = os.path.join(sub, "_目录.md")
        io.open(target, "w", encoding="utf-8").write("\n".join(out))
        written.append(target)
        print(f"OK {target}  ({len(present)} 个文件)")

    return written


def main():
    ap = argparse.ArgumentParser(description="蒸馏库目录索引 + 可选语料基线")
    ap.add_argument("--root", default=os.path.join(workspace_root(), "蒸馏库"))
    ap.add_argument("--baseline", default=None,
                    help="同时产出语料基线 JSON 到该路径，供 gw_lint.py --baseline 对照")
    args = ap.parse_args()
    if not os.path.isdir(args.root):
        print(f"ERR 目录不存在: {args.root}")
        return 1
    build(args.root)
    if args.baseline:
        data = build_baseline(args.root)
        with io.open(args.baseline, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False, indent=2)
        groups = data.get("groups", {})
        print(f"OK {args.baseline}  ({len(groups)} 个文种基线组；all={'yes' if 'all' in data else 'no'})")
        for g, st in sorted(groups.items()):
            sql = st.get("sent_len")
            sent_txt = f"{sql['p10']:g}–{sql['p90']:g}" if sql else "-"
            print(f"    {g}: n={st['n']} low_sample={st['low_sample']} "
                  f"chars {st['chars']['p10']:g}–{st['chars']['p90']:g} "
                  f"句长 {sent_txt}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
