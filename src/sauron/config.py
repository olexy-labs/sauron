"""Load config.toml and merge a game profile over the defaults."""

from __future__ import annotations

import copy
import tomllib
from pathlib import Path
from typing import Any


def _deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    out = copy.deepcopy(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = _deep_merge(out[key], value)
        else:
            out[key] = value
    return out


def load(path: Path, profile: str | None) -> dict[str, Any]:
    with path.open("rb") as f:
        raw = tomllib.load(f)
    profiles = raw.pop("profiles", {})
    if profile is None:
        return raw
    if profile not in profiles:
        known = ", ".join(sorted(profiles)) or "none"
        raise SystemExit(f"Unknown profile '{profile}' in {path} (known: {known})")
    return _deep_merge(raw, profiles[profile])
