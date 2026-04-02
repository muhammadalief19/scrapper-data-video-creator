from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import JSON, Column, DateTime, MetaData, String, Table, Text, Integer, select, update
from sqlalchemy.engine import Engine


@dataclass(frozen=True)
class ScrapeJobRow:
    job_id: str
    correlation_id: str | None
    platform: str | None
    video_url: str | None
    mode: str | None
    status: str
    attempts: int
    error_category: str | None
    error_message: str | None
    updated_at: str
    started_at: str | None
    finished_at: str | None


class ScrapeJobRepository:
    def __init__(self, engine: Engine, table_name: str = "scrape_jobs") -> None:
        self._engine = engine
        self._table_name = table_name
        self._md = MetaData()
        self._table = Table(
            self._table_name,
            self._md,
            Column("job_id", String(64), primary_key=True),
            Column("correlation_id", String(64), nullable=True),
            Column("platform", String(32), nullable=True),
            Column("video_url", Text, nullable=True),
            Column("mode", String(32), nullable=True),
            Column("status", String(32), nullable=False),
            Column("attempts", Integer, nullable=False, default=0),
            Column("error_category", String(64), nullable=True),
            Column("error_message", Text, nullable=True),
            Column("meta", JSON, nullable=True),
            Column("started_at", DateTime(timezone=True), nullable=True),
            Column("finished_at", DateTime(timezone=True), nullable=True),
            Column("updated_at", DateTime(timezone=True), nullable=False),
        )

    def ensure_table(self) -> None:
        self._md.create_all(self._engine, tables=[self._table], checkfirst=True)

    def upsert_started(
        self,
        *,
        job_id: str,
        correlation_id: str | None,
        platform: str | None,
        video_url: str | None,
        mode: str | None,
        meta: dict[str, Any] | None = None,
    ) -> None:
        self.ensure_table()
        now = datetime.now(timezone.utc)
        with self._engine.begin() as conn:
            conn.execute(
                self._table.insert().values(
                    job_id=job_id,
                    correlation_id=correlation_id,
                    platform=platform,
                    video_url=video_url,
                    mode=mode,
                    status="running",
                    attempts=0,
                    error_category=None,
                    error_message=None,
                    meta=meta,
                    started_at=now,
                    finished_at=None,
                    updated_at=now,
                ).prefix_with("IGNORE")
            )
            conn.execute(
                update(self._table)
                .where(self._table.c.job_id == job_id)
                .values(
                    correlation_id=correlation_id,
                    platform=platform,
                    video_url=video_url,
                    mode=mode,
                    status="running",
                    meta=meta,
                    started_at=now,
                    updated_at=now,
                )
            )

    def bump_attempt(self, *, job_id: str) -> None:
        self.ensure_table()
        now = datetime.now(timezone.utc)
        with self._engine.begin() as conn:
            conn.execute(
                update(self._table)
                .where(self._table.c.job_id == job_id)
                .values(attempts=self._table.c.attempts + 1, updated_at=now)
            )

    def mark_success(self, *, job_id: str) -> None:
        self.ensure_table()
        now = datetime.now(timezone.utc)
        with self._engine.begin() as conn:
            conn.execute(
                update(self._table)
                .where(self._table.c.job_id == job_id)
                .values(status="succeeded", error_category=None, error_message=None, finished_at=now, updated_at=now)
            )

    def mark_failed(self, *, job_id: str, category: str | None, message: str | None) -> None:
        self.ensure_table()
        now = datetime.now(timezone.utc)
        with self._engine.begin() as conn:
            conn.execute(
                update(self._table)
                .where(self._table.c.job_id == job_id)
                .values(status="failed", error_category=category, error_message=message, finished_at=now, updated_at=now)
            )

    def mark_retrying(self, *, job_id: str, category: str | None, message: str | None) -> None:
        self.ensure_table()
        now = datetime.now(timezone.utc)
        with self._engine.begin() as conn:
            conn.execute(
                update(self._table)
                .where(self._table.c.job_id == job_id)
                .values(status="retrying", error_category=category, error_message=message, finished_at=None, updated_at=now)
            )

    def get(self, job_id: str) -> ScrapeJobRow | None:
        self.ensure_table()
        with self._engine.begin() as conn:
            row = conn.execute(select(self._table).where(self._table.c.job_id == job_id)).mappings().first()
        if not row:
            return None
        return ScrapeJobRow(
            job_id=str(row["job_id"]),
            correlation_id=row.get("correlation_id"),
            platform=row.get("platform"),
            video_url=row.get("video_url"),
            mode=row.get("mode"),
            status=str(row["status"]),
            attempts=int(row.get("attempts") or 0),
            error_category=row.get("error_category"),
            error_message=row.get("error_message"),
            updated_at=(row["updated_at"].astimezone(timezone.utc).isoformat() if row.get("updated_at") else ""),
            started_at=(row["started_at"].astimezone(timezone.utc).isoformat() if row.get("started_at") else None),
            finished_at=(row["finished_at"].astimezone(timezone.utc).isoformat() if row.get("finished_at") else None),
        )

