"""GET /tickets/stats against real Postgres.

The rules themselves are unit-tested in tests/unit/tickets/test_stats.py;
here we check the endpoint reads the right rows (owner, leaves, history)
and validates its period. Times are backdated with SQL, as in
test_archive.py, because asyncpg doesn't see a frozen clock.
"""

from __future__ import annotations

from collections.abc import AsyncIterator, Awaitable, Callable
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker

API = "/api/v1"

# A full week in the past, so every timestamp below is history.
START = datetime(2026, 11, 2, tzinfo=UTC)
END = START + timedelta(days=7)
PARAMS = {"start": START.isoformat(), "end": END.isoformat()}

SqlFn = Callable[[str, dict[str, Any]], Awaitable[None]]


@pytest_asyncio.fixture
async def _sql(_engine: AsyncEngine) -> AsyncIterator[SqlFn]:
    factory = async_sessionmaker(_engine, expire_on_commit=False)

    async def _do(statement: str, params: dict[str, Any]) -> None:
        async with factory() as session:
            await session.execute(text(statement), params)
            await session.commit()

    yield _do


async def _create(client: AsyncClient, **body: Any) -> str:
    resp = await client.post(f"{API}/tickets", json=body)
    assert resp.status_code == 201, resp.text
    return str(resp.json()["id"])


async def _finish(client: AsyncClient, ticket_id: str, sql: SqlFn, resolved: datetime) -> None:
    """Open -> Doing -> Done, then move both the Doing entry and the
    resolution into the past (Doing two hours before resolving)."""
    await client.put(f"{API}/tickets/{ticket_id}/status", json={"status": "Doing"})
    await client.put(f"{API}/tickets/{ticket_id}/status", json={"status": "Done"})
    await sql(
        "UPDATE tickets SET resolved_at = :when WHERE id = :id",
        {"id": ticket_id, "when": resolved},
    )
    await sql(
        "UPDATE ticket_events SET created_at = :when WHERE ticket_id = :id AND to_status = 'Doing'",
        {"id": ticket_id, "when": resolved - timedelta(hours=2)},
    )


async def test_requires_a_session(client: AsyncClient) -> None:
    assert (await client.get(f"{API}/tickets/stats", params=PARAMS)).status_code == 401


async def test_empty_week(authed_client: AsyncClient) -> None:
    resp = await authed_client.get(f"{API}/tickets/stats", params=PARAMS)
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["plan"]["planned_count"] == 0
    assert body["current"]["completion_rate"] is None
    assert len(body["days"]) == 7
    assert len(body["weeks"]) == 8
    assert body["weekly_capacity_hours"] is None
    assert body["period_capacity_hours"] is None


async def test_counts_hours_leaves_and_capacity(authed_client: AsyncClient, _sql: SqlFn) -> None:
    due = (START + timedelta(days=2)).isoformat()
    parent = await _create(authed_client, title="Goal", estimate_minutes=960)
    child = await _create(
        authed_client, title="Step", parent_id=parent, due_at=due, estimate_minutes=240
    )
    open_one = await _create(authed_client, title="Later", due_at=due, estimate_minutes=60)
    await _finish(authed_client, child, _sql, START + timedelta(days=2, hours=10))
    await authed_client.patch(f"{API}/user/settings", json={"weekly_capacity_hours": 20})

    body = (await authed_client.get(f"{API}/tickets/stats", params=PARAMS)).json()

    # The parent's own 16 h never counts; only the two leaves do.
    assert body["plan"]["planned_count"] == 2
    assert body["plan"]["planned_hours"] == 5
    assert body["plan"]["carried_count"] == 1
    assert body["current"]["done_count"] == 1
    assert body["current"]["done_hours"] == 4
    assert body["current"]["on_time_count"] == 1
    assert body["current"]["median_cycle_hours"] == 2
    assert body["days"][2]["done_hours"] == 4
    assert body["weekly_capacity_hours"] == 20
    assert body["period_capacity_hours"] == 20
    assert body["weeks"][-1]["done_hours"] == 4
    assert [g["title"] for g in body["goals"]] == ["Goal"]
    assert body["goals"][0]["children_done_hours"] == 4
    assert [a["ticket_id"] for a in body["attention"]] == [open_one]
    assert body["attention"][0]["reason"] == "overdue"


async def test_other_users_tickets_never_count(client: AsyncClient) -> None:
    transport = client._transport
    assert isinstance(transport, ASGITransport)
    alice = AsyncClient(transport=transport, base_url=str(client.base_url))
    bob = AsyncClient(transport=transport, base_url=str(client.base_url))
    for c, name in ((alice, "alice_stats"), (bob, "bob_stats")):
        r = await c.post(f"{API}/users", json={"username": name, "password": "hunter22hunter"})
        assert r.status_code == 201

    await _create(alice, title="alice", due_at=(START + timedelta(days=1)).isoformat())

    alice_body = (await alice.get(f"{API}/tickets/stats", params=PARAMS)).json()
    bob_body = (await bob.get(f"{API}/tickets/stats", params=PARAMS)).json()
    assert alice_body["plan"]["planned_count"] == 1
    assert bob_body["plan"]["planned_count"] == 0
    assert bob_body["attention"] == []


async def test_period_is_validated(authed_client: AsyncClient) -> None:
    url = f"{API}/tickets/stats"
    naive = {"start": "2026-11-02T00:00:00", "end": "2026-11-09T00:00:00"}
    backwards = {"start": END.isoformat(), "end": START.isoformat()}
    too_long = {"start": START.isoformat(), "end": (START + timedelta(days=120)).isoformat()}
    for params in (naive, backwards, too_long, {"start": START.isoformat()}):
        assert (await authed_client.get(url, params=params)).status_code == 422, params


async def test_reports_due_date_slip(authed_client: AsyncClient, _sql: SqlFn) -> None:
    due = START + timedelta(days=1)
    on_time = await _create(authed_client, title="On time", due_at=due.isoformat())
    late = await _create(authed_client, title="Late", due_at=due.isoformat(), estimate_minutes=120)
    await _finish(authed_client, on_time, _sql, due + timedelta(hours=8))
    await _finish(authed_client, late, _sql, due + timedelta(days=3, hours=12))

    slip = (await authed_client.get(f"{API}/tickets/stats", params=PARAMS)).json()["slip"]

    assert slip["finished_count"] == 2
    assert slip["late_count"] == 1
    assert slip["late_hours"] == 2
    assert slip["median_slip_days"] == 2.5
    assert [b["count"] for b in slip["buckets"]] == [1, 0, 1, 0, 0]
    assert [t["ticket_id"] for t in slip["tickets"]] == [late]
    assert slip["tickets"][0]["slip_days"] == 2.5
    assert len(slip["weeks"]) == 8
    assert slip["weeks"][-1]["late_count"] == 1
