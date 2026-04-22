"""ai-cheatsheet CLI entry point.

Usage:
    python -m scripts.cli run --course ESE650
    python -m scripts.cli run --course ESE650 --dry-run
    python -m scripts.cli qa --course ESE650
    python -m scripts.cli doctor
"""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

import click
from dotenv import load_dotenv

from scripts.lib.config_loader import load_config, paths_for
from scripts.lib.cost_tracker import BudgetExceeded, CostTracker
from scripts.lib.platform_fonts import detect_platform, load_fonts

PROJECT_ROOT = Path(__file__).resolve().parent.parent


@click.group()
def main() -> None:
    """AI Cheatsheet Generator — course PDFs → 6-page cheatsheet."""


@main.command()
def doctor() -> None:
    """Check environment prerequisites."""
    click.echo("=== ai-cheatsheet doctor ===")
    ok = True

    platform = detect_platform()
    click.echo(f"platform: {platform}")

    try:
        fonts = load_fonts(PROJECT_ROOT / "configs" / "default.yaml")
        click.echo(f"fonts: main={fonts['main']}, mono={fonts['mono']}")
    except Exception as e:
        click.echo(f"✗ fonts config: {e}", err=True)
        ok = False

    # tectonic is required (LaTeX compile). pandoc only needed if any .md in inputs/.
    tectonic_path = shutil.which("tectonic")
    if tectonic_path:
        click.echo(f"✓ tectonic: {tectonic_path}")
    else:
        click.echo("✗ tectonic: NOT FOUND (required for LaTeX compile)", err=True)
        ok = False

    pandoc_path = shutil.which("pandoc")
    if pandoc_path:
        click.echo(f"✓ pandoc: {pandoc_path}")
    else:
        click.echo("⚠  pandoc: not found (optional — only needed if inputs/<COURSE>/ has .md files)")

    load_dotenv(PROJECT_ROOT / ".env")
    import os

    key = os.environ.get("ANTHROPIC_API_KEY", "")
    if key.startswith("sk-ant-") and len(key) > 50 and not key.endswith("..."):
        click.echo(f"✓ ANTHROPIC_API_KEY: set ({len(key)} chars)")
    elif key.endswith("...") or key == "sk-ant-api03-...":
        click.echo("✗ ANTHROPIC_API_KEY: still placeholder. edit .env with your real key", err=True)
        ok = False
    else:
        click.echo("✗ ANTHROPIC_API_KEY: not set. run: cp .env.example .env && edit", err=True)
        ok = False

    sys.exit(0 if ok else 1)


@main.command()
@click.option("--course", required=True, help="course name (matches configs/courses/<name>.yaml)")
@click.option("--dry-run", is_flag=True, help="only S1+S2, estimate cost, no API calls")
@click.option("--skip-s1", is_flag=True, help="skip md→pdf (use if only .pdf inputs)")
@click.option("--yes", is_flag=True, help="skip cost confirmation prompt (for non-interactive runs)")
def run(course: str, dry_run: bool, skip_s1: bool, yes: bool) -> None:
    """Run the full pipeline for a course."""
    from scripts import s1_md2pdf, s2_parse, s3_extract, s4_condense, s5_format, s6_render, s7_qa

    tracker = CostTracker.from_config(PROJECT_ROOT / "configs" / "default.yaml")

    try:
        if not skip_s1:
            s1_md2pdf.run(course, PROJECT_ROOT)
        s2_summary = s2_parse.run(course, PROJECT_ROOT)

        cfg = load_config(course, PROJECT_ROOT)
        est_input = s2_summary["total_est_tokens"]
        est_extract = tracker.estimate(cfg["models"]["extractor"], est_input, 5000)
        est_condense = tracker.estimate(cfg["models"]["condenser"], 25000, 5000)
        est_format = tracker.estimate(cfg["models"]["formatter"], 8000, 8000)
        est_total = est_extract + est_condense + est_format

        click.echo(f"\n=== Cost estimate ===")
        click.echo(f"  S3 Extractor  ({cfg['models']['extractor']}): ~${est_extract:.3f}")
        click.echo(f"  S4 Condenser  ({cfg['models']['condenser']}): ~${est_condense:.3f}")
        click.echo(f"  S5 Formatter  ({cfg['models']['formatter']}): ~${est_format:.3f}")
        click.echo(f"  Total worst-case (no cache): ~${est_total:.3f}")
        click.echo(f"  Budget ceiling: ${tracker.max_usd:.2f}")

        if est_total > tracker.max_usd:
            click.echo(
                f"⚠️  worst-case estimate exceeds budget; cache hits should bring it down. "
                f"Add --yes to force or raise max_usd in default.yaml",
                err=True,
            )

        if dry_run:
            click.echo("\n[dry-run] stopping before API calls.")
            return

        if not yes:
            click.confirm(f"\nproceed with real API calls (up to ${tracker.max_usd:.2f})?", abort=True)
        else:
            click.echo(f"\n[--yes] proceeding with API calls (budget ${tracker.max_usd:.2f})")

        s3_extract.run(course, PROJECT_ROOT, tracker)
        s4_condense.run(course, PROJECT_ROOT, tracker)
        s5_format.run(course, PROJECT_ROOT, tracker)
        s6_render.run(course, PROJECT_ROOT)
        qa = s7_qa.run(course, PROJECT_ROOT)

        click.echo(f"\n=== Summary ===")
        click.echo(f"  actual cost: ${tracker.spent_usd:.4f}")
        click.echo(f"  QA:          {'PASS' if qa['overall_pass'] else 'FAIL'}")
        paths = paths_for(course, PROJECT_ROOT)
        click.echo(f"  output:      {paths['outputs']/'cheatsheet.pdf'}")
    except BudgetExceeded as e:
        click.echo(f"\n✗ {e}", err=True)
        click.echo(f"partial cost: ${tracker.spent_usd:.4f}", err=True)
        sys.exit(2)


@main.command()
@click.option("--course", required=True)
def qa(course: str) -> None:
    """Run QA only (requires S6 output to exist)."""
    from scripts import s7_qa

    result = s7_qa.run(course, PROJECT_ROOT)
    sys.exit(0 if result["overall_pass"] else 1)


if __name__ == "__main__":
    main()
