from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import APIRouter, FastAPI

from ticket_system.auth import sessions_router, users_router
from ticket_system.auth.service import bootstrap_admin
from ticket_system.config import get_settings
from ticket_system.csrf import build_origin_csrf_middleware
from ticket_system.db import get_session_factory
from ticket_system.health import router as health_router
from ticket_system.tickets import router as tickets_router


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    factory = get_session_factory()
    async with factory() as db:
        await bootstrap_admin(db, get_settings())
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="Ticket System",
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

    app.include_router(v1)
    app.include_router(health_router)

    return app


app = create_app()
