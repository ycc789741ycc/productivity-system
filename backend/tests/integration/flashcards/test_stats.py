"""Integration tests for GET /api/v1/flashcards/stats."""

from httpx import AsyncClient

API = "/api/v1"


async def test_stats_empty_when_no_reviews(authed_client: AsyncClient) -> None:
    resp = await authed_client.get(f"{API}/flashcards/stats")
    assert resp.status_code == 200
    body = resp.json()
    assert body["tags"] == []
    assert body["window_days"] == 7
    assert body["overall"] == {
        "days": [],
        "total_reviews": 0,
        "got_it_count": 0,
        "forgot_count": 0,
        "streak": 0,
        "completed_count": 0,
    }


async def test_stats_requires_auth(client: AsyncClient) -> None:
    resp = await client.get(f"{API}/flashcards/stats")
    assert resp.status_code == 401


async def test_stats_aggregates_reviews_by_tag(authed_client: AsyncClient) -> None:
    # Create two cards, one tagged "python", one tagged "sql".
    r1 = await authed_client.post(
        f"{API}/flashcards",
        json={"front": "What is a list?", "back": "A sequence.", "tags": ["python"]},
    )
    r2 = await authed_client.post(
        f"{API}/flashcards",
        json={"front": "What is SELECT?", "back": "A query.", "tags": ["sql"]},
    )
    assert r1.status_code == 201
    assert r2.status_code == 201
    id1, id2 = r1.json()["id"], r2.json()["id"]

    # Review card 1: got_it. Review card 2: forgot then got_it.
    await authed_client.post(f"{API}/flashcards/{id1}/review", json={"outcome": "got_it"})
    await authed_client.post(f"{API}/flashcards/{id2}/review", json={"outcome": "forgot"})
    await authed_client.post(f"{API}/flashcards/{id2}/review", json={"outcome": "got_it"})

    resp = await authed_client.get(f"{API}/flashcards/stats")
    assert resp.status_code == 200
    body = resp.json()

    tags_by_name = {t["tag"]: t for t in body["tags"]}

    assert "python" in tags_by_name
    assert "sql" in tags_by_name

    python_stats = tags_by_name["python"]
    assert python_stats["total_reviews"] == 1
    assert python_stats["got_it_count"] == 1

    sql_stats = tags_by_name["sql"]
    assert sql_stats["total_reviews"] == 2
    assert sql_stats["got_it_count"] == 1


async def test_stats_owner_isolation(authed_client: AsyncClient, client: AsyncClient) -> None:
    # Create + review a card as user1 (authed_client).
    r = await authed_client.post(
        f"{API}/flashcards",
        json={"front": "q", "back": "a", "tags": ["private"]},
    )
    card_id = r.json()["id"]
    await authed_client.post(f"{API}/flashcards/{card_id}/review", json={"outcome": "got_it"})

    # Register user2 and check their stats are empty.
    await client.post(
        f"{API}/users",
        json={"username": "user2_stats", "password": "password123"},
    )
    user2_resp = await client.get(f"{API}/flashcards/stats")
    assert user2_resp.status_code == 200
    assert user2_resp.json()["tags"] == []


async def test_tags_round_trip_on_create(authed_client: AsyncClient) -> None:
    r = await authed_client.post(
        f"{API}/flashcards",
        json={"front": "q", "back": "a", "tags": ["  Python  ", "JAVA", "python"]},
    )
    assert r.status_code == 201
    body = r.json()
    # Normalized: lowercased, deduplicated.
    assert sorted(body["tags"]) == ["java", "python"]


async def test_tags_update_replaces_all(authed_client: AsyncClient) -> None:
    r = await authed_client.post(
        f"{API}/flashcards",
        json={"front": "q", "back": "a", "tags": ["old"]},
    )
    card_id = r.json()["id"]

    upd = await authed_client.patch(f"{API}/flashcards/{card_id}", json={"tags": ["new1", "new2"]})
    assert upd.status_code == 200
    assert sorted(upd.json()["tags"]) == ["new1", "new2"]


async def test_tags_update_to_empty_clears_tags(authed_client: AsyncClient) -> None:
    r = await authed_client.post(
        f"{API}/flashcards",
        json={"front": "q", "back": "a", "tags": ["keep"]},
    )
    card_id = r.json()["id"]

    upd = await authed_client.patch(f"{API}/flashcards/{card_id}", json={"tags": []})
    assert upd.status_code == 200
    assert upd.json()["tags"] == []


async def test_untagged_cards_appear_in_stats(authed_client: AsyncClient) -> None:
    r = await authed_client.post(
        f"{API}/flashcards",
        json={"front": "q", "back": "a"},  # no tags
    )
    card_id = r.json()["id"]
    await authed_client.post(f"{API}/flashcards/{card_id}/review", json={"outcome": "got_it"})

    resp = await authed_client.get(f"{API}/flashcards/stats")
    assert resp.status_code == 200
    tags_by_name = {t["tag"]: t for t in resp.json()["tags"]}
    assert "__untagged__" in tags_by_name
    assert tags_by_name["__untagged__"]["total_reviews"] == 1


async def test_overall_counts_each_review_once_across_tags(authed_client: AsyncClient) -> None:
    r = await authed_client.post(
        f"{API}/flashcards",
        json={"front": "JSONB?", "back": "binary", "tags": ["postgres", "json"]},
    )
    card_id = r.json()["id"]
    await authed_client.post(f"{API}/flashcards/{card_id}/review", json={"outcome": "forgot"})
    await authed_client.post(f"{API}/flashcards/{card_id}/review", json={"outcome": "got_it"})

    body = (await authed_client.get(f"{API}/flashcards/stats")).json()
    # Per tag, the two reviews show up under both tags...
    assert sum(t["total_reviews"] for t in body["tags"]) == 4
    # ...but overall they are counted once.
    overall = body["overall"]
    assert overall["total_reviews"] == 2
    assert overall["got_it_count"] == 1
    assert overall["forgot_count"] == 1
    assert overall["streak"] == 1
    assert len(overall["days"]) == 1


async def test_completed_counts_cards_that_reached_their_last_step(
    authed_client: AsyncClient,
) -> None:
    done = await authed_client.post(
        f"{API}/flashcards", json={"front": "one step", "back": "a", "max_iterations": 1}
    )
    await authed_client.post(
        f"{API}/flashcards/{done.json()['id']}/review", json={"outcome": "got_it"}
    )
    manual = await authed_client.post(f"{API}/flashcards", json={"front": "shelved", "back": "a"})
    await authed_client.put(
        f"{API}/flashcards/{manual.json()['id']}/archive", json={"archived": True}
    )

    body = (await authed_client.get(f"{API}/flashcards/stats")).json()
    assert body["overall"]["completed_count"] == 1
