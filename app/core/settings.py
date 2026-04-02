from __future__ import annotations

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """
    Centralized environment-based configuration.

    Uses `.env` when present for local development.
    """

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # App
    app_name: str = "scrapper-video-data"
    environment: str = "development"
    log_level: str = "INFO"

    # MySQL (used by the repository layer later)
    mysql_dsn: str = Field(
        default="mysql+pymysql://user:pass@localhost:3306/scrapper",
        description="SQLAlchemy-style DSN (placeholder for now).",
    )

    # Redis (used by Celery broker + result backend)
    redis_url: str = "redis://localhost:6379/0"
    celery_broker_url: str = "redis://localhost:6379/0"
    celery_result_backend: str = "redis://localhost:6379/1"


settings = Settings()

