from __future__ import annotations

import uuid
from typing import Any

from app.celery_app import celery_app
from app.core.idempotency import make_idempotency_key
from app.core.logging import get_logger
from app.db.mysql import get_engine
from app.db.repositories.kol_video import KolVideoRepository
from app.db.repositories.scrape_jobs import ScrapeJobRepository
from app.scrapers.instagram import scrape_instagram_video
from app.scrapers.tiktok import scrape_tiktok_video
from app.tasks.errors import categorize_exception


if celery_app is not None:

    def _run_video_scrape(
        *,
        task_self: Any,
        task_name: str,
        payload: dict[str, Any] | None,
        scrape_fn: Any,
    ) -> dict[str, Any]:
        data = payload or {}
        platform = str(data.get("platform") or "").strip() or None
        video_url = str(data.get("video_url") or "")
        mode = str(data.get("mode") or "scrape")
        correlation_id = str(data.get("correlation_id") or data.get("correlationId") or "") or str(uuid.uuid4())

        job_id = getattr(getattr(task_self, "request", None), "id", None) or str(uuid.uuid4())
        log = get_logger("app.tasks.scrape", correlation_id=correlation_id, job_id=job_id, task=task_name)

        if not video_url:
            return {"ok": False, "error": "video_url is required", "payload": data, "correlation_id": correlation_id}

        engine = get_engine()
        jobs_repo = ScrapeJobRepository(engine)
        videos_repo = KolVideoRepository(engine)

        jobs_repo.upsert_started(
            job_id=str(job_id),
            correlation_id=correlation_id,
            platform=platform,
            video_url=video_url,
            mode=mode,
            meta={"task": task_name},
        )

        jobs_repo.bump_attempt(job_id=str(job_id))
        log.info("starting scrape", extra={"platform": platform, "video_url": video_url, "mode": mode})

        try:
            from playwright.sync_api import sync_playwright

            with sync_playwright() as p:
                browser = p.chromium.launch(headless=True)
                context = browser.new_context()
                page = context.new_page()
                try:
                    result = scrape_fn(page, video_url)
                finally:
                    context.close()
                    browser.close()

            # Build idempotency key from the best identifier we have.
            video_id = (result.get("video_id") if isinstance(result, dict) else None) or None
            stable_id = str(video_id or video_url)
            idempotency_key = make_idempotency_key(str(platform or result.get("platform") or ""), stable_id)

            videos_repo.upsert_metrics(
                idempotency_key=idempotency_key,
                metrics={**(result if isinstance(result, dict) else {}), "platform": platform or result.get("platform")},
                job_id=str(job_id),
                correlation_id=correlation_id,
                raw={"payload": data, "result": result},
            )

            jobs_repo.mark_success(job_id=str(job_id))
            log.info("scrape succeeded", extra={"idempotency_key": idempotency_key})

            return {
                "ok": True,
                "task": task_name,
                "job_id": job_id,
                "correlation_id": correlation_id,
                "payload": data,
                "data": result,
                "idempotency_key": idempotency_key,
            }
        except Exception as e:
            summary = categorize_exception(e)
            # Retry policy: only retry transient categories.
            if summary.retryable:
                jobs_repo.mark_retrying(job_id=str(job_id), category=summary.category, message=summary.message[:2000])
                log.warning("scrape retrying", extra={"error_category": summary.category, "retryable": True})
                retries = int(getattr(task_self.request, "retries", 0) or 0)
                countdown = min(60 * 30, 2**retries)  # cap at 30 minutes
                try:
                    raise task_self.retry(exc=e, countdown=countdown, max_retries=5)
                except Exception as retry_exc:
                    # If max retries exceeded, Celery raises MaxRetriesExceededError (or similar).
                    if retry_exc.__class__.__name__ == "MaxRetriesExceededError":
                        jobs_repo.mark_failed(
                            job_id=str(job_id), category=summary.category, message=f"max retries exceeded: {summary.message}"[:2000]
                        )
                        log.warning("max retries exceeded; marking failed", extra={"error_category": summary.category})
                    raise

            jobs_repo.mark_failed(job_id=str(job_id), category=summary.category, message=summary.message[:2000])
            log.warning("scrape failed", extra={"error_category": summary.category, "retryable": False})

            return {
                "ok": False,
                "task": task_name,
                "job_id": job_id,
                "correlation_id": correlation_id,
                "payload": data,
                "error_category": summary.category,
                "error": summary.message,
            }

    @celery_app.task(name="app.tasks.scrape.scrape_tiktok", bind=True)
    def scrape_tiktok(self: Any, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        from playwright.sync_api import sync_playwright

        # keep import for dependency friendliness; actual work is in _run_video_scrape
        _ = sync_playwright
        return _run_video_scrape(task_self=self, task_name="scrape_tiktok", payload=payload, scrape_fn=scrape_tiktok_video)

    @celery_app.task(name="app.tasks.scrape.scrape_instagram", bind=True)
    def scrape_instagram(self: Any, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        from playwright.sync_api import sync_playwright

        _ = sync_playwright
        return _run_video_scrape(
            task_self=self, task_name="scrape_instagram", payload=payload, scrape_fn=scrape_instagram_video
        )

    @celery_app.task(name="app.tasks.scrape.refresh_tiktok", bind=True)
    def refresh_tiktok(self: Any, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        return _run_video_scrape(task_self=self, task_name="refresh_tiktok", payload=payload, scrape_fn=scrape_tiktok_video)

    @celery_app.task(name="app.tasks.scrape.refresh_instagram", bind=True)
    def refresh_instagram(self: Any, payload: dict[str, Any] | None = None) -> dict[str, Any]:
        return _run_video_scrape(
            task_self=self, task_name="refresh_instagram", payload=payload, scrape_fn=scrape_instagram_video
        )

