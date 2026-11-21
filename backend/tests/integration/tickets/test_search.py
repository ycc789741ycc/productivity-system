"""Ticket list search (?q=) and the total count."""

from httpx import AsyncClient

API = "/api/v1"


async def test_search_matches_title_or_description_case_insensitively(
    authed_client: AsyncClient,
) -> None:
    await authed_client.post(f"{API}/tickets", json={"title": "Renew Passport"})
    await authed_client.post(
        f"{API}/tickets", json={"title": "Errand", "description": "bring the passport photo"}
    )
    await authed_client.post(f"{API}/tickets", json={"title": "Unrelated"})

    r = await authed_client.get(f"{API}/tickets", params={"q": "PASSPORT"})
    assert r.status_code == 200
    body = r.json()
    assert sorted(t["title"] for t in body["items"]) == ["Errand", "Renew Passport"]
    assert body["total"] == 2


async def test_search_treats_wildcards_literally(authed_client: AsyncClient) -> None:
    await authed_client.post(f"{API}/tickets", json={"title": "Hit 100% coverage"})
    await authed_client.post(f"{API}/tickets", json={"title": "Hit 1000 users"})

    r = await authed_client.get(f"{API}/tickets", params={"q": "100%"})
    assert [t["title"] for t in r.json()["items"]] == ["Hit 100% coverage"]


async def test_total_counts_every_match_beyond_the_page(authed_client: AsyncClient) -> None:
    for i in range(3):
        await authed_client.post(f"{API}/tickets", json={"title": f"t{i}"})

    r = await authed_client.get(f"{API}/tickets", params={"limit": 2})
    body = r.json()
    assert len(body["items"]) == 2
    assert body["total"] == 3
    assert body["next_cursor"] is not None
