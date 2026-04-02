from __future__ import annotations

import re
from typing import Any


_COUNT_RE = re.compile(r"(?P<num>\d+(?:[.,]\d+)?)\s*(?P<suf>[KMB])?", re.IGNORECASE)


def parse_count(value: str | int | float | None) -> int | None:
    if value is None:
        return None
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return int(value)

    s = str(value).strip()
    if not s:
        return None

    s = s.replace("\u202f", " ").replace("\xa0", " ")
    s = s.replace(",", "")

    m = _COUNT_RE.search(s)
    if not m:
        return None

    num_raw = m.group("num")
    suf = (m.group("suf") or "").upper()

    # handle decimal comma (e.g. "1,2K") after comma-strip: already removed commas.
    num_raw = num_raw.replace(",", ".")
    try:
        num = float(num_raw)
    except ValueError:
        return None

    mult = 1
    if suf == "K":
        mult = 1_000
    elif suf == "M":
        mult = 1_000_000
    elif suf == "B":
        mult = 1_000_000_000

    return int(num * mult)


def deep_get(obj: Any, path: list[str]) -> Any:
    cur: Any = obj
    for p in path:
        if not isinstance(cur, dict):
            return None
        cur = cur.get(p)
    return cur

