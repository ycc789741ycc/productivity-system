"""Ticket history: GET /api/v1/tickets/{id}/events."""

from httpx import AsyncClient

API = "/api/v1"


async def _create(client: AsyncClient, **body: object) -> str:
    r = await client.post(f"{API}/tickets", json={"title": "t", **body})
    assert r.status_code == 201
    ticket_id: str = r.json()["id"]
    return ticket_id


async def _events(client: AsyncClient, tid: str) -> list[dict[str, object]]:
    r = await client.get(f"{API}/tickets/{tid}/events")
    assert r.status_code == 200
    items: list[dict[str, object]] = r.json()["items"]
    return items


async def test_create_records_a_created_event(authed_client: AsyncClient) -> None:
    parent = await _create(authed_client, title="parent")
    child = await _create(authed_client, parent_id=parent)

    [event] = await _events(authed_client, child)
    assert event["kind"] == "created"
    assert event["to_status"] == "Open"
    assert event["changes"] == {"parent_id": {"from": None, "to": parent}}


async def test_status_changes_and_edits_are_listed_newest_first(
    authed_client: AsyncClient,
) -> None:
    tid = await _create(authed_client)
    await authed_client.put(f"{API}/tickets/{tid}/status", json={"status": "Doing"})
    await authed_client.patch(f"{API}/tickets/{tid}", json={"priority": "High", "title": "renamed"})
    # A PATCH that changes nothing records nothing.
    await authed_client.patch(f"{API}/tickets/{tid}", json={"priority": "High"})

    events = await _events(authed_client, tid)
    assert [e["kind"] for e in events] == ["updated", "status_changed", "created"]
    assert events[0]["changes"] == {
        "title": {"from": None, "to": None},
        "priority": {"from": "Medium", "to": "High"},
    }
    assert (events[1]["from_status"], events[1]["to_status"]) == ("Open", "Doing")


async def test_unarchiving_a_resolved_ticket_records_the_reopen(
    authed_client: AsyncClient,
) -> None:
    tid = await _create(authed_client)
    await authed_client.put(f"{API}/tickets/{tid}/status", json={"status": "Failed"})
    await authed_client.put(f"{API}/tickets/{tid}/archive", json={"archived": True})
    await authed_client.put(f"{API}/tickets/{tid}/archive", json={"archived": False})

    kinds = [(e["kind"], e["to_status"]) for e in await _events(authed_client, tid)]
    assert kinds[:3] == [
        ("status_changed", "Open"),
        ("unarchived", None),
        ("archived", None),
    ]


async def test_history_is_private_to_the_owner(
    authed_client: AsyncClient, client: AsyncClient
) -> None:
    tid = await _create(authed_client)
    await client.post(f"{API}/users", json={"username": "snoop_events", "password": "password123"})
    r = await client.get(f"{API}/tickets/{tid}/events")
    assert r.status_code == 404


async def test_history_is_deleted_with_its_ticket(authed_client: AsyncClient) -> None:
    tid = await _create(authed_client)
    assert (await authed_client.delete(f"{API}/tickets/{tid}")).status_code == 204
    r = await authed_client.get(f"{API}/tickets/{tid}/events")
    assert r.status_code == 404
