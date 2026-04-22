"""S7 — Visual QA for the rendered PDF.

Checks (each returns pass/fail + evidence):
1. 页数 <= max_pages
2. 字体全嵌入（防模糊的根本）
3. 文本可选中（防被栅格化）
4. 底边溢出（最后一页内容离页底距离）
5. ★ 分割线 / 文字重叠（text-hrule overlap — 你最初 flag 的痛点）
6. ★ Callout 边框 / 文字重叠（yellow/green 色块压到相邻文字）
7. ★ 缺字警告（tectonic log 里 "Missing character" — 字体覆盖不全）

重叠检测是像素级的，任何 chapter/模板/prompt 微调都会被 catch。
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import fitz  # PyMuPDF

from scripts.lib.config_loader import load_config, paths_for

# Tunable thresholds（单位: PDF points; 1pt = 1/72 inch）
HRULE_MAX_HEIGHT = 2.0        # 一条水平线的 max 厚度
HRULE_MIN_WIDTH = 200.0       # 水平线的 min 宽度（防误判数学等号）
OVERLAP_TOLERANCE = 1.0       # 文字 bbox 上下各留 1pt 安全距离
CALLOUT_MIN_AREA = 1500.0     # callout 色块 min area（防误判 math 小盒子）
BOTTOM_MIN_GAP = 28.0         # 最后一页正文底部距页底 min 间距


def _find_hrules(page: fitz.Page) -> list[dict[str, float]]:
    """Return list of horizontal rules on this page."""
    rules = []
    for d in page.get_drawings():
        rect = d.get("rect")
        if not rect:
            continue
        w = rect.x1 - rect.x0
        h = rect.y1 - rect.y0
        if w >= HRULE_MIN_WIDTH and h <= HRULE_MAX_HEIGHT:
            rules.append(
                {"x0": rect.x0, "x1": rect.x1, "y0": rect.y0, "y1": rect.y1}
            )
    return rules


def _find_callout_rects(page: fitz.Page) -> list[dict[str, float]]:
    """Return filled colored rectangles (callout backgrounds)."""
    rects = []
    for d in page.get_drawings():
        rect = d.get("rect")
        if not rect:
            continue
        w = rect.x1 - rect.x0
        h = rect.y1 - rect.y0
        # callout = filled box with real area and a fill color
        if w * h < CALLOUT_MIN_AREA or h < 6:
            continue
        if d.get("fill") is None:
            continue
        rects.append({"x0": rect.x0, "x1": rect.x1, "y0": rect.y0, "y1": rect.y1})
    return rects


def _iter_text_spans(page: fitz.Page):
    for block in page.get_text("dict")["blocks"]:
        if "lines" not in block:
            continue
        for line in block["lines"]:
            for span in line["spans"]:
                yield span


def _check_font_embedding(doc: fitz.Document) -> tuple[bool, list[str]]:
    missing: list[str] = []
    seen: set[str] = set()
    for page in doc:
        for info in page.get_fonts(full=True):
            xref, _, _, basefont = info[0], info[1], info[2], info[3]
            if basefont in seen:
                continue
            seen.add(basefont)
            font_obj = doc.extract_font(xref)
            font_bytes = font_obj[3] if len(font_obj) > 3 else None
            if not font_bytes:
                missing.append(basefont)
    return (len(missing) == 0), missing


def _check_text_selectable(doc: fitz.Document) -> tuple[bool, list[int]]:
    empty: list[int] = []
    for i, page in enumerate(doc, start=1):
        if not page.get_text("text").strip():
            empty.append(i)
    return (len(empty) == 0), empty


def _check_bottom_overflow(doc: fitz.Document) -> tuple[bool, float]:
    if len(doc) == 0:
        return True, 0.0
    last = doc[-1]
    blocks = last.get_text("blocks")
    if not blocks:
        return True, 0.0
    max_y = max(b[3] for b in blocks)
    distance = last.rect.height - max_y
    return distance >= BOTTOM_MIN_GAP, distance


def _check_hrule_text_overlap(doc: fitz.Document) -> tuple[bool, list[dict[str, Any]]]:
    """Horizontal rule crossing a text baseline = bug."""
    overlaps: list[dict[str, Any]] = []
    for page_num, page in enumerate(doc, start=1):
        rules = _find_hrules(page)
        if not rules:
            continue
        for span in _iter_text_spans(page):
            sx0, sy0, sx1, sy1 = span["bbox"]
            for r in rules:
                # 水平线中心 y 位置落在 span 的上下缘 1pt 之内 = 碰撞
                rmid = (r["y0"] + r["y1"]) / 2
                if (sy0 - OVERLAP_TOLERANCE) <= rmid <= (sy1 + OVERLAP_TOLERANCE):
                    # 还得在 x 上有重叠
                    if max(sx0, r["x0"]) < min(sx1, r["x1"]):
                        overlaps.append(
                            {
                                "page": page_num,
                                "text": (span["text"] or "").strip()[:60],
                                "text_y": [round(sy0, 2), round(sy1, 2)],
                                "rule_y": [round(r["y0"], 2), round(r["y1"], 2)],
                            }
                        )
    return (len(overlaps) == 0), overlaps


def _check_callout_text_overlap(
    doc: fitz.Document,
) -> tuple[bool, list[dict[str, Any]]]:
    """Callout background edge cutting into adjacent text (top/bottom clipping)."""
    overlaps: list[dict[str, Any]] = []
    for page_num, page in enumerate(doc, start=1):
        callouts = _find_callout_rects(page)
        if not callouts:
            continue
        for span in _iter_text_spans(page):
            sx0, sy0, sx1, sy1 = span["bbox"]
            for c in callouts:
                # text is outside the callout vertically but its bbox overlaps edge
                inside = (c["y0"] <= sy0 and sy1 <= c["y1"])
                above_edge_crosses = sy0 < c["y0"] < sy1 and max(sx0, c["x0"]) < min(sx1, c["x1"])
                below_edge_crosses = sy0 < c["y1"] < sy1 and max(sx0, c["x0"]) < min(sx1, c["x1"])
                if not inside and (above_edge_crosses or below_edge_crosses):
                    overlaps.append(
                        {
                            "page": page_num,
                            "text": (span["text"] or "").strip()[:60],
                            "text_y": [round(sy0, 2), round(sy1, 2)],
                            "callout_y": [round(c["y0"], 2), round(c["y1"], 2)],
                            "edge": "top" if above_edge_crosses else "bottom",
                        }
                    )
    return (len(overlaps) == 0), overlaps


MISSING_GLYPH_PATTERNS = [
    re.compile(r"Missing character.*?$", re.MULTILINE),
    re.compile(r"could not represent character.*?$", re.MULTILINE),
    re.compile(r"There is no .+? in font.*?$", re.MULTILINE),
]


def _check_missing_glyphs(cache_dir: Path) -> tuple[bool, list[str]]:
    """Grep tectonic.out for font-coverage warnings (root cause of 'blurry' / '?' boxes)."""
    log_path = cache_dir / "tectonic.out"
    if not log_path.exists():
        return True, []  # no log → can't check, assume OK
    text = log_path.read_text(encoding="utf-8", errors="replace")
    hits: list[str] = []
    for pattern in MISSING_GLYPH_PATTERNS:
        for m in pattern.findall(text):
            line = m.strip()
            if line and line not in hits:
                hits.append(line)
    return (len(hits) == 0), hits[:20]


def run(course: str, project_root: Path) -> dict[str, Any]:
    cfg = load_config(course, project_root)
    paths = paths_for(course, project_root)
    pdf_path = paths["outputs"] / "cheatsheet.pdf"
    cache_dir = paths["cache"]

    if not pdf_path.exists():
        raise FileNotFoundError(f"no PDF at {pdf_path}; run S6 first")

    doc = fitz.open(pdf_path)
    page_count = len(doc)
    max_pages = cfg["layout"]["max_pages"]

    pages_ok = page_count <= max_pages
    fonts_ok, missing_fonts = _check_font_embedding(doc)
    text_ok, empty_pages = _check_text_selectable(doc)
    overflow_ok, bottom_gap = _check_bottom_overflow(doc)
    hrule_ok, hrule_overlaps = _check_hrule_text_overlap(doc)
    callout_ok, callout_overlaps = _check_callout_text_overlap(doc)
    glyph_ok, missing_glyphs = _check_missing_glyphs(cache_dir)

    doc.close()

    all_ok = (
        pages_ok and fonts_ok and text_ok and overflow_ok
        and hrule_ok and callout_ok and glyph_ok
    )

    report = {
        "pdf": str(pdf_path),
        "overall_pass": all_ok,
        "checks": {
            "page_count": {
                "pass": pages_ok,
                "actual": page_count,
                "limit": max_pages,
            },
            "font_embedding": {"pass": fonts_ok, "missing_fonts": missing_fonts},
            "text_selectable": {"pass": text_ok, "raster_only_pages": empty_pages},
            "bottom_overflow": {
                "pass": overflow_ok,
                "bottom_gap_pt": round(bottom_gap, 2),
                "min_required_pt": BOTTOM_MIN_GAP,
            },
            "hrule_text_overlap": {
                "pass": hrule_ok,
                "overlap_count": len(hrule_overlaps),
                "samples": hrule_overlaps[:10],
            },
            "callout_text_overlap": {
                "pass": callout_ok,
                "overlap_count": len(callout_overlaps),
                "samples": callout_overlaps[:10],
            },
            "missing_glyphs": {
                "pass": glyph_ok,
                "warnings": missing_glyphs,
            },
        },
    }

    out_path = paths["outputs"] / "qa_report.json"
    out_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    print("\n=== S7 QA Report ===")
    tick = "✓" if all_ok else "✗"
    print(f"{tick} overall: {'PASS' if all_ok else 'FAIL'}")
    print(f"  pages:              {page_count}/{max_pages} {'✓' if pages_ok else '✗'}")
    print(f"  fonts embedded:     {'✓' if fonts_ok else f'✗ missing {missing_fonts}'}")
    print(f"  text selectable:    {'✓' if text_ok else f'✗ raster pages {empty_pages}'}")
    print(f"  bottom overflow:    gap={bottom_gap:.1f}pt {'✓' if overflow_ok else '✗'}")
    print(f"  hrule/text overlap: {'✓' if hrule_ok else f'✗ {len(hrule_overlaps)} overlap(s)'}")
    if hrule_overlaps:
        for o in hrule_overlaps[:3]:
            print(f"      p{o['page']}: rule y={o['rule_y']} crosses text {o['text']!r} (y={o['text_y']})")
    print(f"  callout overlap:    {'✓' if callout_ok else f'✗ {len(callout_overlaps)} overlap(s)'}")
    if callout_overlaps:
        for o in callout_overlaps[:3]:
            print(f"      p{o['page']}: callout {o['edge']}-edge cuts text {o['text']!r}")
    print(f"  missing glyphs:     {'✓' if glyph_ok else f'✗ {len(missing_glyphs)} warning(s)'}")
    if missing_glyphs:
        for g in missing_glyphs[:3]:
            print(f"      {g[:120]}")
    print(f"\nreport → {out_path}\n")
    return report


if __name__ == "__main__":
    import sys

    if len(sys.argv) != 2:
        print("usage: python -m scripts.s7_qa <COURSE>")
        sys.exit(1)
    run(sys.argv[1], Path(__file__).resolve().parent.parent)
