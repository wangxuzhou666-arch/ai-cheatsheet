"""Merge default.yaml + courses/<COURSE>.yaml into one resolved config dict."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml


def _deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    result = dict(base)
    for key, value in override.items():
        if key in result and isinstance(result[key], dict) and isinstance(value, dict):
            result[key] = _deep_merge(result[key], value)
        else:
            result[key] = value
    return result


def load_config(course: str, project_root: Path) -> dict[str, Any]:
    project_root = Path(project_root)
    default_path = project_root / "configs" / "default.yaml"
    course_path = project_root / "configs" / "courses" / f"{course}.yaml"

    if not default_path.exists():
        raise FileNotFoundError(f"missing {default_path}")
    if not course_path.exists():
        raise FileNotFoundError(
            f"missing course config: {course_path}\n"
            f"create it under configs/courses/{course}.yaml"
        )

    default = yaml.safe_load(default_path.read_text(encoding="utf-8"))
    course_cfg = yaml.safe_load(course_path.read_text(encoding="utf-8"))
    return _deep_merge(default, course_cfg)


def paths_for(course: str, project_root: Path) -> dict[str, Path]:
    root = Path(project_root)
    return {
        "inputs": root / "inputs" / course,
        "cache": root / "cache" / course,
        "outputs": root / "outputs" / course,
        "templates": root / "templates",
        "prompts": root / "prompts",
        "fewshot": root / "prompts" / "fewshot",
    }
