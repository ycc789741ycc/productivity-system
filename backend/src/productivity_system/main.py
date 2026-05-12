from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import APIRouter, FastAPI

from productivity_system.auth import sessions_router, users_router
from productivity_system.auth.service import bootstrap_admin
from productivity_system.config import Settings, get_settings
from productivity_system.csrf import build_origin_csrf_middleware
from productivity_system.db import get_session_factory
from productivity_system.flashcards import router as flashcards_router
from productivity_system.health import router as health_router
from productivity_system.news import router as news_router
from productivity_system.news.scheduler import NewsScheduler
from productivity_system.tickets import router as tickets_router
from productivity_system.user_settings import router as user_settings_router


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings: Settings = get_settings()
    factory = get_session_factory()
    async with factory() as db:
        await bootstrap_admin(db, settings)

    scheduler: NewsScheduler | None = None
    if settings.news_scheduler_enabled:
        scheduler = NewsScheduler(settings=settings, session_factory=factory)
        await scheduler.start()
        await scheduler.register_existing()
    app.state.news_scheduler = scheduler

    try:
        yield
    finally:
        if scheduler is not None:
            await scheduler.shutdown()


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="Productivity System",
        version="0.1.0",
        lifespan=lifespan,
        docs_url="/api/v1/docs",
        openapi_url="/api/v1/openapi.json",
        redoc_url="/api/v1/redoc",
    )

    app.middleware("http")(build_origin_csrf_middleware(settings))

    v1 = APIRouter(prefix="/api/v1")
    v1.include_router(sessions_router)
    v1.include_router(users_router)
    v1.include_router(tickets_router)
    v1.include_router(news_router)
    v1.include_router(user_settings_router)
    v1.include_router(flashcards_router)

    app.include_router(v1)
    app.include_router(health_router)

    return app


app = create_app()
