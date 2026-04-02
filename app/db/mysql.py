from __future__ import annotations

import json
from functools import lru_cache
from typing import Any

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine

from app.core.settings import settings


@lru_cache(maxsize=1)
def get_engine() -> Engine:
    # pool_pre_ping: avoids stale connections on long-lived workers.
    return create_engine(settings.mysql_dsn, pool_pre_ping=True, future=True)


def json_dumps(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), default=str)

