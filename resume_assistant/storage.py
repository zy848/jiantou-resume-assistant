from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Dict

from .profile import blank_profile, normalize_profile


class ProfileStore:
    def __init__(self, path: str | None = None):
        default_path = Path(__file__).resolve().parent.parent / "data" / "profile.json"
        self.path = Path(path or os.environ.get("RESUME_ASSISTANT_PROFILE", default_path))

    def load(self) -> Dict[str, Any]:
        if not self.path.exists():
            return blank_profile()
        try:
            return normalize_profile(json.loads(self.path.read_text(encoding="utf-8")))
        except (OSError, json.JSONDecodeError):
            return blank_profile()

    def save(self, profile: Dict[str, Any]) -> Dict[str, Any]:
        normalized = normalize_profile(profile)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_suffix(".tmp")
        temporary.write_text(json.dumps(normalized, ensure_ascii=False, indent=2), encoding="utf-8")
        temporary.replace(self.path)
        return normalized
