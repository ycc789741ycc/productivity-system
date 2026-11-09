"""POST /flashcards/batch: all-or-nothing creation and idempotent retries."""

import asyncio

from httpx import AsyncClient

API = "/api/v1"
URL = f"{API}/flashcards/batch"


def _key(value: str) -> dict[str, str]:
    return {"Idempotency-Key": value}


async def _count(client: AsyncClient) -> int:
    return len((await client.get(f"{API}/flashcards", params={"archived": "all"})).json()["items"])


async def test_creates_every_card_in_order(authed_client: AsyncClient) -> None:
    cards = [
        {"front": "Capital of France?", "back": "Paris", "tags": ["Geography"]},
        {"front": "2 + 2", "back": "4", "max_iterations": 3},
    ]
    resp = await authed_client.post(URL, json={"cards": cards}, headers=_key("create-order-1"))
    assert resp.status_code == 201
    body = resp.json()
    assert body["is_replay"] is False
    assert [c["front"] for c in body["items"]] == ["Capital of France?", "2 + 2"]
    assert body["items"][0]["tags"] == ["geography"]
    assert body["items"][1]["max_iterations"] == 3
    assert body["items"][0]["next_review_at"] is not None
    assert (await authed_client.get(f"{API}/flashcards/tags")).json()["tags"] == ["geography"]


async def test_one_invalid_card_creates_nothing(authed_client: AsyncClient) -> None:
    cards = [{"front": "ok", "back": "ok"}, {"front": "", "back": "bad"}]
    resp = await authed_client.post(URL, json={"cards": cards}, headers=_key("invalid-batch-1"))
    assert resp.status_code == 422
    assert resp.json()["detail"][0]["loc"][:3] == ["body", "cards", 1]
    assert await _count(authed_client) == 0


async def test_rejects_more_than_fifty(authed_client: AsyncClient) -> None:
    cards = [{"front": f"q{i}", "back": "a"} for i in range(51)]
    resp = await authed_client.post(URL, json={"cards": cards}, headers=_key("too-many-cards"))
    assert resp.status_code == 422
    assert await _count(authed_client) == 0


async def test_requires_a_valid_idempotency_key(authed_client: AsyncClient) -> None:
    body = {"cards": [{"front": "q", "back": "a"}]}
    assert (await authed_client.post(URL, json=body)).status_code == 422
    assert (await authed_client.post(URL, json=body, headers=_key("short"))).status_code == 422
    assert (
        await authed_client.post(URL, json=body, headers=_key("has space!!"))
    ).status_code == 422
    assert await _count(authed_client) == 0


async def test_retry_replays_without_duplicating(authed_client: AsyncClient) -> None:
    body = {"cards": [{"front": "q1", "back": "a1"}, {"front": "q2", "back": "a2"}]}
    first = await authed_client.post(URL, json=body, headers=_key("retry-key-0001"))
    second = await authed_client.post(URL, json=body, headers=_key("retry-key-0001"))

    assert first.status_code == 201
    assert second.status_code == 200
    assert second.json()["is_replay"] is True
    assert [c["id"] for c in second.json()["items"]] == [c["id"] for c in first.json()["items"]]
    assert await _count(authed_client) == 2


async def test_replay_leaves_out_cards_deleted_since(authed_client: AsyncClient) -> None:
    body = {"cards": [{"front": "q1", "back": "a1"}, {"front": "q2", "back": "a2"}]}
    first = (await authed_client.post(URL, json=body, headers=_key("replay-delete-1"))).json()
    await authed_client.delete(f"{API}/flashcards/{first['items'][0]['id']}")

    replay = await authed_client.post(URL, json=body, headers=_key("replay-delete-1"))
    assert replay.status_code == 200
    assert [c["front"] for c in replay.json()["items"]] == ["q2"]
    assert await _count(authed_client) == 1


async def test_same_key_different_body_is_409(authed_client: AsyncClient) -> None:
    await authed_client.post(
        URL, json={"cards": [{"front": "q", "back": "a"}]}, headers=_key("reused-key-001")
    )
    resp = await authed_client.post(
        URL, json={"cards": [{"front": "q", "back": "different"}]}, headers=_key("reused-key-001")
    )
    assert resp.status_code == 409
    assert await _count(authed_client) == 1


async def test_keys_are_per_user(client: AsyncClient, authed_client: AsyncClient) -> None:
    body = {"cards": [{"front": "q", "back": "a"}]}
    assert (
        await authed_client.post(URL, json=body, headers=_key("shared-key-0001"))
    ).status_code == 201

    from httpx import ASGITransport

    transport = client._transport
    assert isinstance(transport, ASGITransport)
    other = AsyncClient(transport=transport, base_url=str(client.base_url))
    r = await other.post(
        f"{API}/users", json={"username": "other_batch", "password": "hunter22hunter"}
    )
    assert r.status_code == 201
    resp = await other.post(URL, json=body, headers=_key("shared-key-0001"))
    assert resp.status_code == 201
    assert resp.json()["is_replay"] is False


async def test_concurrent_duplicates_create_once(authed_client: AsyncClient) -> None:
    body = {"cards": [{"front": "q", "back": "a"}]}
    results = await asyncio.gather(
        *(authed_client.post(URL, json=body, headers=_key("concurrent-001")) for _ in range(3))
    )
    statuses = sorted(r.status_code for r in results)
    assert statuses.count(201) == 1
    assert set(statuses) <= {200, 201, 409}
    assert await _count(authed_client) == 1
