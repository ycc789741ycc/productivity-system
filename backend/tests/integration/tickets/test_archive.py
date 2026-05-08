"""Auto-archive of Done tickets older than ARCHIVE_AFTER (7 days).

The state is derived at query time — no scheduler, no ``archived``
column. The /tickets list endpoint accepts ``archived=active|archived
|all`` (default ``active``); we backdate ``resolved_at`` directly with
SQL to simulate time passing rather than using freezegun on the wall
clock (asyncpg doesn't see the freezegun patch).
"""

from __future__ import annotations

from collections.abc import AsyncIterator, Awaitable, Callable
from datetime import UTC, datetime, timedelta

import pytest
import pytest_asyncio
from httpx import AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker

API = "/api/v1"


async def _move_to_done(client: AsyncClient, ticket_id: str) -> None:
    """Open → Doing → Done so the lifecycle accepts each transition."""
    await client.put(f"{API}/tickets/{ticket_id}/status", json={"status": "Doing"})
    await client.put(f"{API}/tickets/{ticket_id}/status", json={"status": "Done"})


BackdateFn = Callable[[str, datetime], Awaitable[None]]


@pytest_asyncio.fixture
async def _backdate(_engine: AsyncEngine) -> AsyncIterator[BackdateFn]:
    """Helper: rewrite resolved_at directly so we can simulate "Done for N days"."""
    factory = async_sessionmaker(_engine, expire_on_commit=False)

    async def _do(ticket_id: str, when: datetime) -> None:
        async with factory() as session:
            await session.execute(
                text("UPDATE tickets SET resolved_at = :when WHERE id = :id"),
                {"id": ticket_id, "when": when},
            )
            await session.commit()

    yield _do


@pytest.mark.usefixtures("_truncate")
async def test_recent_done_tickets_stay_active(
    authed_client: AsyncClient, _backdate: BackdateFn
) -> None:
    create = await authed_client.post(f"{API}/tickets", json={"title": "fresh"})
    tid = create.json()["id"]
    await _move_to_done(authed_client, tid)
    # resolved_at is now() — well within the archive window.

    active = (await authed_client.get(f"{API}/tickets")).json()
    assert any(t["id"] == tid for t in active["items"])

    archived = (await authed_client.get(f"{API}/tickets", params={"archived": "archived"})).json()
    assert all(t["id"] != tid for t in archived["items"])


@pytest.mark.usefixtures("_truncate")
async def test_old_done_tickets_archive(authed_client: AsyncClient, _backdate: BackdateFn) -> None:
    create = await authed_client.post(f"{API}/tickets", json={"title": "stale"})
    tid = create.json()["id"]
    await _move_to_done(authed_client, tid)
    await _backdate(tid, datetime.now(UTC) - timedelta(days=8))

    # Default (active) excludes it.
    active = (await authed_client.get(f"{API}/tickets")).json()
    assert all(t["id"] != tid for t in active["items"])

    # Archive view includes it.
    archived = (await authed_client.get(f"{API}/tickets", params={"archived": "archived"})).json()
    assert any(t["id"] == tid for t in archived["items"])

    # archived=all returns everything regardless.
    every = (await authed_client.get(f"{API}/tickets", params={"archived": "all"})).json()
    assert any(t["id"] == tid for t in every["items"])


@pytest.mark.usefixtures("_truncate")
async def test_reopening_unarchives(authed_client: AsyncClient, _backdate: BackdateFn) -> None:
    """Done → Open clears resolved_at via the lifecycle, so the ticket
    moves out of the archive bucket immediately."""
    create = await authed_client.post(f"{API}/tickets", json={"title": "reopen"})
    tid = create.json()["id"]
    await _move_to_done(authed_client, tid)
    await _backdate(tid, datetime.now(UTC) - timedelta(days=14))
    # Confirm it's archived.
    archived = (await authed_client.get(f"{API}/tickets", params={"archived": "archived"})).json()
    assert any(t["id"] == tid for t in archived["items"])

    # Reopen it.
    reopen = await authed_client.put(f"{API}/tickets/{tid}/status", json={"status": "Open"})
    assert reopen.status_code == 200

    active = (await authed_client.get(f"{API}/tickets")).json()
    assert any(t["id"] == tid for t in active["items"])
    archived_after = (
        await authed_client.get(f"{API}/tickets", params={"archived": "archived"})
    ).json()
    assert all(t["id"] != tid for t in archived_after["items"])


@pytest.mark.usefixtures("_truncate")
async def test_old_failed_tickets_archive(
    authed_client: AsyncClient, _backdate: BackdateFn
) -> None:
    """Failed tickets follow the same auto-archive rule as Done."""
    create = await authed_client.post(f"{API}/tickets", json={"title": "old failed"})
    tid = create.json()["id"]
    await authed_client.put(f"{API}/tickets/{tid}/status", json={"status": "Failed"})
    await _backdate(tid, datetime.now(UTC) - timedelta(days=30))

    active = (await authed_client.get(f"{API}/tickets")).json()
    assert all(t["id"] != tid for t in active["items"])
    archived_only = (
        await authed_client.get(f"{API}/tickets", params={"archived": "archived"})
    ).json()
    assert any(t["id"] == tid for t in archived_only["items"])


@pytest.mark.usefixtures("_truncate")
async def test_recent_failed_tickets_stay_active(
    authed_client: AsyncClient, _backdate: BackdateFn
) -> None:
    """A just-failed ticket should not be archived yet."""
    create = await authed_client.post(f"{API}/tickets", json={"title": "fresh failed"})
    tid = create.json()["id"]
    await authed_client.put(f"{API}/tickets/{tid}/status", json={"status": "Failed"})
    # resolved_at is now() — well within the archive window.

    active = (await authed_client.get(f"{API}/tickets")).json()
    assert any(t["id"] == tid for t in active["items"])


@pytest.mark.usefixtures("_truncate")
async def test_unarchive_auto_archived_failed_reopens(
    authed_client: AsyncClient, _backdate: BackdateFn
) -> None:
    """Unarchiving an auto-archived Failed ticket reopens it to Open."""
    create = await authed_client.post(f"{API}/tickets", json={"title": "stale-failed"})
    tid = create.json()["id"]
    await authed_client.put(f"{API}/tickets/{tid}/status", json={"status": "Failed"})
    await _backdate(tid, datetime.now(UTC) - timedelta(days=14))

    unarchive = await authed_client.put(f"{API}/tickets/{tid}/archive", json={"archived": False})
    assert unarchive.status_code == 200
    body = unarchive.json()
    assert body["archived_at"] is None
    assert body["status"] == "Open"
    assert body["resolved_at"] is None


@pytest.mark.usefixtures("_truncate")
async def test_manual_archive_moves_open_ticket(authed_client: AsyncClient) -> None:
    """A user can archive any ticket regardless of status."""
    create = await authed_client.post(f"{API}/tickets", json={"title": "wip"})
    tid = create.json()["id"]
    archive = await authed_client.put(f"{API}/tickets/{tid}/archive", json={"archived": True})
    assert archive.status_code == 200
    assert archive.json()["archived_at"] is not None

    active = (await authed_client.get(f"{API}/tickets")).json()
    assert all(t["id"] != tid for t in active["items"])
    archived_only = (
        await authed_client.get(f"{API}/tickets", params={"archived": "archived"})
    ).json()
    assert any(t["id"] == tid for t in archived_only["items"])


@pytest.mark.usefixtures("_truncate")
async def test_manual_unarchive_restores(authed_client: AsyncClient) -> None:
    """Unarchive clears archived_at; the ticket returns to the active list."""
    create = await authed_client.post(f"{API}/tickets", json={"title": "back-and-forth"})
    tid = create.json()["id"]
    await authed_client.put(f"{API}/tickets/{tid}/archive", json={"archived": True})
    unarchive = await authed_client.put(f"{API}/tickets/{tid}/archive", json={"archived": False})
    assert unarchive.status_code == 200
    assert unarchive.json()["archived_at"] is None

    active = (await authed_client.get(f"{API}/tickets")).json()
    assert any(t["id"] == tid for t in active["items"])


@pytest.mark.usefixtures("_truncate")
async def test_unarchive_auto_archived_reopens(
    authed_client: AsyncClient, _backdate: BackdateFn
) -> None:
    """Unarchive on an auto-archived (Done + old) ticket reopens it so the
    user actually sees it leave the Archive view."""
    create = await authed_client.post(f"{API}/tickets", json={"title": "stale-done"})
    tid = create.json()["id"]
    await _move_to_done(authed_client, tid)
    await _backdate(tid, datetime.now(UTC) - timedelta(days=14))

    unarchive = await authed_client.put(f"{API}/tickets/{tid}/archive", json={"archived": False})
    assert unarchive.status_code == 200
    body = unarchive.json()
    assert body["archived_at"] is None
    assert body["status"] == "Open"
    assert body["resolved_at"] is None

    active = (await authed_client.get(f"{API}/tickets")).json()
    assert any(t["id"] == tid for t in active["items"])
