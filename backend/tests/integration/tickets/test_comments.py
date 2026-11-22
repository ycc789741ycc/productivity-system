"""Ticket comments: /api/v1/tickets/{id}/comments (ADR 0010)."""

from httpx import ASGITransport, AsyncClient

API = "/api/v1"


async def _create_ticket(client: AsyncClient, **body: object) -> str:
    r = await client.post(f"{API}/tickets", json={"title": "t", **body})
    assert r.status_code == 201
    ticket_id: str = r.json()["id"]
    return ticket_id


async def _comment(client: AsyncClient, ticket_id: str, body: str) -> dict[str, str]:
    r = await client.post(f"{API}/tickets/{ticket_id}/comments", json={"body": body})
    assert r.status_code == 201, r.text
    created: dict[str, str] = r.json()
    return created


async def _comments(client: AsyncClient, ticket_id: str) -> list[dict[str, str]]:
    r = await client.get(f"{API}/tickets/{ticket_id}/comments")
    assert r.status_code == 200
    items: list[dict[str, str]] = r.json()["items"]
    return items


async def test_comments_are_listed_newest_first_and_counted(authed_client: AsyncClient) -> None:
    tid = await _create_ticket(authed_client)
    await _comment(authed_client, tid, "first")
    await _comment(authed_client, tid, "  second\n\nwith a gap  \n")

    items = await _comments(authed_client, tid)
    assert [c["body"] for c in items] == ["second\n\nwith a gap", "first"]
    assert all(c["ticket_id"] == tid for c in items)

    detail = (await authed_client.get(f"{API}/tickets/{tid}")).json()
    assert detail["comment_count"] == 2
    listed = (await authed_client.get(f"{API}/tickets")).json()["items"]
    assert [t["comment_count"] for t in listed] == [2]


async def test_blank_and_oversized_comments_are_rejected(authed_client: AsyncClient) -> None:
    tid = await _create_ticket(authed_client)
    for body in ["", "   \n ", "x" * 10_001]:
        r = await authed_client.post(f"{API}/tickets/{tid}/comments", json={"body": body})
        assert r.status_code == 422
    assert await _comments(authed_client, tid) == []


async def test_editing_a_comment_moves_updated_at(authed_client: AsyncClient) -> None:
    tid = await _create_ticket(authed_client)
    created = await _comment(authed_client, tid, "draft")
    assert created["updated_at"] == created["created_at"]

    r = await authed_client.patch(
        f"{API}/tickets/{tid}/comments/{created['id']}", json={"body": "final"}
    )
    assert r.status_code == 200
    edited = r.json()
    assert edited["body"] == "final"
    assert edited["updated_at"] > edited["created_at"]


async def test_deleting_a_comment_removes_it(authed_client: AsyncClient) -> None:
    tid = await _create_ticket(authed_client)
    keep = await _comment(authed_client, tid, "keep")
    drop = await _comment(authed_client, tid, "drop")

    r = await authed_client.delete(f"{API}/tickets/{tid}/comments/{drop['id']}")
    assert r.status_code == 204
    assert [c["id"] for c in await _comments(authed_client, tid)] == [keep["id"]]
    again = await authed_client.delete(f"{API}/tickets/{tid}/comments/{drop['id']}")
    assert again.status_code == 404


async def test_a_comment_is_reachable_only_through_its_own_ticket(
    authed_client: AsyncClient,
) -> None:
    a = await _create_ticket(authed_client, title="a")
    b = await _create_ticket(authed_client, title="b")
    comment = await _comment(authed_client, a, "on a")
    r = await authed_client.patch(f"{API}/tickets/{b}/comments/{comment['id']}", json={"body": "x"})
    assert r.status_code == 404


async def test_comments_are_private_to_the_owner(
    authed_client: AsyncClient, client: AsyncClient
) -> None:
    tid = await _create_ticket(authed_client)
    comment = await _comment(authed_client, tid, "secret")
    await client.post(
        f"{API}/users", json={"username": "snoop_comments", "password": "password123"}
    )

    assert (await client.get(f"{API}/tickets/{tid}/comments")).status_code == 404
    assert (
        await client.post(f"{API}/tickets/{tid}/comments", json={"body": "x"})
    ).status_code == 404
    assert (
        await client.patch(f"{API}/tickets/{tid}/comments/{comment['id']}", json={"body": "x"})
    ).status_code == 404
    assert (await client.delete(f"{API}/tickets/{tid}/comments/{comment['id']}")).status_code == 404


async def test_comments_are_deleted_with_their_ticket(authed_client: AsyncClient) -> None:
    tid = await _create_ticket(authed_client)
    await _comment(authed_client, tid, "gone soon")
    assert (await authed_client.delete(f"{API}/tickets/{tid}")).status_code == 204
    assert (await authed_client.get(f"{API}/tickets/{tid}/comments")).status_code == 404


async def test_an_api_token_cannot_reach_comments(authed_client: AsyncClient) -> None:
    tid = await _create_ticket(authed_client)
    comment = await _comment(authed_client, tid, "app only")
    token = await authed_client.post(
        f"{API}/api-tokens",
        json={"name": "ChatGPT", "scopes": ["tickets:read", "tickets:write"]},
    )
    assert token.status_code == 201
    headers = {"Authorization": f"Bearer {token.json()['token']}"}
    transport = authed_client._transport
    assert isinstance(transport, ASGITransport)
    async with AsyncClient(transport=transport, base_url=str(authed_client.base_url)) as bot:
        responses = [
            await bot.get(f"{API}/tickets/{tid}/comments", headers=headers),
            await bot.post(f"{API}/tickets/{tid}/comments", json={"body": "x"}, headers=headers),
            await bot.patch(
                f"{API}/tickets/{tid}/comments/{comment['id']}",
                json={"body": "x"},
                headers=headers,
            ),
            await bot.delete(f"{API}/tickets/{tid}/comments/{comment['id']}", headers=headers),
        ]
    assert [r.status_code for r in responses] == [401] * len(responses)
