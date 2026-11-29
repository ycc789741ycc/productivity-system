"""Sprints and the backlog against real Postgres (ADR 0008)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

from httpx import ASGITransport, AsyncClient

API = "/api/v1"
MONDAY = datetime(2026, 11, 23, tzinfo=UTC)


async def _ticket(client: AsyncClient, title: str, **body: Any) -> str:
    resp = await client.post(f"{API}/tickets", json={"title": title, **body})
    assert resp.status_code == 201, resp.text
    return str(resp.json()["id"])


async def _sprint(client: AsyncClient, start: datetime = MONDAY, **body: Any) -> dict[str, Any]:
    resp = await client.post(f"{API}/sprints", json={"start_at": start.isoformat(), **body})
    assert resp.status_code == 201, resp.text
    sprint: dict[str, Any] = resp.json()
    return sprint


async def _add(client: AsyncClient, sprint_id: str, ticket_id: str) -> None:
    resp = await client.put(f"{API}/sprints/{sprint_id}/tickets/{ticket_id}")
    assert resp.status_code == 204, resp.text


async def _status(client: AsyncClient, ticket_id: str, *statuses: str) -> None:
    for value in statuses:
        resp = await client.put(f"{API}/tickets/{ticket_id}/status", json={"status": value})
        assert resp.status_code == 200, resp.text


async def _backlog_titles(client: AsyncClient) -> list[str]:
    body = (await client.get(f"{API}/backlog")).json()
    return [t["title"] for t in body["items"]]


def _fresh(client: AsyncClient) -> AsyncClient:
    transport = client._transport
    assert isinstance(transport, ASGITransport)
    return AsyncClient(transport=transport, base_url=str(client.base_url))


async def test_new_sprint_lasts_one_week_by_default(authed_client: AsyncClient) -> None:
    sprint = await _sprint(authed_client, goal="Ship it")

    assert sprint["number"] == 1
    assert sprint["status"] == "Planned"
    assert sprint["goal"] == "Ship it"
    end = datetime.fromisoformat(sprint["end_at"])
    assert end - datetime.fromisoformat(sprint["start_at"]) == timedelta(weeks=1)


async def test_sprint_length_setting_applies_to_new_sprints(authed_client: AsyncClient) -> None:
    resp = await authed_client.patch(f"{API}/user/settings", json={"sprint_length_weeks": 2})
    assert resp.status_code == 200, resp.text
    assert resp.json()["sprint_length_weeks"] == 2

    sprint = await _sprint(authed_client)
    end = datetime.fromisoformat(sprint["end_at"])
    assert end - datetime.fromisoformat(sprint["start_at"]) == timedelta(weeks=2)

    bad = await authed_client.patch(f"{API}/user/settings", json={"sprint_length_weeks": 5})
    assert bad.status_code == 422


async def test_only_one_planned_sprint_and_no_overlap(authed_client: AsyncClient) -> None:
    first = await _sprint(authed_client)
    again = await authed_client.post(f"{API}/sprints", json={"start_at": MONDAY.isoformat()})
    assert again.status_code == 409

    started = await authed_client.post(f"{API}/sprints/{first['id']}/start")
    assert started.status_code == 200
    overlap = await authed_client.post(
        f"{API}/sprints", json={"start_at": (MONDAY + timedelta(days=3)).isoformat()}
    )
    assert overlap.status_code == 409
    after = await _sprint(authed_client, MONDAY + timedelta(weeks=1))
    assert after["number"] == 2


async def test_backlog_is_ranked_and_excludes_sprint_and_parent_tickets(
    authed_client: AsyncClient,
) -> None:
    parent = await _ticket(authed_client, "Goal")
    await _ticket(authed_client, "Child", parent_id=parent, estimate_minutes=120)
    other = await _ticket(authed_client, "Other", estimate_minutes=60)
    await _ticket(authed_client, "Loose")
    sprint = await _sprint(authed_client)
    await _add(authed_client, sprint["id"], other)

    body = (await authed_client.get(f"{API}/backlog")).json()

    # The parent has a child, so only the child counts; Other is in the sprint.
    assert [t["title"] for t in body["items"]] == ["Child", "Loose"]
    assert body["items"][0]["parent_title"] == "Goal"
    assert body["total_hours"] == 2
    assert body["unestimated_count"] == 1


async def test_reorder_puts_listed_tickets_first(authed_client: AsyncClient) -> None:
    a = await _ticket(authed_client, "A")
    await _ticket(authed_client, "B")
    c = await _ticket(authed_client, "C")

    resp = await authed_client.put(f"{API}/backlog/order", json={"ticket_ids": [c, a]})
    assert resp.status_code == 204
    assert await _backlog_titles(authed_client) == ["C", "A", "B"]

    done = await _ticket(authed_client, "Done one")
    await _status(authed_client, done, "Doing", "Done")
    bad = await authed_client.put(f"{API}/backlog/order", json={"ticket_ids": [done]})
    assert bad.status_code == 422


async def test_membership_rules_and_history(authed_client: AsyncClient) -> None:
    sprint = await _sprint(authed_client)
    tid = await _ticket(authed_client, "Work", estimate_minutes=240)
    await _add(authed_client, sprint["id"], tid)

    listed = (await authed_client.get(f"{API}/sprints/{sprint['id']}/tickets")).json()
    assert [t["id"] for t in listed["items"]] == [tid]
    assert listed["items"][0]["is_carried_over"] is False
    read = (await authed_client.get(f"{API}/sprints/{sprint['id']}")).json()
    assert (read["ticket_count"], read["scope_hours"]) == (1, 4)

    events = (await authed_client.get(f"{API}/tickets/{tid}/events")).json()["items"]
    assert events[0]["changes"]["sprint_id"] == {"from": None, "to": sprint["id"]}

    removed = await authed_client.delete(f"{API}/sprints/{sprint['id']}/tickets/{tid}")
    assert removed.status_code == 204
    assert await _backlog_titles(authed_client) == ["Work"]
    not_in = await authed_client.delete(f"{API}/sprints/{sprint['id']}/tickets/{tid}")
    assert not_in.status_code == 409

    finished = await _ticket(authed_client, "Finished")
    await _status(authed_client, finished, "Doing", "Done")
    refused = await authed_client.put(f"{API}/sprints/{sprint['id']}/tickets/{finished}")
    assert refused.status_code == 409


async def test_start_snapshots_and_close_carries_unfinished_into_next(
    authed_client: AsyncClient,
) -> None:
    await authed_client.patch(f"{API}/user/settings", json={"weekly_capacity_hours": 16})
    sprint = await _sprint(authed_client)
    done = await _ticket(authed_client, "Done", estimate_minutes=240)
    doing = await _ticket(authed_client, "Doing", estimate_minutes=120)
    failed = await _ticket(authed_client, "Failed", estimate_minutes=60)
    for tid in (done, doing, failed):
        await _add(authed_client, sprint["id"], tid)

    started = (await authed_client.post(f"{API}/sprints/{sprint['id']}/start")).json()
    assert started["status"] == "Active"
    assert started["committed_hours"] == 7
    # No closed sprints yet, so the weekly capacity is the forecast.
    assert started["forecast_hours"] == 16
    again = await authed_client.post(f"{API}/sprints/{sprint['id']}/start")
    assert again.status_code == 409

    await _status(authed_client, done, "Doing", "Done")
    await _status(authed_client, doing, "Doing")
    await _status(authed_client, failed, "Failed")

    resp = await authed_client.post(f"{API}/sprints/{sprint['id']}/close")
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["closed"]["status"] == "Closed"
    assert body["closed"]["done_hours"] == 4
    assert body["moved_ticket_count"] == 1
    following = body["next"]
    assert following["status"] == "Planned"
    assert following["number"] == 2
    assert following["start_at"] == sprint["end_at"]

    carried = (await authed_client.get(f"{API}/sprints/{following['id']}/tickets")).json()
    assert [t["title"] for t in carried["items"]] == ["Doing"]
    assert carried["items"][0]["is_carried_over"] is True
    kept = (await authed_client.get(f"{API}/sprints/{sprint['id']}/tickets")).json()
    assert {t["title"] for t in kept["items"]} == {"Done", "Failed"}

    closed_edit = await authed_client.patch(f"{API}/sprints/{sprint['id']}", json={"goal": "x"})
    assert closed_edit.status_code == 409


async def test_tickets_can_join_an_active_sprint(authed_client: AsyncClient) -> None:
    sprint = await _sprint(authed_client)
    first = await _ticket(authed_client, "Planned work", estimate_minutes=120)
    await _add(authed_client, sprint["id"], first)
    started = (await authed_client.post(f"{API}/sprints/{sprint['id']}/start")).json()
    assert started["committed_hours"] == 2

    late = await _ticket(authed_client, "Late addition", estimate_minutes=60)
    await _add(authed_client, sprint["id"], late)

    read = (await authed_client.get(f"{API}/sprints/{sprint['id']}")).json()
    assert (read["ticket_count"], read["scope_hours"], read["committed_hours"]) == (2, 3, 2)
    assert await _backlog_titles(authed_client) == []


async def test_close_uses_an_already_planned_next_sprint(authed_client: AsyncClient) -> None:
    current = await _sprint(authed_client)
    await authed_client.post(f"{API}/sprints/{current['id']}/start")
    planned = await _sprint(authed_client, MONDAY + timedelta(weeks=1))
    tid = await _ticket(authed_client, "Unfinished")
    await _add(authed_client, current["id"], tid)

    body = (await authed_client.post(f"{API}/sprints/{current['id']}/close")).json()

    assert body["next"]["id"] == planned["id"]
    ticket = (await authed_client.get(f"{API}/tickets/{tid}")).json()
    assert ticket["sprint_id"] == planned["id"]


async def test_reopened_ticket_from_a_closed_sprint_returns_to_backlog(
    authed_client: AsyncClient,
) -> None:
    sprint = await _sprint(authed_client)
    tid = await _ticket(authed_client, "Again")
    await _add(authed_client, sprint["id"], tid)
    await authed_client.post(f"{API}/sprints/{sprint['id']}/start")
    await _status(authed_client, tid, "Doing", "Done")
    await authed_client.post(f"{API}/sprints/{sprint['id']}/close")

    await _status(authed_client, tid, "Open")

    assert await _backlog_titles(authed_client) == ["Again"]


async def test_overview_forecasts_from_closed_sprint_history(authed_client: AsyncClient) -> None:
    start = MONDAY
    for hours in (240, 480, 480):
        sprint = (await authed_client.get(f"{API}/sprints/overview")).json()["planned"]
        if sprint is None:
            sprint = await _sprint(authed_client, start)
        tid = await _ticket(authed_client, f"{hours} min", estimate_minutes=hours)
        await _add(authed_client, sprint["id"], tid)
        await authed_client.post(f"{API}/sprints/{sprint['id']}/start")
        await _status(authed_client, tid, "Doing", "Done")
        await authed_client.post(f"{API}/sprints/{sprint['id']}/close")
        start += timedelta(weeks=1)

    overview = (await authed_client.get(f"{API}/sprints/overview")).json()

    assert overview["active"] is None
    assert overview["planned"]["number"] == 4
    assert overview["sprint_length_weeks"] == 1
    assert [s["done_hours"] for s in overview["history"]] == [4, 8, 8]
    forecast = overview["forecast"]
    assert forecast["basis"] == "history"
    assert forecast["velocity_hours"] == 8
    assert (forecast["low_hours"], forecast["high_hours"]) == (4, 8)

    adjusted = await authed_client.patch(
        f"{API}/sprints/{overview['planned']['id']}",
        json={"capacity_adjustment_minutes": -90, "capacity_adjustment_note": "Offsite"},
    )
    assert adjusted.json()["capacity_adjustment_hours"] == -1.5
    after = (await authed_client.get(f"{API}/sprints/overview")).json()["forecast"]
    assert after["forecast_hours"] == 6.5


async def test_stats_for_a_sprint_plan_its_tickets(authed_client: AsyncClient) -> None:
    sprint = await _sprint(authed_client)
    tid = await _ticket(authed_client, "In sprint", estimate_minutes=120)
    await _ticket(authed_client, "Elsewhere", estimate_minutes=480)
    await _add(authed_client, sprint["id"], tid)

    params = {"start": sprint["start_at"], "end": sprint["end_at"], "sprint_id": sprint["id"]}
    stats = (await authed_client.get(f"{API}/tickets/stats", params=params)).json()

    assert stats["plan"]["planned_count"] == 1
    assert stats["plan"]["planned_hours"] == 2


async def test_ticket_list_filters_by_sprint(authed_client: AsyncClient) -> None:
    sprint = await _sprint(authed_client)
    inside = await _ticket(authed_client, "In sprint")
    await _ticket(authed_client, "In backlog")
    await _add(authed_client, sprint["id"], inside)

    body = (await authed_client.get(f"{API}/tickets", params={"sprint_id": sprint["id"]})).json()
    assert [t["title"] for t in body["items"]] == ["In sprint"]
    assert body["total"] == 1

    due = await authed_client.get(
        f"{API}/tickets", params={"sprint_id": sprint["id"], "sort": "due"}
    )
    assert [t["title"] for t in due.json()["items"]] == ["In sprint"]


async def test_sprints_are_private(client: AsyncClient) -> None:
    alice, bob = _fresh(client), _fresh(client)
    for c, name in ((alice, "alice_spr"), (bob, "bob_spr")):
        resp = await c.post(f"{API}/users", json={"username": name, "password": "hunter22hunter"})
        assert resp.status_code == 201
    sprint = await _sprint(alice)
    bob_ticket = await _ticket(bob, "bob's")

    assert (await bob.get(f"{API}/sprints/{sprint['id']}")).status_code == 404
    assert (await bob.post(f"{API}/sprints/{sprint['id']}/start")).status_code == 404
    assert (await bob.put(f"{API}/sprints/{sprint['id']}/tickets/{bob_ticket}")).status_code == 404
    assert (
        await alice.put(f"{API}/sprints/{sprint['id']}/tickets/{bob_ticket}")
    ).status_code == 404
    stats = await bob.get(
        f"{API}/tickets/stats",
        params={"start": sprint["start_at"], "end": sprint["end_at"], "sprint_id": sprint["id"]},
    )
    assert stats.status_code == 404
    listed = await bob.get(f"{API}/tickets", params={"sprint_id": sprint["id"]})
    assert listed.json()["items"] == []
    assert (await bob.get(f"{API}/sprints/overview")).json()["planned"] is None
