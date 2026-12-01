from httpx import AsyncClient

API = "/api/v1"


async def test_create_then_get_flashcard(authed_client: AsyncClient) -> None:
    resp = await authed_client.post(
        f"{API}/flashcards",
        json={"front": "Capital of France?", "back": "Paris"},
    )
    assert resp.status_code == 201
    body = resp.json()
    assert body["front"] == "Capital of France?"
    assert body["back"] == "Paris"
    assert body["iteration"] == 0
    assert body["max_iterations"] == 5  # default
    assert body["archived_at"] is None
    assert body["next_review_at"] is not None

    fetched = await authed_client.get(f"{API}/flashcards/{body['id']}")
    assert fetched.status_code == 200
    assert fetched.json()["front"] == "Capital of France?"


async def test_create_with_explicit_max_iterations(authed_client: AsyncClient) -> None:
    r = await authed_client.post(
        f"{API}/flashcards",
        json={"front": "x", "back": "y", "max_iterations": 7},
    )
    assert r.status_code == 201
    assert r.json()["max_iterations"] == 7


async def test_review_got_it_progresses(authed_client: AsyncClient) -> None:
    r = await authed_client.post(f"{API}/flashcards", json={"front": "a", "back": "b"})
    card_id = r.json()["id"]

    r1 = await authed_client.post(f"{API}/flashcards/{card_id}/review", json={"outcome": "got_it"})
    assert r1.status_code == 200
    body = r1.json()
    assert body["iteration"] == 1
    assert body["archived_at"] is None
    assert body["last_reviewed_at"] is not None


async def test_review_forgot_resets_iteration(authed_client: AsyncClient) -> None:
    r = await authed_client.post(f"{API}/flashcards", json={"front": "a", "back": "b"})
    card_id = r.json()["id"]

    await authed_client.post(f"{API}/flashcards/{card_id}/review", json={"outcome": "got_it"})
    await authed_client.post(f"{API}/flashcards/{card_id}/review", json={"outcome": "got_it"})

    forgot = await authed_client.post(
        f"{API}/flashcards/{card_id}/review", json={"outcome": "forgot"}
    )
    assert forgot.status_code == 200
    assert forgot.json()["iteration"] == 0


async def test_completing_iteration_cap_archives_card(authed_client: AsyncClient) -> None:
    r = await authed_client.post(
        f"{API}/flashcards", json={"front": "x", "back": "y", "max_iterations": 2}
    )
    card_id = r.json()["id"]

    await authed_client.post(f"{API}/flashcards/{card_id}/review", json={"outcome": "got_it"})
    final = await authed_client.post(
        f"{API}/flashcards/{card_id}/review", json={"outcome": "got_it"}
    )

    body = final.json()
    assert body["iteration"] == 2
    assert body["archived_at"] is not None
    assert body["next_review_at"] is None


async def test_cannot_review_archived_card(authed_client: AsyncClient) -> None:
    r = await authed_client.post(
        f"{API}/flashcards", json={"front": "x", "back": "y", "max_iterations": 1}
    )
    card_id = r.json()["id"]
    await authed_client.post(f"{API}/flashcards/{card_id}/review", json={"outcome": "got_it"})

    bad = await authed_client.post(f"{API}/flashcards/{card_id}/review", json={"outcome": "got_it"})
    assert bad.status_code == 422


async def test_due_endpoint_returns_only_due_active(authed_client: AsyncClient) -> None:
    r1 = await authed_client.post(f"{API}/flashcards", json={"front": "a", "back": "1"})
    r2 = await authed_client.post(f"{API}/flashcards", json={"front": "b", "back": "2"})
    a_id = r1.json()["id"]

    # Card a is reviewed → pushed out to ~1 day from now, so should drop out of "due".
    await authed_client.post(f"{API}/flashcards/{a_id}/review", json={"outcome": "got_it"})

    due = await authed_client.get(f"{API}/flashcards/due")
    assert due.status_code == 200
    body = due.json()
    assert body["total"] == 1
    assert {c["id"] for c in body["items"]} == {r2.json()["id"]}


async def test_list_archived_filter(authed_client: AsyncClient) -> None:
    r = await authed_client.post(f"{API}/flashcards", json={"front": "a", "back": "1"})
    card_id = r.json()["id"]

    await authed_client.put(f"{API}/flashcards/{card_id}/archive", json={"archived": True})

    active = await authed_client.get(f"{API}/flashcards", params={"archived": "active"})
    assert active.json()["items"] == []

    archived = await authed_client.get(f"{API}/flashcards", params={"archived": "archived"})
    assert len(archived.json()["items"]) == 1


async def test_unarchive_resets_progress(authed_client: AsyncClient) -> None:
    r = await authed_client.post(
        f"{API}/flashcards", json={"front": "a", "back": "1", "max_iterations": 2}
    )
    card_id = r.json()["id"]
    await authed_client.post(f"{API}/flashcards/{card_id}/review", json={"outcome": "got_it"})
    await authed_client.post(f"{API}/flashcards/{card_id}/review", json={"outcome": "got_it"})

    reopened = await authed_client.put(
        f"{API}/flashcards/{card_id}/archive", json={"archived": False}
    )
    body = reopened.json()
    assert body["archived_at"] is None
    assert body["iteration"] == 0
    assert body["next_review_at"] is not None


async def test_patch_updates_front_back_and_max(authed_client: AsyncClient) -> None:
    r = await authed_client.post(f"{API}/flashcards", json={"front": "old", "back": "old"})
    card_id = r.json()["id"]

    upd = await authed_client.patch(
        f"{API}/flashcards/{card_id}",
        json={"front": "new", "back": "newer", "max_iterations": 8},
    )
    assert upd.status_code == 200
    body = upd.json()
    assert body["front"] == "new"
    assert body["back"] == "newer"
    assert body["max_iterations"] == 8


async def test_patch_rejects_null_front(authed_client: AsyncClient) -> None:
    r = await authed_client.post(f"{API}/flashcards", json={"front": "a", "back": "b"})
    card_id = r.json()["id"]

    bad = await authed_client.patch(f"{API}/flashcards/{card_id}", json={"front": None})
    assert bad.status_code == 422


async def test_delete_flashcard(authed_client: AsyncClient) -> None:
    r = await authed_client.post(f"{API}/flashcards", json={"front": "a", "back": "b"})
    card_id = r.json()["id"]

    deleted = await authed_client.delete(f"{API}/flashcards/{card_id}")
    assert deleted.status_code == 204
    follow = await authed_client.get(f"{API}/flashcards/{card_id}")
    assert follow.status_code == 404


async def test_unauthenticated_requests_get_401(client: AsyncClient) -> None:
    assert (await client.get(f"{API}/flashcards")).status_code == 401
    assert (await client.get(f"{API}/flashcards/due")).status_code == 401
    assert (
        await client.post(f"{API}/flashcards", json={"front": "x", "back": "y"})
    ).status_code == 401


async def test_markdown_back_round_trips_unchanged(authed_client: AsyncClient) -> None:
    # Rendered as Markdown in the review page (ADR 0011); stored verbatim.
    front = "What does `VACUUM` do?"
    back = "Reclaims **dead tuples**:\n\n1. marks space reusable\n2. updates the *visibility map*"
    created = await authed_client.post(
        f"{API}/flashcards", json={"front": front, "back": back, "max_iterations": 3}
    )
    assert created.status_code == 201

    fetched = await authed_client.get(f"{API}/flashcards/{created.json()['id']}")
    assert fetched.json()["front"] == front
    assert fetched.json()["back"] == back
