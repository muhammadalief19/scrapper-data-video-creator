from __future__ import annotations

from kombu import Exchange, Queue

from app.core.settings import settings
from app.core.logging import configure_logging

try:
    # Celery is only needed at runtime; this file is still safe to import
    # even before dependencies are installed (e.g. in some editors).
    from celery import Celery
except Exception:  # pragma: no cover
    Celery = None  # type: ignore[assignment]


if Celery is None:  # pragma: no cover
    # Allows type-checkers/editors to open the project without crashing.
    celery_app = None
else:
    configure_logging(settings.log_level)
    celery_app = Celery(
        "scrapper-video-data",
        broker=settings.celery_broker_url,
        backend=settings.celery_result_backend,
        include=["app.tasks.scrape"],
    )

    # Explicit queue declarations + routes.
    celery_app.conf.update(
        task_default_queue="scrape.low",
        task_queues=(
            Queue(
                "scrape.low",
                Exchange("scrape.low", type="direct"),
                routing_key="scrape.low",
            ),
            Queue(
                "scrape.refresh",
                Exchange("scrape.refresh", type="direct"),
                routing_key="scrape.refresh",
            ),
        ),
        task_routes={
            # Low priority scraping (on-demand / refresh triggers)
            "app.tasks.scrape.scrape_tiktok": {"queue": "scrape.low", "routing_key": "scrape.low"},
            "app.tasks.scrape.scrape_instagram": {
                "queue": "scrape.low",
                "routing_key": "scrape.low",
            },
            # Refresh jobs (scheduled / heavier)
            "app.tasks.scrape.refresh_tiktok": {
                "queue": "scrape.refresh",
                "routing_key": "scrape.refresh",
            },
            "app.tasks.scrape.refresh_instagram": {
                "queue": "scrape.refresh",
                "routing_key": "scrape.refresh",
            },
        },
        task_acks_late=True,
        worker_prefetch_multiplier=1,
        broker_connection_retry_on_startup=True,
    )

