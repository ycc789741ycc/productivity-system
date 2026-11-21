"""Flashcard list filters (?tag=, ?q=) and the total count."""

from httpx import AsyncClient

API = "/api/v1"


async def _card(client: AsyncClient, front: str, back: str, tags: list[str]) -> None:
    r = await client.post(f"{API}/flashcards", json={"front": front, "back": back, "tags": tags})
    assert r.status_code == 201


async def test_tag_filter_and_total(authed_client: AsyncClient) -> None:
    await _card(authed_client, "VACUUM?", "reclaims space", ["postgres"])
    await _card(authed_client, "useMemo?", "caches a value", ["react"])
    await _card(authed_client, "JSONB?", "binary json", ["postgres", "json"])

    r = await authed_client.get(f"{API}/flashcards", params={"tag": "postgres"})
    body = r.json()
    assert sorted(c["front"] for c in body["items"]) == ["JSONB?", "VACUUM?"]
    assert body["total"] == 2

    everything = await authed_client.get(f"{API}/flashcards")
    assert everything.json()["total"] == 3


async def test_search_matches_the_front_only(authed_client: AsyncClient) -> None:
    await _card(authed_client, "What does VACUUM do?", "reclaims space", ["postgres"])
    await _card(authed_client, "Isolation level?", "read committed, not vacuum", ["postgres"])

    r = await authed_client.get(f"{API}/flashcards", params={"q": "vacuum"})
    assert [c["front"] for c in r.json()["items"]] == ["What does VACUUM do?"]
