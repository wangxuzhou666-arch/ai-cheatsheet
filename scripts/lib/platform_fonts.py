"""Platform-aware font resolution for XeLaTeX.

Windows → Microsoft YaHei, macOS → PingFang SC, Linux → Noto Sans CJK SC.
Override via FORCE_PLATFORM env var for cross-platform testing.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Literal

import yaml

PlatformKey = Literal["win32", "darwin", "linux"]


def detect_platform() -> PlatformKey:
    forced = os.environ.get("FORCE_PLATFORM")
    if forced in ("win32", "darwin", "linux"):
        return forced  # type: ignore[return-value]
    if sys.platform.startswith("win"):
        return "win32"
    if sys.platform == "darwin":
        return "darwin"
    return "linux"


def load_fonts(config_path: Path) -> dict[str, str]:
    cfg = yaml.safe_load(Path(config_path).read_text(encoding="utf-8"))
    platform = detect_platform()
    fonts_cfg = cfg["fonts"]
    return {
        "main": fonts_cfg["main"][platform],
        "sans": fonts_cfg["sans"][platform],
        "mono": fonts_cfg["mono"][platform],
    }
