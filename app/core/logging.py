from __future__ import annotations

import logging
from typing import Any


class ContextFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:  # noqa: A003
        if not hasattr(record, "correlation_id"):
            record.correlation_id = None
        if not hasattr(record, "job_id"):
            record.job_id = None
        if not hasattr(record, "task"):
            record.task = None
        return True


class ContextLogger(logging.LoggerAdapter):
    def process(self, msg: str, kwargs: dict[str, Any]) -> tuple[str, dict[str, Any]]:
        extra = kwargs.get("extra") or {}
        kwargs["extra"] = {**self.extra, **extra}
        return msg, kwargs


def get_logger(
    name: str,
    *,
    correlation_id: str | None = None,
    job_id: str | None = None,
    task: str | None = None,
) -> ContextLogger:
    base = logging.getLogger(name)
    extra = {
        "correlation_id": correlation_id,
        "job_id": job_id,
        "task": task,
    }
    return ContextLogger(base, extra)


def configure_logging(level: str) -> None:
    logging.basicConfig(
        level=getattr(logging, level.upper(), logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s correlation_id=%(correlation_id)s job_id=%(job_id)s task=%(task)s %(message)s",
    )
    logging.getLogger().addFilter(ContextFilter())

