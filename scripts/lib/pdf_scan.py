"""Scan parsed PDF text for prompt-injection patterns.

教授 slides 可能有"Do not use for AI training"之类声明，
或者有对抗性内容（少见但要防）。S2 后跑一次，命中就 flag 人工 review。
"""

from __future__ import annotations

import re
from dataclasses import dataclass

SUSPICIOUS_PATTERNS = [
    r"ignore (all )?(previous|prior|above) (instructions?|prompts?)",
    r"disregard (the )?system",
    r"you are now",
    r"new instructions?:",
    r"system:\s",
    r"</?system>",
    r"do not use for (ai|training|llm|machine learning)",
    r"jailbreak",
    r"override",
]


@dataclass
class ScanResult:
    flagged: bool
    hits: list[tuple[str, str]]  # (pattern, excerpt)

    def report(self) -> str:
        if not self.flagged:
            return "✓ no injection patterns detected"
        lines = [f"⚠️  {len(self.hits)} suspicious pattern(s) detected:"]
        for pattern, excerpt in self.hits[:20]:
            lines.append(f"  [{pattern}] ...{excerpt[:120]}...")
        if len(self.hits) > 20:
            lines.append(f"  ...and {len(self.hits) - 20} more")
        return "\n".join(lines)


def scan(text: str, context_chars: int = 60) -> ScanResult:
    hits: list[tuple[str, str]] = []
    lower = text.lower()
    for pattern in SUSPICIOUS_PATTERNS:
        for match in re.finditer(pattern, lower):
            start = max(0, match.start() - context_chars)
            end = min(len(text), match.end() + context_chars)
            hits.append((pattern, text[start:end].replace("\n", " ")))
    return ScanResult(flagged=bool(hits), hits=hits)
