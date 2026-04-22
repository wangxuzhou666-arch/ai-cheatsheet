"""S1 — Convert any .md files in inputs/<COURSE>/ to PDF via pandoc+xelatex.

本地阶段，零 API 成本。如果没有 .md 文件直接跳过。
原 .md 保留（可能用户还想改），但 pipeline 之后只认 .pdf。
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

from scripts.lib.config_loader import paths_for
from scripts.lib.platform_fonts import load_fonts


def run(course: str, project_root: Path) -> list[Path]:
    paths = paths_for(course, project_root)
    inputs_dir = paths["inputs"]
    if not inputs_dir.exists():
        raise FileNotFoundError(f"inputs dir not found: {inputs_dir}")

    md_files = sorted(inputs_dir.glob("*.md"))
    if not md_files:
        print(f"[S1] no .md files in {inputs_dir}, skipping")
        return []

    if shutil.which("pandoc") is None:
        raise RuntimeError(
            "pandoc not found on PATH. install with: brew/scoop install pandoc"
        )

    fonts = load_fonts(project_root / "configs" / "default.yaml")
    generated: list[Path] = []
    for md in md_files:
        pdf = md.with_suffix(".pdf")
        if pdf.exists() and pdf.stat().st_mtime >= md.stat().st_mtime:
            print(f"[S1] up-to-date: {pdf.name}")
            generated.append(pdf)
            continue
        cmd = [
            "pandoc",
            str(md),
            "-o",
            str(pdf),
            "--pdf-engine=xelatex",
            "-V",
            f"mainfont={fonts['main']}",
            "-V",
            f"monofont={fonts['mono']}",
            "-V",
            "geometry:margin=1.6cm",
        ]
        print(f"[S1] pandoc {md.name} -> {pdf.name}")
        subprocess.run(cmd, check=True)
        generated.append(pdf)
    return generated


if __name__ == "__main__":
    import sys

    if len(sys.argv) != 2:
        print("usage: python -m scripts.s1_md2pdf <COURSE>")
        sys.exit(1)
    run(sys.argv[1], Path(__file__).resolve().parent.parent)
