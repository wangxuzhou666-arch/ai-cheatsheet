"""S6 — Inject body + platform fonts into base.tex, compile with tectonic.

本地阶段，零 API 成本。编译完得到 outputs/<COURSE>/cheatsheet.pdf（矢量）。
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

from scripts.lib.config_loader import load_config, paths_for
from scripts.lib.platform_fonts import load_fonts


def _inject(template: str, replacements: dict[str, str]) -> str:
    for key, value in replacements.items():
        template = template.replace(f"%%{key}%%", value)
    return template


# LaTeX 不认大多数 emoji（Microsoft YaHei 等中文字体不包含 emoji blocks）。
# Formatter 偶尔会把 markdown 里的 emoji 漏进 LaTeX —— 在这里 reactive 修复。
_EMOJI_FALLBACK = {
    "🎯": r"\textbf{★}",
    "📊": r"\textbf{■}",
    "✅": r"\textbf{◆}",
    "📍": r"\textbf{▶}",
    "🔑": r"\textbf{◆}",
    "📈": r"\textbf{▲}",
    "📉": r"\textbf{▼}",
    "⭐": r"\textbf{★}",
    "⚠️": r"\textbf{!}",
    "⚠": r"\textbf{!}",
    "✓": r"\checkmark",
    "✗": r"$\times$",
    "🔥": r"\textbf{★}",
    "💡": r"\textbf{!}",
    "📝": r"\textbf{§}",
}


def _sanitize_body(body: str) -> str:
    # 1. emoji → ASCII/Unicode fallback with font coverage
    for emoji, replacement in _EMOJI_FALLBACK.items():
        body = body.replace(emoji, replacement)
    # 2. raggedright/left/centering in tabularx need \arraybackslash so \\ works
    body = body.replace(r">{\raggedright}X", r">{\raggedright\arraybackslash}X")
    body = body.replace(r">{\raggedleft}X", r">{\raggedleft\arraybackslash}X")
    body = body.replace(r">{\centering}X", r">{\centering\arraybackslash}X")
    # 3. strip any remaining non-BMP (mostly emoji surrogates)
    body = "".join(c if ord(c) < 0x10000 else "?" for c in body)
    return body


def run(course: str, project_root: Path) -> dict:
    cfg = load_config(course, project_root)
    paths = paths_for(course, project_root)
    cache_dir = paths["cache"]
    outputs_dir = paths["outputs"]
    outputs_dir.mkdir(parents=True, exist_ok=True)

    body_path = cache_dir / "cheatsheet_body.tex"
    if not body_path.exists():
        raise FileNotFoundError(f"run S5 first; missing {body_path}")

    templates_dir = paths["templates"]
    base_tex = (templates_dir / "base.tex").read_text(encoding="utf-8")
    body = body_path.read_text(encoding="utf-8")
    body = _sanitize_body(body)

    fonts = load_fonts(project_root / "configs" / "default.yaml")
    rendered = _inject(
        base_tex,
        {
            "FONT_MAIN": fonts["main"],
            "FONT_SANS": fonts["sans"],
            "FONT_MONO": fonts["mono"],
            "TITLE": cfg.get("title", course),
            "SUBTITLE": cfg.get("subtitle", ""),
            "AUTHOR": cfg.get("metadata", {}).get("author", "Colar"),
            "CONTENT": body,
        },
    )

    tex_path = cache_dir / "cheatsheet.tex"
    tex_path.write_text(rendered, encoding="utf-8")

    # styles.sty must be next to the main tex at compile time
    shutil.copy(templates_dir / "styles.sty", cache_dir / "styles.sty")

    if shutil.which("tectonic") is None:
        raise RuntimeError(
            "tectonic not found on PATH.\n"
            "  macOS:   brew install tectonic\n"
            "  Windows: scoop install tectonic\n"
            "  Linux:   cargo install tectonic"
        )

    print(f"[S6] compiling {tex_path.name} with tectonic...")
    result = subprocess.run(
        [
            "tectonic",
            "-X",
            "compile",
            "--outdir",
            str(cache_dir),
            "--keep-logs",
            str(tex_path),
        ],
        capture_output=True,
        text=True,
    )
    # 始终保存 tectonic 的 stdout+stderr，S7 要 grep "Missing character" 等 warning
    tectonic_out = (result.stdout or "") + "\n--- STDERR ---\n" + (result.stderr or "")
    (cache_dir / "tectonic.out").write_text(tectonic_out, encoding="utf-8", errors="replace")

    if result.returncode != 0:
        log_path = cache_dir / "cheatsheet.log"
        print(result.stderr)
        raise RuntimeError(
            f"tectonic failed (exit {result.returncode}). See {log_path} for details."
        )

    src_pdf = cache_dir / "cheatsheet.pdf"
    dst_pdf = outputs_dir / "cheatsheet.pdf"
    shutil.copy(src_pdf, dst_pdf)
    print(f"[S6] rendered → {dst_pdf}")
    return {"pdf": str(dst_pdf), "tex": str(tex_path)}


if __name__ == "__main__":
    import sys

    if len(sys.argv) != 2:
        print("usage: python -m scripts.s6_render <COURSE>")
        sys.exit(1)
    run(sys.argv[1], Path(__file__).resolve().parent.parent)
