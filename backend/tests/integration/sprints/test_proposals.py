"""ChatGPT's sprint plan proposals: stored as suggestions, applied by the user."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from httpx import ASGITransport, AsyncClient

API = "/api/v1"
MONDAY = datetime(2026, 11, 23, tzinfo=UTC)


def _fresh(client: AsyncClient) -> AsyncClient:
    transport = client._transport
    assert isinstance(transport, ASGITransport)
    return AsyncClient(transport=transport, base_url=str(client.base_url))


async def _ticket(client: AsyncClient, title: str, **body: Any) -> str:
    resp = await client.post(f"{API}/tickets", json={"title": title, **body})
    assert resp.status_code == 201, resp.text
    return str(resp.json()["id"])


async def _token(client: AsyncClient, scopes: list[str]) -> dict[str, str]:
    resp = await client.post(f"{API}/api-tokens", json={"name": "ChatGPT", "scopes": scopes})
    assert resp.status_code == 201, resp.text
    return {"Authorization": f"Bearer {resp.json()['token']}"}


async def _setup(client: AsyncClient) -> tuple[str, dict[str, str]]:
    sprint = await client.post(f"{API}/sprints", json={"start_at": MONDAY.isoformat()})
    assert sprint.status_code == 201
    ids = {
        "tax": await _ticket(client, "Tax", estimate_minutes=240),
        "adr": await _ticket(client, "ADR", estimate_minutes=120),
        "api": await _ticket(client, "API", estimate_minutes=480),
    }
    return str(sprint.json()["id"]), ids


def _proposal(ids: dict[str, str]) -> dict[str, Any]:
    return {
        "summary": "Heavy Tuesday",
        "capacity_adjustment_minutes": -90,
        "capacity_adjustment_note": "3 h more meetings than usual",
        "entries": [
            {
                "new_ticket": {"title": "Reply to landlord", "estimate_minutes": 60},
                "is_in_sprint": True,
                "reasons": ["From Gmail", "Due Wed"],
            },
            {"ticket_id": ids["tax"], "is_in_sprint": True, "reasons": ["Due Dec 15"]},
            {"ticket_id": ids["adr"], "is_in_sprint": True},
            {"ticket_id": ids["api"], "is_in_sprint": False, "reasons": ["Doesn't fit"]},
        ],
    }


async def test_token_can_propose_but_not_apply(authed_client: AsyncClient) -> None:
    sprint_id, ids = await _setup(authed_client)
    headers = await _token(authed_client, ["tickets:read", "tickets:write"])
    bot = _fresh(authed_client)

    overview = await bot.get(f"{API}/sprints/overview", headers=headers)
    assert overview.status_code == 200
    assert (await bot.get(f"{API}/backlog", headers=headers)).status_code == 200

    created = await bot.post(
        f"{API}/sprints/{sprint_id}/proposals", json=_proposal(ids), headers=headers
    )
    assert created.status_code == 201, created.text
    proposal = created.json()
    assert proposal["status"] == "Pending"
    assert proposal["capacity_adjustment_hours"] == -1.5
    assert proposal["entries"][1]["ticket"]["title"] == "Tax"

    # Proposing changed nothing.
    sprint_tickets = (await authed_client.get(f"{API}/sprints/{sprint_id}/tickets")).json()
    assert sprint_tickets["items"] == []

    cookie_only = [
        await bot.post(
            f"{API}/sprint-proposals/{proposal['id']}/apply",
            json={"accepted_entries": [0]},
            headers=headers,
        ),
        await bot.post(f"{API}/sprint-proposals/{proposal['id']}/dismiss", headers=headers),
        await bot.post(f"{API}/sprints/{sprint_id}/start", headers=headers),
        await bot.put(f"{API}/sprints/{sprint_id}/tickets/{ids['tax']}", headers=headers),
        await bot.put(f"{API}/backlog/order", json={"ticket_ids": [ids["api"]]}, headers=headers),
        await bot.patch(
            f"{API}/sprints/{sprint_id}", json={"capacity_adjustment_minutes": 60}, headers=headers
        ),
    ]
    assert all(r.status_code == 401 for r in cookie_only), [r.status_code for r in cookie_only]


async def test_read_only_token_cannot_propose(authed_client: AsyncClient) -> None:
    sprint_id, ids = await _setup(authed_client)
    headers = await _token(authed_client, ["tickets:read"])
    bot = _fresh(authed_client)

    resp = await bot.post(
        f"{API}/sprints/{sprint_id}/proposals", json=_proposal(ids), headers=headers
    )
    assert resp.status_code == 403


async def test_apply_accepted_entries_only(authed_client: AsyncClient) -> None:
    sprint_id, ids = await _setup(authed_client)
    proposal = (
        await authed_client.post(f"{API}/sprints/{sprint_id}/proposals", json=_proposal(ids))
    ).json()
    pending = (await authed_client.get(f"{API}/sprints/{sprint_id}/proposals/pending")).json()
    assert pending["id"] == proposal["id"]

    # Accept the new ticket and the tax filing, and the adjustment; not the ADR.
    resp = await authed_client.post(
        f"{API}/sprint-proposals/{proposal['id']}/apply",
        json={"is_adjustment_accepted": True, "accepted_entries": [0, 1, 3]},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["proposal"]["status"] == "Applied"
    assert len(body["created_ticket_ids"]) == 1
    assert body["skipped_entries"] == []

    in_sprint = (await authed_client.get(f"{API}/sprints/{sprint_id}/tickets")).json()
    assert [t["title"] for t in in_sprint["items"]] == ["Reply to landlord", "Tax"]
    backlog = (await authed_client.get(f"{API}/backlog")).json()
    assert [t["title"] for t in backlog["items"]] == ["API", "ADR"]
    sprint = (await authed_client.get(f"{API}/sprints/{sprint_id}")).json()
    assert sprint["capacity_adjustment_hours"] == -1.5
    assert sprint["capacity_adjustment_note"] == "3 h more meetings than usual"

    again = await authed_client.post(
        f"{API}/sprint-proposals/{proposal['id']}/apply", json={"accepted_entries": []}
    )
    assert again.status_code == 409
    gone = await authed_client.get(f"{API}/sprints/{sprint_id}/proposals/pending")
    assert gone.json() is None


async def test_adjustment_not_accepted_leaves_capacity_alone(authed_client: AsyncClient) -> None:
    sprint_id, ids = await _setup(authed_client)
    proposal = (
        await authed_client.post(f"{API}/sprints/{sprint_id}/proposals", json=_proposal(ids))
    ).json()

    await authed_client.post(
        f"{API}/sprint-proposals/{proposal['id']}/apply", json={"accepted_entries": [1]}
    )

    sprint = (await authed_client.get(f"{API}/sprints/{sprint_id}")).json()
    assert sprint["capacity_adjustment_hours"] is None


async def test_newer_proposal_replaces_pending_and_dismiss(authed_client: AsyncClient) -> None:
    sprint_id, ids = await _setup(authed_client)
    first = (
        await authed_client.post(f"{API}/sprints/{sprint_id}/proposals", json=_proposal(ids))
    ).json()
    second = (
        await authed_client.post(f"{API}/sprints/{sprint_id}/proposals", json=_proposal(ids))
    ).json()

    stale = await authed_client.post(
        f"{API}/sprint-proposals/{first['id']}/apply", json={"accepted_entries": [1]}
    )
    assert stale.status_code == 409
    dismissed = await authed_client.post(f"{API}/sprint-proposals/{second['id']}/dismiss")
    assert dismissed.json()["status"] == "Dismissed"


async def test_proposal_rejects_tickets_that_are_not_open(authed_client: AsyncClient) -> None:
    sprint_id, ids = await _setup(authed_client)
    await authed_client.put(f"{API}/tickets/{ids['tax']}/status", json={"status": "Failed"})

    resp = await authed_client.post(f"{API}/sprints/{sprint_id}/proposals", json=_proposal(ids))

    assert resp.status_code == 422
    assert ids["tax"] in resp.json()["detail"]


async def test_resolved_ticket_is_skipped_on_apply(authed_client: AsyncClient) -> None:
    sprint_id, ids = await _setup(authed_client)
    proposal = (
        await authed_client.post(f"{API}/sprints/{sprint_id}/proposals", json=_proposal(ids))
    ).json()
    await authed_client.put(f"{API}/tickets/{ids['adr']}/status", json={"status": "Failed"})

    body = (
        await authed_client.post(
            f"{API}/sprint-proposals/{proposal['id']}/apply", json={"accepted_entries": [1, 2]}
        )
    ).json()

    assert body["skipped_entries"] == [2]
    out_of_range = await authed_client.post(
        f"{API}/sprint-proposals/{proposal['id']}/apply", json={"accepted_entries": [9]}
    )
    assert out_of_range.status_code == 409


async def test_other_users_cannot_see_or_apply(client: AsyncClient) -> None:
    alice, bob = _fresh(client), _fresh(client)
    for c, name in ((alice, "alice_prop"), (bob, "bob_prop")):
        resp = await c.post(f"{API}/users", json={"username": name, "password": "hunter22hunter"})
        assert resp.status_code == 201
    sprint_id, ids = await _setup(alice)
    proposal = (
        await alice.post(f"{API}/sprints/{sprint_id}/proposals", json=_proposal(ids))
    ).json()

    assert (await bob.get(f"{API}/sprints/{sprint_id}/proposals/pending")).status_code == 404
    apply = await bob.post(f"{API}/sprint-proposals/{proposal['id']}/apply", json={})
    assert apply.status_code == 404
    bob_sprint = await bob.post(f"{API}/sprints", json={"start_at": MONDAY.isoformat()})
    stolen = await bob.post(
        f"{API}/sprints/{bob_sprint.json()['id']}/proposals", json=_proposal(ids)
    )
    assert stolen.status_code == 422
