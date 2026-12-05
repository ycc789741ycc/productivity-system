import asyncio
import os
import uuid
from collections.abc import AsyncIterator, Iterator
from pathlib import Path

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import URL, make_url, text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    async_sessionmaker,
    create_async_engine,
)
from testcontainers.postgres import PostgresContainer

BACKEND_ROOT = Path(__file__).resolve().parents[2]


async def _execute_autocommit(url: URL, statement: str) -> None:
    # CREATE and DROP DATABASE refuse to run inside a transaction.
    eng = create_async_engine(url, isolation_level="AUTOCOMMIT")
    try:
        async with eng.connect() as conn:
            await conn.execute(text(statement))
    finally:
        await eng.dispose()


@pytest.fixture(scope="session")
def _database_url() -> Iterator[str]:
    """A database of this run's own, dropped when the run ends.

    `make test-integration` passes .env's DATABASE_URL, the running stack's
    Postgres (ADR 0016): the suite creates a throwaway database beside the
    developer's, so their data is never read or truncated and the run can be
    repeated without wiping anything. Run without one (pytest by hand, outside
    make), it starts its own Postgres with testcontainers instead.
    """
    server_url = os.environ.get("DATABASE_URL")
    if not server_url:
        with PostgresContainer("postgres:16-alpine", driver="asyncpg") as container:
            yield container.get_connection_url()
        return

    url = make_url(server_url)
    name = f"{url.database}_it_{uuid.uuid4().hex[:12]}"
    maintenance = url.set(database="postgres")
    asyncio.run(_execute_autocommit(maintenance, f'CREATE DATABASE "{name}"'))
    try:
        yield url.set(database=name).render_as_string(hide_password=False)
    finally:
        asyncio.run(
            _execute_autocommit(maintenance, f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')
        )


@pytest.fixture(scope="session", autouse=True)
def _env(_database_url: str) -> Iterator[None]:
    overrides = {
        "DATABASE_URL": _database_url,
        "ADMIN_USERNAME": "tester",
        "ADMIN_PASSWORD": "supersecret-please-change",
        "COOKIE_SECURE": "false",
        "ENVIRONMENT": "test",
        "SESSION_COOKIE_NAME": "tk_session",
        # Fixed Fernet key so tests are deterministic.
        "SETTINGS_ENCRYPTION_KEY": "50Nk6V3WuLw3c0_ufMKIByuqWorowRbN7j9HdNHrlXo=",
    }
    saved = {k: os.environ.get(k) for k in overrides}
    os.environ.update(overrides)

    from productivity_system.config import get_settings

    get_settings.cache_clear()

    yield

    for k, v in saved.items():
        if v is None:
            os.environ.pop(k, None)
        else:
            os.environ[k] = v
    get_settings.cache_clear()


@pytest.fixture(scope="session", autouse=True)
def _migrations(_env: None) -> None:
    from alembic import command
    from alembic.config import Config

    cfg = Config(str(BACKEND_ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_ROOT / "alembic"))
    command.upgrade(cfg, "head")


@pytest.fixture(scope="session", autouse=True)
def _bootstrap_admin(_migrations: None) -> None:
    from productivity_system.auth.service import bootstrap_admin
    from productivity_system.config import get_settings

    async def run() -> None:
        eng = create_async_engine(get_settings().database_url, future=True)
        try:
            async with async_sessionmaker(eng, expire_on_commit=False)() as db:
                await bootstrap_admin(db, get_settings())
        finally:
            await eng.dispose()

    asyncio.run(run())


@pytest_asyncio.fixture
async def _engine() -> AsyncIterator[AsyncEngine]:
    from productivity_system.config import get_settings

    eng = create_async_engine(get_settings().database_url, future=True)
    try:
        yield eng
    finally:
        await eng.dispose()


@pytest_asyncio.fixture
async def _truncate(_engine: AsyncEngine) -> AsyncIterator[None]:
    yield
    factory = async_sessionmaker(_engine, expire_on_commit=False)
    async with factory() as db:
        await db.execute(
            text(
                "TRUNCATE TABLE model_catalog_cache, user_settings, "
                "ticket_materials, skill_materials, materials, "
                "ticket_comments, ticket_events, tickets, "
                "sprint_plan_proposals, sprints, "
                "skill_answers, skill_attempts, skill_questions, learning_skill_prerequisites, "
                "learning_skills, learning_goals, "
                "flashcard_reviews, flashcard_imports, flashcards, api_tokens, sessions"
            )
        )
        await db.commit()


@pytest_asyncio.fixture
async def client(_truncate: None, _engine: AsyncEngine) -> AsyncIterator[AsyncClient]:
    from productivity_system.db import get_session
    from productivity_system.main import create_app

    factory = async_sessionmaker(_engine, expire_on_commit=False)

    async def _override_get_session() -> AsyncIterator[object]:
        async with factory() as session:
            try:
                yield session
                await session.commit()
            except Exception:
                await session.rollback()
                raise

    app = create_app()
    app.dependency_overrides[get_session] = _override_get_session

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as c:
        yield c


@pytest_asyncio.fixture
async def authed_client(client: AsyncClient) -> AsyncClient:
    resp = await client.post(
        "/api/v1/sessions",
        json={"username": "tester", "password": "supersecret-please-change"},
    )
    assert resp.status_code == 201
    return client
