"""S7 — QA the rendered PDF.

Checks:
1. 页数 <= max_pages
2. 所有字体都嵌入了（pdffonts 验证）
3. 文本都是真·矢量可选中（避免栅格化）
4. 溢出检查（最后一页下边缘是否有 text block 过近）

输出 outputs/<COURSE>/qa_report.json + 控制台人类可读 summary。
重叠检测（OpenCV 方案）留作 v0.3 迭代。
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import fitz  # PyMuPDF

from scripts.lib.config_loader import load_config, paths_for


def _check_font_embedding(doc: fitz.Document) -> tuple[bool, list[str]]:
    missing: list[str] = []
    seen: set[str] = set()
    for page in doc:
        for font_info in page.get_fonts(full=True):
            # tuple: (xref, ext, type, basefont, name, encoding, referencer)
            xref = font_info[0]
            basefont = font_info[3]
            if basefont in seen:
                continue
            seen.add(basefont)
            font_obj = doc.extract_font(xref)
            # font_obj: (basefont, ext, type, bytes)
            font_bytes = font_obj[3] if len(font_obj) > 3 else None
            if not font_bytes:
                missing.append(basefont)
    return (len(missing) == 0), missing


def _check_text_selectable(doc: fitz.Document) -> tuple[bool, list[int]]:
    """Pages with no text layer are raster-only (bad)."""
    empty_pages: list[int] = []
    for i, page in enumerate(doc, start=1):
        if not page.get_text("text").strip():
            empty_pages.append(i)
    return (len(empty_pages) == 0), empty_pages


def _check_last_page_overflow(doc: fitz.Document, margin_bottom: float = 28.0) -> tuple[bool, float]:
    """Last page — is bottom-most text block dangerously close to page edge?"""
    if len(doc) == 0:
        return True, 0.0
    last = doc[-1]
    blocks = last.get_text("blocks")
    if not blocks:
        return True, 0.0
    page_height = last.rect.height
    max_y_bottom = max(b[3] for b in blocks)  # y1 is index 3
    distance = page_height - max_y_bottom
    return distance >= margin_bottom, distance


def run(course: str, project_root: Path) -> dict[str, Any]:
    cfg = load_config(course, project_root)
    paths = paths_for(course, project_root)
    pdf_path = paths["outputs"] / "cheatsheet.pdf"

    if not pdf_path.exists():
        raise FileNotFoundError(f"no PDF at {pdf_path}; run S6 first")

    doc = fitz.open(pdf_path)
    page_count = len(doc)
    max_pages = cfg["layout"]["max_pages"]

    pages_ok = page_count <= max_pages
    fonts_ok, missing_fonts = _check_font_embedding(doc)
    text_ok, empty_pages = _check_text_selectable(doc)
    overflow_ok, bottom_gap = _check_last_page_overflow(doc)

    doc.close()

    overall = pages_ok and fonts_ok and text_ok and overflow_ok
    report = {
        "pdf": str(pdf_path),
        "overall_pass": overall,
        "checks": {
            "page_count": {
                "pass": pages_ok,
                "actual": page_count,
                "limit": max_pages,
            },
            "font_embedding": {
                "pass": fonts_ok,
                "missing_fonts": missing_fonts,
            },
            "text_selectable": {
                "pass": text_ok,
                "raster_only_pages": empty_pages,
            },
            "bottom_overflow": {
                "pass": overflow_ok,
                "bottom_gap_pt": round(bottom_gap, 2),
                "min_required_pt": 28.0,
            },
        },
    }

    out_path = paths["outputs"] / "qa_report.json"
    out_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    print("\n=== S7 QA Report ===")
    tick = "✓" if overall else "✗"
    print(f"{tick} overall: {'PASS' if overall else 'FAIL'}")
    print(f"  pages:    {page_count}/{max_pages} {'✓' if pages_ok else '✗'}")
    print(f"  fonts:    {'✓ all embedded' if fonts_ok else f'✗ missing {missing_fonts}'}")
    print(f"  text:     {'✓ selectable' if text_ok else f'✗ raster pages {empty_pages}'}")
    print(f"  overflow: gap={bottom_gap:.1f}pt {'✓' if overflow_ok else '✗ (too close to edge)'}")
    print(f"\nreport → {out_path}\n")
    return report


if __name__ == "__main__":
    import sys

    if len(sys.argv) != 2:
        print("usage: python -m scripts.s7_qa <COURSE>")
        sys.exit(1)
    run(sys.argv[1], Path(__file__).resolve().parent.parent)
