"""Thin wrapper for Anthropic cache_control message construction.

Prompt caching 策略：
- Few-shot example 和全量课件 chunks 放 cache（复用率高）
- 每个 Agent 的 task-specific instruction 不 cache（变动频繁）
"""

from __future__ import annotations

from typing import Any


def cached_block(text: str, ttl: str = "5m") -> dict[str, Any]:
    """Anthropic system/content block with cache_control: ephemeral.

    ttl:
        "5m" — default, cheaper to write
        "1h" — longer reuse window for same-day multi-stage runs
    """
    return {
        "type": "text",
        "text": text,
        "cache_control": {"type": "ephemeral", "ttl": ttl},
    }


def plain_block(text: str) -> dict[str, Any]:
    return {"type": "text", "text": text}


def extract_usage(response: Any) -> dict[str, int]:
    """Normalize usage info from anthropic.Message response."""
    usage = getattr(response, "usage", None)
    if usage is None:
        return {"input": 0, "output": 0, "cache_write": 0, "cache_read": 0}
    return {
        "input": getattr(usage, "input_tokens", 0) or 0,
        "output": getattr(usage, "output_tokens", 0) or 0,
        "cache_write": getattr(usage, "cache_creation_input_tokens", 0) or 0,
        "cache_read": getattr(usage, "cache_read_input_tokens", 0) or 0,
    }
