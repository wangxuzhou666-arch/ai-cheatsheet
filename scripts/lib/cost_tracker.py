"""Real-time Claude API cost tracking with hard budget ceiling.

每次 API 响应后调 record()，累加实际 token usage。
到 warn_at 阈值打印 warning，到 max_usd 直接 raise BudgetExceeded。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml


class BudgetExceeded(RuntimeError):
    """Raised when cumulative cost exceeds max_usd."""


@dataclass
class CostTracker:
    max_usd: float = 1.0
    warn_at: float = 0.7
    pricing: dict[str, dict[str, float]] = field(default_factory=dict)
    spent_usd: float = 0.0
    calls: list[dict[str, Any]] = field(default_factory=list)
    _warned: bool = False

    @classmethod
    def from_config(cls, config_path: Path) -> "CostTracker":
        cfg = yaml.safe_load(Path(config_path).read_text(encoding="utf-8"))
        return cls(
            max_usd=float(cfg["cost"]["max_usd"]),
            warn_at=float(cfg["cost"]["warn_at"]),
            pricing=cfg["pricing"],
        )

    def record(
        self,
        model: str,
        input_tokens: int = 0,
        output_tokens: int = 0,
        cache_write_tokens: int = 0,
        cache_read_tokens: int = 0,
        stage: str = "",
    ) -> float:
        if model not in self.pricing:
            raise KeyError(f"unknown model {model!r} in pricing table")
        rates = self.pricing[model]
        cost = (
            input_tokens * rates["input"] / 1_000_000
            + output_tokens * rates["output"] / 1_000_000
            + cache_write_tokens * rates["cache_write"] / 1_000_000
            + cache_read_tokens * rates["cache_read"] / 1_000_000
        )
        self.spent_usd += cost
        self.calls.append(
            {
                "stage": stage,
                "model": model,
                "input": input_tokens,
                "output": output_tokens,
                "cache_write": cache_write_tokens,
                "cache_read": cache_read_tokens,
                "cost_usd": round(cost, 6),
                "cumulative_usd": round(self.spent_usd, 6),
            }
        )

        if not self._warned and self.spent_usd >= self.max_usd * self.warn_at:
            self._warned = True
            pct = self.spent_usd / self.max_usd * 100
            print(
                f"⚠️  cost warning: ${self.spent_usd:.3f} / ${self.max_usd:.2f} ({pct:.0f}%)"
            )

        if self.spent_usd > self.max_usd:
            raise BudgetExceeded(
                f"budget exceeded: ${self.spent_usd:.3f} > ${self.max_usd:.2f}"
            )
        return cost

    def estimate(self, model: str, input_tokens: int, output_tokens: int = 0) -> float:
        """Dry-run estimation (no cache)."""
        if model not in self.pricing:
            raise KeyError(f"unknown model {model!r}")
        rates = self.pricing[model]
        return (
            input_tokens * rates["input"] / 1_000_000
            + output_tokens * rates["output"] / 1_000_000
        )

    def summary(self) -> dict[str, Any]:
        return {
            "spent_usd": round(self.spent_usd, 4),
            "max_usd": self.max_usd,
            "calls": len(self.calls),
            "breakdown": self.calls,
        }
