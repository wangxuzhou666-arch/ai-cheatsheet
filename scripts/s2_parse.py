"""S2 — Parse all PDFs in inputs/<COURSE>/ into cache/<COURSE>/chunks.jsonl.

本地阶段，零 API 成本。
1. 按 include_lectures 过滤（按文件名前缀匹配）
2. PyMuPDF 抽文本 + 清洗页眉页脚
3. 扫 prompt-injection 模式
4. 估 token 量（4 chars ≈ 1 token 粗估，给 S3 做预算）
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import fitz  # PyMuPDF

from scripts.lib.config_loader import load_config, paths_for
from scripts.lib.pdf_scan import scan


def _estimate_tokens(text: str) -> int:
    # 粗估：英文 ~4 chars/token，中文 ~1.5 chars/token，混合取 3
    return max(1, len(text) // 3)


def _clean_text(text: str) -> str:
    # 去掉连续空行
    text = re.sub(r"\n{3,}", "\n\n", text)
    # 去掉孤立的页码行（纯数字 1-3 位）
    text = re.sub(r"\n\s*\d{1,3}\s*\n", "\n", text)
    # 合并被换行拆的英文单词（"word-\nword" → "wordword"）
    text = re.sub(r"(\w)-\n(\w)", r"\1\2", text)
    return text.strip()


def _match_lecture_filter(filename: str, include: list[str] | None) -> bool:
    if include is None:
        return True
    # 任何 include prefix 出现在文件名中即命中
    name = filename.lower()
    return any(prefix.lower() in name for prefix in include)


def _extract_pdf(pdf_path: Path) -> tuple[str, int]:
    """Return (cleaned_text, page_count)."""
    doc = fitz.open(pdf_path)
    pages = [page.get_text("text") for page in doc]
    page_count = len(doc)
    doc.close()
    joined = "\n\n".join(pages)
    return _clean_text(joined), page_count


def run(course: str, project_root: Path) -> dict:
    cfg = load_config(course, project_root)
    paths = paths_for(course, project_root)
    inputs_dir = paths["inputs"]
    cache_dir = paths["cache"]
    cache_dir.mkdir(parents=True, exist_ok=True)

    if not inputs_dir.exists():
        raise FileNotFoundError(f"inputs dir not found: {inputs_dir}")

    pdfs = sorted(inputs_dir.glob("*.pdf"))
    include = cfg.get("include_lectures")
    selected = [p for p in pdfs if _match_lecture_filter(p.name, include)]

    if not selected:
        raise FileNotFoundError(
            f"no PDFs matched in {inputs_dir} (include_lectures={include})"
        )

    chunks_path = cache_dir / "chunks.jsonl"
    scan_path = cache_dir / "injection_scan.txt"

    chunks = []
    flagged_total = []
    total_chars = 0
    total_tokens = 0

    for pdf in selected:
        text, pages = _extract_pdf(pdf)
        scan_result = scan(text)
        tokens = _estimate_tokens(text)
        chunk = {
            "source": pdf.name,
            "pages": pages,
            "chars": len(text),
            "est_tokens": tokens,
            "text": text,
            "injection_flagged": scan_result.flagged,
        }
        chunks.append(chunk)
        total_chars += len(text)
        total_tokens += tokens
        if scan_result.flagged:
            flagged_total.append((pdf.name, scan_result.report()))
        print(f"[S2] {pdf.name}: {pages}p, {len(text):,} chars, ~{tokens:,} tokens")

    with chunks_path.open("w", encoding="utf-8") as f:
        for chunk in chunks:
            f.write(json.dumps(chunk, ensure_ascii=False) + "\n")

    if flagged_total:
        with scan_path.open("w", encoding="utf-8") as f:
            for name, report in flagged_total:
                f.write(f"### {name}\n{report}\n\n")
        print(f"⚠️  injection scan: {len(flagged_total)} file(s) flagged → {scan_path}")
    else:
        scan_path.write_text("✓ no injection patterns detected\n", encoding="utf-8")

    summary = {
        "course": course,
        "pdf_count": len(selected),
        "total_chars": total_chars,
        "total_est_tokens": total_tokens,
        "chunks_path": str(chunks_path),
        "flagged_files": [name for name, _ in flagged_total],
    }
    (cache_dir / "s2_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(
        f"[S2] done: {len(selected)} PDF(s), {total_chars:,} chars, "
        f"~{total_tokens:,} tokens → {chunks_path}"
    )
    return summary


if __name__ == "__main__":
    import sys

    if len(sys.argv) != 2:
        print("usage: python -m scripts.s2_parse <COURSE>")
        sys.exit(1)
    run(sys.argv[1], Path(__file__).resolve().parent.parent)
