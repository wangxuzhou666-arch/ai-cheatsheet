"""S3 — Extract exam topics from parsed chunks via Claude Haiku + prompt caching.

全量课件作为 cached block（1h TTL），同一天多次调用几乎免费。
输出 cache/<COURSE>/extracted.json，供 S4 Condenser 消费。
"""

from __future__ import annotations

import json
import os
from pathlib import Path

import anthropic
from dotenv import load_dotenv

from scripts.lib.config_loader import load_config, paths_for
from scripts.lib.cost_tracker import CostTracker
from scripts.lib.prompt_cache import cached_block, extract_usage


def _load_chunks(chunks_path: Path) -> str:
    lines = chunks_path.read_text(encoding="utf-8").splitlines()
    chunks = [json.loads(line) for line in lines if line.strip()]
    return "\n\n---\n\n".join(
        f"=== {c['source']} (pages={c['pages']}) ===\n{c['text']}" for c in chunks
    )


def _strip_code_fences(text: str) -> str:
    text = text.strip()
    if text.startswith("```"):
        first_nl = text.find("\n")
        text = text[first_nl + 1 :] if first_nl > 0 else text[3:]
        if text.rstrip().endswith("```"):
            text = text.rstrip()[:-3].rstrip()
    return text


def run(course: str, project_root: Path, tracker: CostTracker | None = None) -> dict:
    load_dotenv(project_root / ".env")
    cfg = load_config(course, project_root)
    paths = paths_for(course, project_root)
    cache_dir = paths["cache"]
    cache_dir.mkdir(parents=True, exist_ok=True)

    chunks_path = cache_dir / "chunks.jsonl"
    if not chunks_path.exists():
        raise FileNotFoundError(f"run S2 first; missing {chunks_path}")

    combined_text = _load_chunks(chunks_path)

    prompt_tmpl = (project_root / "prompts" / "extractor.md").read_text(encoding="utf-8")
    system_prompt = prompt_tmpl.replace(
        "{subject_hint}", (cfg.get("subject_hint") or "").strip()
    )

    client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])
    model = cfg["models"]["extractor"]

    system_blocks = [
        {"type": "text", "text": system_prompt},
        cached_block(combined_text, ttl="1h"),
    ]

    message = client.messages.create(
        model=model,
        max_tokens=8000,
        system=system_blocks,
        messages=[
            {
                "role": "user",
                "content": "Extract all exam topics from the course materials above. Output ONLY a JSON array per the schema. No preamble.",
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
            stage="s3_extract",
        )

    raw_text = message.content[0].text if message.content else ""
    cleaned = _strip_code_fences(raw_text)

    try:
        topics = json.loads(cleaned)
    except json.JSONDecodeError as e:
        (cache_dir / "extracted_raw.txt").write_text(raw_text, encoding="utf-8")
        raise RuntimeError(
            f"Extractor returned invalid JSON: {e}\n"
            f"raw saved to {cache_dir/'extracted_raw.txt'}"
        ) from e

    out_path = cache_dir / "extracted.json"
    out_path.write_text(
        json.dumps(topics, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    tier_counts = {"must": 0, "high": 0, "medium": 0, "other": 0}
    for t in topics:
        tier_counts[t.get("tier", "other") if t.get("tier") in tier_counts else "other"] += 1
    print(
        f"[S3] extracted {len(topics)} topics "
        f"(must={tier_counts['must']}, high={tier_counts['high']}, medium={tier_counts['medium']}) "
        f"→ {out_path}"
    )
    return {
        "topics_count": len(topics),
        "tier_counts": tier_counts,
        "path": str(out_path),
        "usage": usage,
    }


if __name__ == "__main__":
    import sys

    if len(sys.argv) != 2:
        print("usage: python -m scripts.s3_extract <COURSE>")
        sys.exit(1)
    root = Path(__file__).resolve().parent.parent
    tracker = CostTracker.from_config(root / "configs" / "default.yaml")
    result = run(sys.argv[1], root, tracker)
    print(f"Cost: ${tracker.spent_usd:.4f}")
