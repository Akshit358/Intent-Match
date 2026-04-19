"""Deterministic hashing for cache keys."""

from __future__ import annotations

import hashlib
import json
from typing import Any


def stable_json(obj: Any) -> str:
    """Serialize with sorted keys for stable hashing."""

    return json.dumps(obj, sort_keys=True, default=str)


def sha256_hex(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()
