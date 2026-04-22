"""S4 — Condense extracted topics into a page-budget-compliant markdown cheatsheet.

用 Sonnet 4.6 做压缩决策（质量关键的一步）。只吃 extracted.json（20K tokens 级），
不吃原始课件，所以不用 cache。
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import anthropic
from dotenv import load_dotenv

from scripts.lib.config_loader import load_config, paths_for
from scripts.lib.cost_tracker import CostTracker
from scripts.lib.prompt_cache import extract_usage


def _build_system_prompt(cfg: dict, project_root: Path) -> str:
    tmpl = (project_root / "prompts" / "condenser.md").read_text(encoding="utf-8")
    max_pages = cfg["layout"]["max_pages"]
    target_chars = cfg["layout"]["target_chars_per_page"]
    total_budget = max_pages * target_chars
    return (
        tmpl.replace("{subject_hint}", (cfg.get("subject_hint") or "").strip())
        .replace("{max_pages}", str(max_pages))
        .replace("{target_chars_per_page}", str(target_chars))
        .replace("{total_char_budget}", str(total_budget))
    )


def run(
    course: str,
    project_root: Path,
    tracker: CostTracker | None = None,
    feedback: str | None = None,
) -> dict:
    load_dotenv(project_root / ".env")
    cfg = load_config(course, project_root)
    paths = paths_for(course, project_root)
    cache_dir = paths["cache"]
    cache_dir.mkdir(parents=True, exist_ok=True)

    extracted_path = cache_dir / "extracted.json"
    if not extracted_path.exists():
        raise FileNotFoundError(f"run S3 first; missing {extracted_path}")

    extracted = json.loads(extracted_path.read_text(encoding="utf-8"))
    system_prompt = _build_system_prompt(cfg, project_root)

    client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])
    model = cfg["models"]["condenser"]

    user_content = (
        f"Topics JSON:\n```json\n{json.dumps(extracted, ensure_ascii=False)}\n```\n\n"
        "Convert to the final cheatsheet markdown per the rules above. "
        "Stay within the character budget. Output ONLY markdown."
    )
    if feedback:
        user_content += f"\n\n## Revision feedback from previous attempt\n{feedback}"

    message = client.messages.create(
        model=model,
        max_tokens=12000,
        system=system_prompt,
        messages=[{"role": "user", "content": user_content}],
    )

    usage = extract_usage(message)
    if tracker:
        tracker.record(
            model=model,
            input_tokens=usage["input"],
            output_tokens=usage["output"],
            stage="s4_condense",
        )

    markdown = message.content[0].text if message.content else ""
    markdown = markdown.strip()
    # strip markdown fence wrapping if the model wrapped the entire output
    if markdown.startswith("```markdown"):
        markdown = markdown[len("```markdown") :].lstrip("\n")
        if markdown.rstrip().endswith("```"):
            markdown = markdown.rstrip()[:-3].rstrip()

    out_path = cache_dir / "cheatsheet.md"
    out_path.write_text(markdown, encoding="utf-8")

    print(
        f"[S4] condensed to {len(markdown):,} chars "
        f"(budget {cfg['layout']['max_pages'] * cfg['layout']['target_chars_per_page']:,}) → {out_path}"
    )
    return {"path": str(out_path), "chars": len(markdown), "usage": usage}


if __name__ == "__main__":
    import sys

    if len(sys.argv) != 2:
        print("usage: python -m scripts.s4_condense <COURSE>")
        sys.exit(1)
    root = Path(__file__).resolve().parent.parent
    tracker = CostTracker.from_config(root / "configs" / "default.yaml")
    run(sys.argv[1], root, tracker)
    print(f"Cost: ${tracker.spent_usd:.4f}")
