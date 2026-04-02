from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import MetaData, Table, text
from sqlalchemy.dialects.mysql import insert as mysql_insert
from sqlalchemy.engine import Engine

from app.db.mysql import json_dumps


@dataclass(frozen=True)
class KolVideoUpsertResult:
    idempotency_key: str
    updated_at: str


class KolVideoRepository:
    """
    MySQL upsert to an existing `kol_video` table.

    Implementation is schema-tolerant: we reflect the table and only write columns
    that exist in the database.
    """

    def __init__(self, engine: Engine, table_name: str = "kol_video") -> None:
        self._engine = engine
        self._table_name = table_name

    def _reflect(self) -> Table:
        md = MetaData()
        table = Table(self._table_name, md, autoload_with=self._engine)
        return table

    def upsert_metrics(
        self,
        *,
        idempotency_key: str,
        metrics: dict[str, Any],
        job_id: str | None = None,
        correlation_id: str | None = None,
        raw: dict[str, Any] | None = None,
        table_hint_columns: list[str] | None = None,
    ) -> KolVideoUpsertResult:
        """
        Upsert a single video metrics row.

        - `idempotency_key` should map to a UNIQUE index (recommended).
        - If the table uses a different UNIQUE index (e.g. platform+video_url), the
          upsert still works because MySQL triggers `ON DUPLICATE KEY` on *any*
          uniqueness collision.
        """
        table = self._reflect()
        existing_cols = {c.name for c in table.columns}

        now = datetime.now(timezone.utc).isoformat()

        payload: dict[str, Any] = {
            **metrics,
            "idempotency_key": idempotency_key,
            "updated_at": now,
            "scraped_at": metrics.get("scraped_at") or now,
            "job_id": job_id,
            "correlation_id": correlation_id,
        }
        if raw is not None:
            payload["raw_json"] = json_dumps(raw)

        if table_hint_columns:
            # optional: allow callers to pass additional known columns so we can
            # set them to NULL explicitly if present in table (useful for reset).
            for c in table_hint_columns:
                payload.setdefault(c, None)

        write_payload = {k: v for k, v in payload.items() if k in existing_cols}
        if not write_payload:
            raise RuntimeError(
                f"No writable columns matched for `{self._table_name}`. "
                f"Expected at least one of: {sorted(payload.keys())}. "
                f"Table columns: {sorted(existing_cols)}"
            )

        stmt = mysql_insert(table).values(**write_payload)

        # Update all provided columns on duplicate (excluding primary keys).
        pk_cols = {c.name for c in table.primary_key.columns}
        update_cols = {k: stmt.inserted[k] for k in write_payload.keys() if k not in pk_cols}
        if update_cols:
            stmt = stmt.on_duplicate_key_update(**update_cols)

        with self._engine.begin() as conn:
            conn.execute(stmt)

            # Optional: if the table doesn't have updated_at we still return now.
            return KolVideoUpsertResult(idempotency_key=idempotency_key, updated_at=now)

    def ensure_idempotency_key_index(self) -> None:
        """
        Best-effort helper: creates UNIQUE index on `idempotency_key` if the column exists.
        Safe to call repeatedly.

        If your `kol_video` table doesn't have `idempotency_key`, this will no-op.
        """
        table = self._reflect()
        if "idempotency_key" not in {c.name for c in table.columns}:
            return

        with self._engine.begin() as conn:
            existing = conn.execute(
                text(
                    """
                    SELECT 1
                    FROM information_schema.statistics
                    WHERE table_schema = DATABASE()
                      AND table_name = :table_name
                      AND index_name = :index_name
                    LIMIT 1
                    """
                ),
                {"table_name": self._table_name, "index_name": "ux_kol_video_idempotency_key"},
            ).first()
            if existing:
                return

            # Note: this assumes the table is in the current database.
            conn.execute(
                text(
                    f"CREATE UNIQUE INDEX ux_kol_video_idempotency_key ON {self._table_name} (idempotency_key)"
                )
            )

