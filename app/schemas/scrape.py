from __future__ import annotations

from enum import Enum
from typing import Any

from pydantic import BaseModel, Field, HttpUrl


class ScrapePlatform(str, Enum):
    tiktok = "tiktok"
    instagram = "instagram"


class ScrapeRequest(BaseModel):
    platform: ScrapePlatform
    video_url: HttpUrl = Field(..., description="Public video URL to scrape.")
    mode: str = Field(default="scrape", description="Either 'scrape' or 'refresh'.")
    metadata: dict[str, Any] | None = Field(
        default=None,
        description="Optional free-form metadata to carry through the job.",
    )


class ScrapeEnqueueResponse(BaseModel):
    job_id: str
    correlation_id: str
    platform: ScrapePlatform
    mode: str


class ScrapeJobDbStatus(BaseModel):
    status: str
    attempts: int
    error_category: str | None = None
    error_message: str | None = None
    updated_at: str
    started_at: str | None = None
    finished_at: str | None = None


class ScrapeJobStatusResponse(BaseModel):
    job_id: str
    state: str
    ready: bool
    successful: bool | None
    result: Any | None = None
    error: str | None = None
    db: ScrapeJobDbStatus | None = None
