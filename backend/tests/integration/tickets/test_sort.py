"""Ticket list ordering: newest first by default, or by due date."""

from datetime import UTC, datetime, timedelta
from typing import Any

from httpx import AsyncClient

API = "/api/v1"
BASE = datetime(2026, 11, 20, tzinfo=UTC)


async def _create(client: AsyncClient, **body: Any) -> str:
    resp = await client.post(f"{API}/tickets", json=body)
    assert resp.status_code == 201, resp.text
    return str(resp.json()["title"])


def _due(days: int) -> str:
    return (BASE + timedelta(days=days)).isoformat()


async def test_due_sort_puts_open_work_by_due_date_then_resolved_newest(
    authed_client: AsyncClient,
) -> None:
    await _create(authed_client, title="no due")
    await _create(authed_client, title="due later", due_at=_due(5))
    await _create(authed_client, title="overdue", due_at=_due(-3))
    await _create(authed_client, title="due soon low", due_at=_due(1), priority="Low")
    await _create(authed_client, title="due soon high", due_at=_due(1), priority="High")
    done_resp = await authed_client.post(
        f"{API}/tickets", json={"title": "done early due", "due_at": _due(-10)}
    )
    done_id = done_resp.json()["id"]
    for step in ("Doing", "Done"):
        resp = await authed_client.put(f"{API}/tickets/{done_id}/status", json={"status": step})
        assert resp.status_code == 200, resp.text

    resp = await authed_client.get(f"{API}/tickets", params={"sort": "due"})

    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert [t["title"] for t in body["items"]] == [
        "overdue",
        "due soon high",
        "due soon low",
        "due later",
        "no due",
        "done early due",
    ]
    assert body["next_cursor"] is None
    assert body["total"] == 6


async def test_due_sort_respects_limit_and_total(authed_client: AsyncClient) -> None:
    for i in range(3):
        await _create(authed_client, title=f"t{i}", due_at=_due(i))

    body = (await authed_client.get(f"{API}/tickets", params={"sort": "due", "limit": 2})).json()

    assert [t["title"] for t in body["items"]] == ["t0", "t1"]
    assert body["total"] == 3
    assert body["next_cursor"] is None


async def test_default_stays_newest_first(authed_client: AsyncClient) -> None:
    await _create(authed_client, title="first", due_at=_due(1))
    await _create(authed_client, title="second", due_at=_due(9))

    body = (await authed_client.get(f"{API}/tickets")).json()

    assert [t["title"] for t in body["items"]] == ["second", "first"]


async def test_due_sort_rejects_a_cursor(authed_client: AsyncClient) -> None:
    resp = await authed_client.get(f"{API}/tickets", params={"sort": "due", "cursor": "abc"})
    assert resp.status_code == 400


async def test_unknown_sort_is_rejected(authed_client: AsyncClient) -> None:
    resp = await authed_client.get(f"{API}/tickets", params={"sort": "title"})
    assert resp.status_code == 422
