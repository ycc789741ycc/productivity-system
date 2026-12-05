import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import APIRouter, FastAPI

from productivity_system.api_tokens import router as api_tokens_router
from productivity_system.auth import sessions_router, users_router
from productivity_system.auth.service import bootstrap_admin
from productivity_system.config import Settings, get_settings
from productivity_system.csrf import build_origin_csrf_middleware
from productivity_system.db import get_session_factory
from productivity_system.flashcards import router as flashcards_router
from productivity_system.health import router as health_router
from productivity_system.knowledge import (
    materials_router,
    skill_materials_router,
    ticket_materials_router,
)
from productivity_system.learning import (
    answers_router,
    attempts_router,
    evaluations_router,
    goals_router,
    skills_router,
)
from productivity_system.logging_config import configure_logging, resolve_level
from productivity_system.sprints import backlog_router, proposals_router, sprints_router
from productivity_system.tickets import router as tickets_router
from productivity_system.user_settings import router as user_settings_router

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings: Settings = get_settings()
    # Explicit allow-list of non-sensitive fields. Never log `settings` itself:
    # database_url carries the database password as a plain string.
    logger.info(
        "startup: environment=%s log_level=%s news_ai_provider=%s",
        settings.environment,
        resolve_level(settings),
        settings.news_ai_provider,
    )

    factory = get_session_factory()
    # uvicorn logs a generic "Application startup failed" without saying which
    # step died; these handlers name the step, then re-raise so a broken
    # bootstrap still aborts startup.
    try:
        async with factory() as db:
            await bootstrap_admin(db, settings)
    except Exception:
        logger.exception("startup failed during admin bootstrap")
        raise
    logger.info("startup: admin account ensured")

    yield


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
    v1.include_router(user_settings_router)
    v1.include_router(flashcards_router)
    v1.include_router(api_tokens_router)
    v1.include_router(sprints_router)
    v1.include_router(backlog_router)
    v1.include_router(proposals_router)
    v1.include_router(goals_router)
    v1.include_router(skills_router)
    v1.include_router(evaluations_router)
    v1.include_router(answers_router)
    v1.include_router(attempts_router)
    v1.include_router(materials_router)
    v1.include_router(ticket_materials_router)
    v1.include_router(skill_materials_router)

    app.include_router(v1)
    app.include_router(health_router)

    return app


# Configured at import time rather than inside create_app(): uvicorn applies its
# own LOGGING_CONFIG in Config.__init__ and imports this module later, from
# Config.load(), so ours lands second and wins. create_app() would be the wrong
# hook — the integration suite builds an app per test.
configure_logging(get_settings())

app = create_app()
