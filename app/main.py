from fastapi import FastAPI

from app.api.routers.health import router as health_router
from app.api.routers.scrape import router as scrape_router
from app.core.logging import configure_logging
from app.core.settings import settings


def create_app() -> FastAPI:
    configure_logging(settings.log_level)
    application = FastAPI(title=settings.app_name)
    application.include_router(health_router)
    application.include_router(scrape_router)
    return application


app = create_app()

