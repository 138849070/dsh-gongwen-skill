#!/usr/bin/env python3
"""把公文范文批量转成纯文本，并生成蒸馏清单。

支持 .docx / .txt / .md / .pdf；.doc 请先另存为 .docx。
用法：
  python extract_corpus.py --source "<WORKSPACE>\\范文库" --out "<WORKSPACE>\\蒸馏库"

默认路径优先读环境变量 GONGWEN_WORKSPACE（安装脚本会写入），
没有时回退到 ~/Documents/公文写作。
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from datetime import datetime
from pathlib import Path

SUPPORTED = {".docx", ".txt", ".md", ".pdf"}


def workspace_root() -> Path:
    root = os.environ.get("GONGWEN_WORKSPACE")
    if root:
        return Path(root)
    cwd = Path.cwd()
    if (cwd / "范文库").is_dir() or (cwd / "蒸馏库").is_dir():
        return cwd
    return Path(os.path.join(os.path.expanduser("~"), "Documents", "公文写作"))


def read_text(path: Path) -> str:
    for enc in ("utf-8-sig", "utf-8", "gb18030"):
        try:
            return path.read_text(encoding=enc)
        except UnicodeDecodeError:
            continue
    return path.read_text(encoding="utf-8", errors="replace")


def read_docx(path: Path) -> str:
    from docx import Document

    doc = Document(str(path))
    parts: list[str] = []
    for p in doc.paragraphs:
        if p.text.strip():
            parts.append(p.text.strip())
    for table in doc.tables:
        for row in table.rows:
            cells = [c.text.strip().replace("\n", " ") for c in row.cells]
            if any(cells):
                parts.append(" | ".join(cells))
    return "\n".join(parts)


def read_pdf(path: Path) -> str:
    try:
        from pypdf import PdfReader
    except ImportError:
        try:
            from PyPDF2 import PdfReader  # type: ignore
        except ImportError as exc:
            raise RuntimeError("缺少 pypdf/PyPDF2，无法读取 PDF") from exc

    reader = PdfReader(str(path))
    parts = []
    for page in reader.pages:
        text = page.extract_text() or ""
        if text.strip():
            parts.append(text.strip())
    return "\n".join(parts)


def extract(path: Path) -> str:
    ext = path.suffix.lower()
    if ext == ".docx":
        return read_docx(path)
    if ext == ".pdf":
        return read_pdf(path)
    if ext in {".txt", ".md"}:
        return read_text(path)
    raise RuntimeError(f"不支持的格式：{ext}")


def normalize(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[ \t\u3000]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def stats(text: str) -> dict:
    paragraphs = [p.strip() for p in text.split("\n") if p.strip()]
    body = "\n".join(paragraphs)
    chars = len(re.sub(r"\s", "", body))
    sentences = [s for s in re.split(r"[。！？；]", body) if s.strip()]
    avg_len = round(chars / len(sentences), 1) if sentences else 0
    title = paragraphs[0] if paragraphs else ""
    first = paragraphs[1] if len(paragraphs) > 1 else ""
    last = paragraphs[-1] if paragraphs else ""
    return {
        "chars": chars,
        "paragraphs": len(paragraphs),
        "sentences": len(sentences),
        "avg_sentence_len": avg_len,
        "title": title,
        "first_para": first[:200],
        "last_para": last[:200],
    }


def safe_name(index: int, path: Path) -> str:
    stem = re.sub(r"[\\/:*?\"<>|]", "_", path.stem)
    stem = re.sub(r"\s+", "_", stem)[:60]
    return f"{index:03d}-{stem}.txt"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", default=str(workspace_root() / "范文库"))
    parser.add_argument("--out", default=str(workspace_root() / "蒸馏库"))
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()

    source = Path(args.source)
    out = Path(args.out)
    raw_dir = out / "_raw"
    raw_dir.mkdir(parents=True, exist_ok=True)

    if not source.exists():
        print(f"源目录不存在：{source}", file=sys.stderr)
        return 2

    files = sorted(
        p for p in source.rglob("*") if p.is_file() and p.suffix.lower() in SUPPORTED
    )
    if not files:
        print(f"没有找到支持的文件（{', '.join(sorted(SUPPORTED))}）：{source}")
        return 0

    manifest = []
    failed = []
    for i, path in enumerate(files, 1):
        try:
            text = normalize(extract(path))
            if not text:
                raise RuntimeError("提取结果为空")
            raw_path = raw_dir / safe_name(i, path)
            if raw_path.exists() and not args.force:
                raw_path = raw_dir / f"{i:03d}-{re.sub(r'[^0-9A-Za-z一-龥]+', '_', path.stem)[:50]}-{i}.txt"
            raw_path.write_text(text, encoding="utf-8")
            item = {
                "id": f"{i:03d}",
                "source": str(path),
                "name": path.name,
                "ext": path.suffix.lower(),
                "raw": str(raw_path),
                **stats(text),
            }
            manifest.append(item)
            print(f"[{i:03d}] OK  {path.name}  {item['chars']} 字 / {item['paragraphs']} 段")
        except Exception as exc:  # noqa: BLE001
            failed.append({"source": str(path), "error": str(exc)})
            print(f"[{i:03d}] FAIL {path.name}: {exc}", file=sys.stderr)

    manifest_path = out / "_manifest.json"
    payload = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "source": str(source),
        "total": len(files),
        "ok": len(manifest),
        "failed": len(failed),
        "files": manifest,
        "errors": failed,
    }
    manifest_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n清单：{manifest_path}")
    print(f"成功 {len(manifest)} / {len(files)}，失败 {len(failed)}")
    if failed:
        print("失败列表：")
        for item in failed:
            print(f"  - {item['source']}: {item['error']}")
    return 0 if not failed else 1


if __name__ == "__main__":
    raise SystemExit(main())
