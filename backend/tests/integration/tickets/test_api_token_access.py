"""Which ticket routes a personal API token reaches (ADR 0007).

tickets:read opens the read routes, tickets:write the create, edit, status
and archive routes. Delete is never reachable with a token.
"""

from httpx import ASGITransport, AsyncClient

API = "/api/v1"
READ = "tickets:read"
WRITE = "tickets:write"


def _fresh(client: AsyncClient) -> AsyncClient:
    """A client on the same app with an empty cookie jar."""
    transport = client._transport
    assert isinstance(transport, ASGITransport)
    return AsyncClient(transport=transport, base_url=str(client.base_url))


async def _create_token(client: AsyncClient, scopes: list[str]) -> dict[str, str]:
    resp = await client.post(f"{API}/api-tokens", json={"name": "ChatGPT", "scopes": scopes})
    assert resp.status_code == 201, resp.text
    body: dict[str, str] = resp.json()
    return {"Authorization": f"Bearer {body['token']}"}


STATS_QUERY = {"start": "2026-11-01T00:00:00+00:00", "end": "2026-11-08T00:00:00+00:00"}


async def test_read_scope_opens_only_the_read_routes(authed_client: AsyncClient) -> None:
    ticket = (await authed_client.post(f"{API}/tickets", json={"title": "mine"})).json()
    headers = await _create_token(authed_client, [READ])
    bot = _fresh(authed_client)

    listed = await bot.get(f"{API}/tickets", headers=headers)
    assert listed.status_code == 200
    assert [t["id"] for t in listed.json()["items"]] == [ticket["id"]]
    assert (await bot.get(f"{API}/tickets/{ticket['id']}", headers=headers)).status_code == 200
    events = await bot.get(f"{API}/tickets/{ticket['id']}/events", headers=headers)
    assert events.status_code == 200
    stats = await bot.get(f"{API}/tickets/stats", params=STATS_QUERY, headers=headers)
    assert stats.status_code == 200

    writes = [
        await bot.post(f"{API}/tickets", json={"title": "x"}, headers=headers),
        await bot.patch(f"{API}/tickets/{ticket['id']}", json={"title": "y"}, headers=headers),
        await bot.put(
            f"{API}/tickets/{ticket['id']}/status", json={"status": "Doing"}, headers=headers
        ),
        await bot.put(
            f"{API}/tickets/{ticket['id']}/archive", json={"archived": True}, headers=headers
        ),
    ]
    assert [r.status_code for r in writes] == [403] * len(writes)
    assert all(WRITE in r.json()["detail"] for r in writes)

    unchanged = (await authed_client.get(f"{API}/tickets/{ticket['id']}")).json()
    assert unchanged["title"] == "mine"
    assert unchanged["status"] == "Open"
    assert unchanged["archived_at"] is None


async def test_write_scope_opens_create_edit_status_and_archive(
    authed_client: AsyncClient,
) -> None:
    headers = await _create_token(authed_client, [WRITE])
    bot = _fresh(authed_client)

    created = await bot.post(
        f"{API}/tickets", json={"title": "from chatgpt", "priority": "High"}, headers=headers
    )
    assert created.status_code == 201
    ticket_id = created.json()["id"]

    edited = await bot.patch(
        f"{API}/tickets/{ticket_id}", json={"estimate_minutes": 60}, headers=headers
    )
    assert edited.status_code == 200
    assert edited.json()["estimate_minutes"] == 60
    moved = await bot.put(
        f"{API}/tickets/{ticket_id}/status", json={"status": "Doing"}, headers=headers
    )
    assert moved.status_code == 200
    assert moved.json()["status"] == "Doing"
    archived = await bot.put(
        f"{API}/tickets/{ticket_id}/archive", json={"archived": True}, headers=headers
    )
    assert archived.status_code == 200
    assert archived.json()["archived_at"] is not None

    # Write does not imply read.
    assert (await bot.get(f"{API}/tickets/{ticket_id}", headers=headers)).status_code == 403

    # The ticket belongs to the token's owner.
    seen = await authed_client.get(f"{API}/tickets/{ticket_id}")
    assert seen.status_code == 200
    assert seen.json()["title"] == "from chatgpt"


async def test_a_token_can_never_delete(authed_client: AsyncClient) -> None:
    ticket = (await authed_client.post(f"{API}/tickets", json={"title": "keep"})).json()
    headers = await _create_token(authed_client, [READ, WRITE])
    bot = _fresh(authed_client)

    resp = await bot.delete(f"{API}/tickets/{ticket['id']}", headers=headers)
    assert resp.status_code == 401
    assert (await authed_client.get(f"{API}/tickets/{ticket['id']}")).status_code == 200


async def test_a_token_sees_only_its_owners_tickets(authed_client: AsyncClient) -> None:
    other = _fresh(authed_client)
    registered = await other.post(
        f"{API}/users", json={"username": "other_owner", "password": "hunter22hunter"}
    )
    assert registered.status_code == 201
    foreign = (await other.post(f"{API}/tickets", json={"title": "not yours"})).json()

    headers = await _create_token(authed_client, [READ, WRITE])
    bot = _fresh(authed_client)

    listed = await bot.get(f"{API}/tickets", headers=headers)
    assert listed.json()["items"] == []
    responses = [
        await bot.get(f"{API}/tickets/{foreign['id']}", headers=headers),
        await bot.get(f"{API}/tickets/{foreign['id']}/events", headers=headers),
        await bot.patch(f"{API}/tickets/{foreign['id']}", json={"title": "x"}, headers=headers),
        await bot.put(
            f"{API}/tickets/{foreign['id']}/status", json={"status": "Doing"}, headers=headers
        ),
        await bot.put(
            f"{API}/tickets/{foreign['id']}/archive", json={"archived": True}, headers=headers
        ),
    ]
    assert [r.status_code for r in responses] == [404] * len(responses)
    # A token cannot attach a ticket under someone else's parent either.
    adopted = await bot.post(
        f"{API}/tickets", json={"title": "child", "parent_id": foreign["id"]}, headers=headers
    )
    assert adopted.status_code == 422
