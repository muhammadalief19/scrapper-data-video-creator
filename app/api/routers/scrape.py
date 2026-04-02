from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, HTTPException, status

from app.celery_app import celery_app
from app.core.logging import get_logger
from app.db.mysql import get_engine
from app.db.repositories.scrape_jobs import ScrapeJobRepository
from app.schemas.scrape import (
    ScrapeJobDbStatus,
    ScrapeEnqueueResponse,
    ScrapeJobStatusResponse,
    ScrapePlatform,
    ScrapeRequest,
)

router = APIRouter(prefix="/scrape", tags=["scrape"])


def _require_celery() -> None:
    if celery_app is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Celery is not configured/available in this environment.",
        )


@router.post("", response_model=ScrapeEnqueueResponse, status_code=status.HTTP_202_ACCEPTED)
def enqueue_scrape(payload: ScrapeRequest) -> ScrapeEnqueueResponse:
    _require_celery()

    mode = (payload.mode or "scrape").strip().lower()
    if mode not in {"scrape", "refresh"}:
        raise HTTPException(status_code=400, detail="mode must be 'scrape' or 'refresh'")

    if payload.platform == ScrapePlatform.tiktok:
        task_name = "app.tasks.scrape.refresh_tiktok" if mode == "refresh" else "app.tasks.scrape.scrape_tiktok"
    else:
        task_name = (
            "app.tasks.scrape.refresh_instagram" if mode == "refresh" else "app.tasks.scrape.scrape_instagram"
        )

    correlation_id = str(uuid.uuid4())
    log = get_logger("app.api.scrape", correlation_id=correlation_id, job_id=None, task=task_name)
    job = celery_app.send_task(
        task_name,
        kwargs={
            "payload": {
                "platform": payload.platform.value,
                "video_url": str(payload.video_url),
                "mode": mode,
                "metadata": payload.metadata or {},
                "correlation_id": correlation_id,
            }
        },
    )

    # Best-effort: persist "queued" status immediately.
    try:
        ScrapeJobRepository(get_engine()).upsert_started(
            job_id=str(job.id),
            correlation_id=correlation_id,
            platform=payload.platform.value,
            video_url=str(payload.video_url),
            mode=mode,
            meta={"task": task_name, "queued": True},
        )
        log.info("enqueued scrape job", extra={"job_id": job.id})
    except Exception as e:
        log.warning("failed to persist queued status", extra={"error": str(e)})

    return ScrapeEnqueueResponse(job_id=job.id, correlation_id=correlation_id, platform=payload.platform, mode=mode)


@router.get("/jobs/{job_id}", response_model=ScrapeJobStatusResponse)
def get_job_status(job_id: str) -> ScrapeJobStatusResponse:
    _require_celery()

    # Import lazily so FastAPI can start even if celery deps aren't installed yet.
    try:
        from celery.result import AsyncResult
    except Exception as e:  # pragma: no cover
        raise HTTPException(status_code=503, detail=f"Celery result backend not available: {e}") from e

    result = AsyncResult(job_id, app=celery_app)

    ready = result.ready()
    successful: bool | None
    if not ready:
        successful = None
    else:
        successful = bool(result.successful())

    response = ScrapeJobStatusResponse(
        job_id=job_id,
        state=str(result.state),
        ready=ready,
        successful=successful,
        result=None,
        error=None,
        db=None,
    )

    # Best-effort: include DB status if available.
    try:
        row = ScrapeJobRepository(get_engine()).get(job_id)
        if row:
            response.db = ScrapeJobDbStatus(
                status=row.status,
                attempts=row.attempts,
                error_category=row.error_category,
                error_message=row.error_message,
                updated_at=row.updated_at,
                started_at=row.started_at,
                finished_at=row.finished_at,
            )
    except Exception:
        response.db = None

    if not ready:
        return response

    if successful:
        try:
            response.result = result.get(timeout=0)  # already ready; should not block
        except Exception as e:  # pragma: no cover
            response.error = f"Could not read result: {e}"
        return response

    # Failure case: don't leak huge tracebacks by default.
    try:
        failure = result.result
        response.error = str(failure) if failure is not None else "Job failed"
    except Exception as e:  # pragma: no cover
        response.error = f"Job failed (unable to read error): {e}"

    return response

