from httpx import AsyncClient

API = "/api/v1"


async def test_create_then_get_ticket(authed_client: AsyncClient) -> None:
    resp = await authed_client.post(
        f"{API}/tickets",
        json={"title": "First", "description": "hello", "priority": "High"},
    )
    assert resp.status_code == 201
    created = resp.json()
    assert created["status"] == "Open"
    assert created["priority"] == "High"
    assert created["resolved_at"] is None

    fetched = await authed_client.get(f"{API}/tickets/{created['id']}")
    assert fetched.status_code == 200
    assert fetched.json()["title"] == "First"


async def test_list_filters_by_status(authed_client: AsyncClient) -> None:
    for i in range(3):
        await authed_client.post(f"{API}/tickets", json={"title": f"t{i}"})

    open_resp = await authed_client.get(f"{API}/tickets", params={"status": "Open"})
    assert open_resp.status_code == 200
    assert len(open_resp.json()["items"]) == 3

    done_resp = await authed_client.get(f"{API}/tickets", params={"status": "Done"})
    assert done_resp.json()["items"] == []


async def test_list_filters_by_priority(authed_client: AsyncClient) -> None:
    await authed_client.post(f"{API}/tickets", json={"title": "low", "priority": "Low"})
    await authed_client.post(f"{API}/tickets", json={"title": "hi", "priority": "High"})

    resp = await authed_client.get(f"{API}/tickets", params={"priority": "High"})
    items = resp.json()["items"]
    assert len(items) == 1
    assert items[0]["title"] == "hi"


async def test_pagination_returns_cursor_and_advances(
    authed_client: AsyncClient,
) -> None:
    for i in range(5):
        await authed_client.post(f"{API}/tickets", json={"title": f"t{i}"})

    page1 = await authed_client.get(f"{API}/tickets", params={"limit": 2})
    body1 = page1.json()
    assert len(body1["items"]) == 2
    assert body1["next_cursor"] is not None

    page2 = await authed_client.get(
        f"{API}/tickets",
        params={"limit": 2, "cursor": body1["next_cursor"]},
    )
    body2 = page2.json()
    assert len(body2["items"]) == 2

    seen = {t["id"] for t in body1["items"]} | {t["id"] for t in body2["items"]}
    assert len(seen) == 4


async def test_invalid_cursor_returns_400(authed_client: AsyncClient) -> None:
    resp = await authed_client.get(f"{API}/tickets", params={"cursor": "garbage"})
    assert resp.status_code == 400


async def test_patch_updates_fields(authed_client: AsyncClient) -> None:
    r = await authed_client.post(f"{API}/tickets", json={"title": "old"})
    tid = r.json()["id"]

    upd = await authed_client.patch(
        f"{API}/tickets/{tid}",
        json={"title": "new", "description": "added", "priority": "Low"},
    )
    assert upd.status_code == 200
    body = upd.json()
    assert body["title"] == "new"
    assert body["description"] == "added"
    assert body["priority"] == "Low"


async def test_patch_can_clear_description(authed_client: AsyncClient) -> None:
    r = await authed_client.post(
        f"{API}/tickets", json={"title": "x", "description": "to be removed"}
    )
    tid = r.json()["id"]

    cleared = await authed_client.patch(f"{API}/tickets/{tid}", json={"description": None})
    assert cleared.status_code == 200
    assert cleared.json()["description"] is None


async def test_patch_rejects_status_field(authed_client: AsyncClient) -> None:
    r = await authed_client.post(f"{API}/tickets", json={"title": "x"})
    tid = r.json()["id"]

    upd = await authed_client.patch(f"{API}/tickets/{tid}", json={"status": "Done"})
    assert upd.status_code == 422


async def test_patch_rejects_null_title(authed_client: AsyncClient) -> None:
    r = await authed_client.post(f"{API}/tickets", json={"title": "x"})
    tid = r.json()["id"]

    upd = await authed_client.patch(f"{API}/tickets/{tid}", json={"title": None})
    assert upd.status_code == 422


async def test_delete_ticket(authed_client: AsyncClient) -> None:
    r = await authed_client.post(f"{API}/tickets", json={"title": "to-delete"})
    tid = r.json()["id"]

    deleted = await authed_client.delete(f"{API}/tickets/{tid}")
    assert deleted.status_code == 204

    follow = await authed_client.get(f"{API}/tickets/{tid}")
    assert follow.status_code == 404


async def test_get_unknown_ticket_returns_404(authed_client: AsyncClient) -> None:
    resp = await authed_client.get(f"{API}/tickets/00000000-0000-0000-0000-000000000000")
    assert resp.status_code == 404


async def test_unauthenticated_requests_get_401(client: AsyncClient) -> None:
    assert (await client.get(f"{API}/tickets")).status_code == 401
    assert (await client.post(f"{API}/tickets", json={"title": "x"})).status_code == 401


async def test_markdown_description_round_trips_unchanged(authed_client: AsyncClient) -> None:
    # The UI renders Markdown client-side (ADR 0011), so the API must keep
    # the source exactly: indentation, blank lines, fences and HTML-like text.
    source = (
        "## Steps\n\n- [ ] rerun **CI**\n  - nested\n\n```py\nprint('x')\n```\n\n"
        "| a | b |\n|---|---|\n<script>x</script>\n"
    )
    created = await authed_client.post(
        f"{API}/tickets", json={"title": "md", "description": source}
    )
    assert created.status_code == 201

    fetched = await authed_client.get(f"{API}/tickets/{created.json()['id']}")
    assert fetched.json()["description"] == source
