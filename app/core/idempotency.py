from __future__ import annotations

import hashlib


def make_idempotency_key(*parts: str) -> str:
    """
    Stable idempotency key from a few small strings.

    Returns a short-ish hex digest to fit typical VARCHAR(64) columns.
    """
    normalized = "\n".join([p.strip() for p in parts if p is not None])
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()[:64]

