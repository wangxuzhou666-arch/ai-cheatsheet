"""S5 — Convert cheatsheet.md to LaTeX body via Haiku + few-shot prompting.

Few-shot example pair (ese650_input.md ↔ ese650_output.tex body) is CACHED —
same-course re-runs pay 0.1x. Output is just the body; s6_render.py injects
it into base.tex with platform-specific fonts.
"""

from __future__ import annotations

import os
import re
from pathlib import Path

import anthropic
from dotenv import load_dotenv

from scripts.lib.config_loader import load_config, paths_for
from scripts.lib.cost_tracker import CostTracker
from scripts.lib.prompt_cache import cached_block, extract_usage


def _extract_tex_body(full_tex: str) -> str:
    """Strip preamble, header \\begin{center} block, and \\end{document}.

    Keep everything from the first \\section{...} to just before \\end{document}.
    """
    # Find first \section
    match = re.search(r"%\s*=+\s*CH\d+\s*=+\s*%|\\section\{", full_tex)
    if not match:
        return full_tex
    body_start = match.start()
    body = full_tex[body_start:]

    # Trim \end{document}
    end_idx = body.rfind(r"\end{document}")
    if end_idx > 0:
        body = body[:end_idx]
    return body.strip()


def _build_system_prompt(project_root: Path) -> tuple[str, str]:
    """Return (instruction_part, fewshot_part) — fewshot is cached."""
    tmpl = (project_root / "prompts" / "formatter.md").read_text(encoding="utf-8")
    fewshot_input = (project_root / "prompts" / "fewshot" / "ese650_input.md").read_text(
        encoding="utf-8"
    )
    fewshot_output_full = (
        project_root / "prompts" / "fewshot" / "ese650_output.tex"
    ).read_text(encoding="utf-8")
    fewshot_output_body = _extract_tex_body(fewshot_output_full)

    # Split template at the few-shot placeholders; the large fewshot blob goes in cached block
    prefix, _, rest = tmpl.partition("{fewshot_input_md}")
    middle, _, suffix = rest.partition("{fewshot_output_tex}")

    instruction = prefix  # short, non-cached
    fewshot_block = (
        middle.join(["", fewshot_input])
        + "\n\n### EXAMPLE OUTPUT (LaTeX body only)\n"
        + fewshot_output_body
        + "\n"
        + suffix
    )
    return instruction, fewshot_block


def _strip_fence(text: str) -> str:
    text = text.strip()
    m = re.match(r"^```(?:latex|tex)?\s*\n(.*)\n```\s*$", text, re.DOTALL)
    if m:
        return m.group(1).strip()
    return text


def run(course: str, project_root: Path, tracker: CostTracker | None = None) -> dict:
    load_dotenv(project_root / ".env")
    cfg = load_config(course, project_root)
    paths = paths_for(course, project_root)
    cache_dir = paths["cache"]
    cache_dir.mkdir(parents=True, exist_ok=True)

    md_path = cache_dir / "cheatsheet.md"
    if not md_path.exists():
        raise FileNotFoundError(f"run S4 first; missing {md_path}")
    markdown = md_path.read_text(encoding="utf-8")

    instruction, fewshot_block = _build_system_prompt(project_root)
    system_blocks = [
        {"type": "text", "text": instruction},
        cached_block(fewshot_block, ttl="1h"),
    ]

    client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])
    model = cfg["models"]["formatter"]

    message = client.messages.create(
        model=model,
        max_tokens=12000,
        system=system_blocks,
        messages=[
            {
                "role": "user",
                "content": (
                    "Convert the following markdown to LaTeX body content. Output ONLY raw LaTeX.\n\n"
                    "### INPUT MARKDOWN\n" + markdown
                ),
            }
        ],
    )

    usage = extract_usage(message)
    if tracker:
        tracker.record(
            model=model,
            input_tokens=usage["input"],
            output_tokens=usage["output"],
            cache_write_tokens=usage["cache_write"],
            cache_read_tokens=usage["cache_read"],
            stage="s5_format",
        )

    tex_body = message.content[0].text if message.content else ""
    tex_body = _strip_fence(tex_body)

    out_path = cache_dir / "cheatsheet_body.tex"
    out_path.write_text(tex_body, encoding="utf-8")
    print(f"[S5] formatted → {out_path} ({len(tex_body):,} chars)")
    return {"path": str(out_path), "chars": len(tex_body), "usage": usage}


if __name__ == "__main__":
    import sys

    if len(sys.argv) != 2:
        print("usage: python -m scripts.s5_format <COURSE>")
        sys.exit(1)
    root = Path(__file__).resolve().parent.parent
    tracker = CostTracker.from_config(root / "configs" / "default.yaml")
    run(sys.argv[1], root, tracker)
    print(f"Cost: ${tracker.spent_usd:.4f}")
