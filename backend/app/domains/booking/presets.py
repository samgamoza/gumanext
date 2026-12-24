"""Starting booking set-ups by type of business: data in presets.json, so another trade needs no code."""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any


@lru_cache
def _presets() -> dict[str, Any]:
    data = json.loads(Path(__file__).with_name("presets.json").read_text(encoding="utf-8"))
    return {k: v for k, v in data.items() if not k.startswith("_")}


def preset_for(*keys: str | None) -> dict[str, Any] | None:
    """The first of these categories that has one, most specific first."""
    for key in keys:
        if key and (found := _presets().get(key)):
            return {"slot_minutes": found["slot_minutes"],
                    "services": [{"name": n, "duration_minutes": m} for n, m in found["services"]]}
    return None
