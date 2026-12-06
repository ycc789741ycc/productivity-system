"""Personal API tokens: management, scope enforcement, and the boundary that
keeps a token away from every route that did not opt in (ADR 0003)."""

from typing import Any

from httpx import ASGITransport, AsyncClient

API = "/api/v1"
ALL_FLASHCARD_SCOPES = ["flashcards:create", "flashcards:tags:read"]


def _fresh(client: AsyncClient) -> AsyncClient:
    """A client on the same app with an empty cookie jar."""
    transport = client._transport
    assert isinstance(transport, ASGITransport)
    return AsyncClient(transport=transport, base_url=str(client.base_url))


async def _create_token(client: AsyncClient, scopes: list[str] | None = None) -> dict[str, Any]:
    resp = await client.post(
        f"{API}/api-tokens",
        json={"name": "ChatGPT", "scopes": scopes or ALL_FLASHCARD_SCOPES},
    )
    assert resp.status_code == 201, resp.text
    body: dict[str, Any] = resp.json()
    return body


def _bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def test_create_returns_secret_once_and_list_hides_it(authed_client: AsyncClient) -> None:
    created = await _create_token(authed_client)
    assert created["token"].startswith("pst_")
    assert created["token"].startswith(created["token_prefix"])
    assert created["scopes"] == ALL_FLASHCARD_SCOPES

    listed = await authed_client.get(f"{API}/api-tokens")
    assert listed.status_code == 200
    items = listed.json()["items"]
    assert [i["id"] for i in items] == [created["id"]]
    assert "token" not in items[0]
    assert created["token"] not in listed.text
    assert items[0]["last_used_at"] is None


async def test_token_management_requires_a_session(authed_client: AsyncClient) -> None:
    token = (await _create_token(authed_client))["token"]
    anonymous = _fresh(authed_client)
    assert (await anonymous.get(f"{API}/api-tokens")).status_code == 401
    # A token cannot list, mint or revoke tokens.
    assert (await anonymous.get(f"{API}/api-tokens", headers=_bearer(token))).status_code == 401
    minted = await anonymous.post(
        f"{API}/api-tokens",
        json={"name": "x", "scopes": ALL_FLASHCARD_SCOPES},
        headers=_bearer(token),
    )
    assert minted.status_code == 401


async def test_token_reaches_only_its_two_routes(authed_client: AsyncClient) -> None:
    token = (await _create_token(authed_client))["token"]
    bot = _fresh(authed_client)
    headers = _bearer(token)

    assert (await bot.get(f"{API}/flashcards/tags", headers=headers)).status_code == 200
    created = await bot.post(
        f"{API}/flashcards/batch",
        json={"cards": [{"front": "q", "back": "a"}]},
        headers={**headers, "Idempotency-Key": "boundary-0001"},
    )
    assert created.status_code == 201
    card_id = created.json()["items"][0]["id"]

    refused = [
        await bot.get(f"{API}/flashcards", headers=headers),
        await bot.get(f"{API}/flashcards/{card_id}", headers=headers),
        await bot.post(f"{API}/flashcards", json={"front": "q", "back": "a"}, headers=headers),
        await bot.patch(f"{API}/flashcards/{card_id}", json={"back": "b"}, headers=headers),
        await bot.delete(f"{API}/flashcards/{card_id}", headers=headers),
        await bot.get(f"{API}/user/settings", headers=headers),
        await bot.get(f"{API}/sessions/current", headers=headers),
    ]
    assert [r.status_code for r in refused] == [401] * len(refused)
    # Ticket routes do accept tokens, but only ones holding a ticket scope.
    assert (await bot.get(f"{API}/tickets", headers=headers)).status_code == 403
    # The card is untouched.
    still_there = await authed_client.get(f"{API}/flashcards/{card_id}")
    assert still_there.json()["back"] == "a"


async def test_missing_scope_is_403(authed_client: AsyncClient) -> None:
    token = (await _create_token(authed_client, ["flashcards:tags:read"]))["token"]
    bot = _fresh(authed_client)
    resp = await bot.post(
        f"{API}/flashcards/batch",
        json={"cards": [{"front": "q", "back": "a"}]},
        headers={**_bearer(token), "Idempotency-Key": "scope-check-01"},
    )
    assert resp.status_code == 403
    assert "flashcards:create" in resp.json()["detail"]
    assert (await bot.get(f"{API}/flashcards/tags", headers=_bearer(token))).status_code == 200


async def test_unknown_malformed_and_revoked_tokens_are_401(authed_client: AsyncClient) -> None:
    created = await _create_token(authed_client)
    bot = _fresh(authed_client)
    url = f"{API}/flashcards/tags"

    assert (await bot.get(url, headers=_bearer("pst_not-a-real-token"))).status_code == 401
    assert (await bot.get(url, headers=_bearer("something-else"))).status_code == 401
    assert (await bot.get(url, headers={"Authorization": "Basic abc"})).status_code == 401
    assert (await bot.get(url)).status_code == 401

    assert (await bot.get(url, headers=_bearer(created["token"]))).status_code == 200
    revoked = await authed_client.delete(f"{API}/api-tokens/{created['id']}")
    assert revoked.status_code == 204
    after = await bot.get(url, headers=_bearer(created["token"]))
    assert after.status_code == 401
    assert after.headers["www-authenticate"] == "Bearer"


async def test_use_stamps_last_used_at(authed_client: AsyncClient) -> None:
    created = await _create_token(authed_client)
    await _fresh(authed_client).get(f"{API}/flashcards/tags", headers=_bearer(created["token"]))
    items = (await authed_client.get(f"{API}/api-tokens")).json()["items"]
    assert items[0]["last_used_at"] is not None


async def test_cookie_session_still_works_on_scoped_routes(authed_client: AsyncClient) -> None:
    assert (await authed_client.get(f"{API}/flashcards/tags")).status_code == 200


async def test_tokens_are_isolated_between_users(client: AsyncClient) -> None:
    alice, bob = _fresh(client), _fresh(client)
    for c, name in ((alice, "alice_tok"), (bob, "bob_tok")):
        r = await c.post(f"{API}/users", json={"username": name, "password": "hunter22hunter"})
        assert r.status_code == 201

    alice_token = await _create_token(alice)
    # Bob neither sees nor revokes Alice's token.
    assert (await bob.get(f"{API}/api-tokens")).json()["items"] == []
    assert (await bob.delete(f"{API}/api-tokens/{alice_token['id']}")).status_code == 404

    # Alice's token writes Alice's cards, never Bob's.
    await _fresh(client).post(
        f"{API}/flashcards/batch",
        json={"cards": [{"front": "alice q", "back": "a", "tags": ["alice"]}]},
        headers={**_bearer(alice_token["token"]), "Idempotency-Key": "isolation-01"},
    )
    assert (await bob.get(f"{API}/flashcards")).json()["items"] == []
    assert (await bob.get(f"{API}/flashcards/tags")).json()["tags"] == []
    alice_cards = (await alice.get(f"{API}/flashcards")).json()["items"]
    assert [c["front"] for c in alice_cards] == ["alice q"]


async def test_token_limit(authed_client: AsyncClient) -> None:
    for _ in range(20):
        await _create_token(authed_client)
    resp = await authed_client.post(
        f"{API}/api-tokens", json={"name": "one more", "scopes": ALL_FLASHCARD_SCOPES}
    )
    assert resp.status_code == 409
