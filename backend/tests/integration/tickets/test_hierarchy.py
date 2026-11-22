"""Parent-child hierarchy: validation, cycle detection, and the SET NULL
delete cascade that promotes children to roots."""

from httpx import AsyncClient

API = "/api/v1"


async def test_create_child_links_to_parent(authed_client: AsyncClient) -> None:
    parent = await authed_client.post(f"{API}/tickets", json={"title": "Parent"})
    parent_id = parent.json()["id"]

    child = await authed_client.post(
        f"{API}/tickets", json={"title": "Child", "parent_id": parent_id}
    )
    assert child.status_code == 201
    body = child.json()
    assert body["parent_id"] == parent_id


async def test_create_child_with_unknown_parent_returns_422(
    authed_client: AsyncClient,
) -> None:
    resp = await authed_client.post(
        f"{API}/tickets",
        json={
            "title": "Orphan",
            "parent_id": "00000000-0000-0000-0000-000000000000",
        },
    )
    assert resp.status_code == 422


async def test_patch_can_change_parent(authed_client: AsyncClient) -> None:
    a = (await authed_client.post(f"{API}/tickets", json={"title": "A"})).json()["id"]
    b = (await authed_client.post(f"{API}/tickets", json={"title": "B"})).json()["id"]
    c = (await authed_client.post(f"{API}/tickets", json={"title": "C", "parent_id": a})).json()[
        "id"
    ]

    # Move C from A to B.
    moved = await authed_client.patch(f"{API}/tickets/{c}", json={"parent_id": b})
    assert moved.status_code == 200
    assert moved.json()["parent_id"] == b

    # Detach C: parent_id null promotes to root.
    detached = await authed_client.patch(f"{API}/tickets/{c}", json={"parent_id": None})
    assert detached.status_code == 200
    assert detached.json()["parent_id"] is None


async def test_self_parent_is_rejected(authed_client: AsyncClient) -> None:
    a = (await authed_client.post(f"{API}/tickets", json={"title": "Self"})).json()["id"]
    resp = await authed_client.patch(f"{API}/tickets/{a}", json={"parent_id": a})
    assert resp.status_code == 422


async def test_cycle_is_rejected(authed_client: AsyncClient) -> None:
    """Build A → B → C, then try to set A's parent to C. That would create
    A → C → B → A; the service must reject."""
    a = (await authed_client.post(f"{API}/tickets", json={"title": "A"})).json()["id"]
    b = (await authed_client.post(f"{API}/tickets", json={"title": "B", "parent_id": a})).json()[
        "id"
    ]
    c = (await authed_client.post(f"{API}/tickets", json={"title": "C", "parent_id": b})).json()[
        "id"
    ]

    resp = await authed_client.patch(f"{API}/tickets/{a}", json={"parent_id": c})
    assert resp.status_code == 422
    assert "cycle" in resp.json()["detail"].lower()


async def test_deleting_parent_promotes_children_to_root(
    authed_client: AsyncClient,
) -> None:
    parent = (await authed_client.post(f"{API}/tickets", json={"title": "Parent"})).json()["id"]
    child = (
        await authed_client.post(f"{API}/tickets", json={"title": "Child", "parent_id": parent})
    ).json()["id"]

    deleted = await authed_client.delete(f"{API}/tickets/{parent}")
    assert deleted.status_code == 204

    after = await authed_client.get(f"{API}/tickets/{child}")
    assert after.status_code == 200
    assert after.json()["parent_id"] is None


async def test_create_with_dates(authed_client: AsyncClient) -> None:
    resp = await authed_client.post(
        f"{API}/tickets",
        json={
            "title": "Scheduled",
            "start_at": "2026-06-01T00:00:00Z",
            "due_at": "2026-06-15T00:00:00Z",
        },
    )
    assert resp.status_code == 201
    body = resp.json()
    assert body["start_at"].startswith("2026-06-01")
    assert body["due_at"].startswith("2026-06-15")


async def test_patch_can_clear_due_at(authed_client: AsyncClient) -> None:
    r = await authed_client.post(
        f"{API}/tickets",
        json={"title": "x", "due_at": "2026-06-15T00:00:00Z"},
    )
    tid = r.json()["id"]

    cleared = await authed_client.patch(f"{API}/tickets/{tid}", json={"due_at": None})
    assert cleared.status_code == 200
    assert cleared.json()["due_at"] is None


async def test_patch_rejects_null_start_at(authed_client: AsyncClient) -> None:
    r = await authed_client.post(f"{API}/tickets", json={"title": "x"})
    tid = r.json()["id"]

    resp = await authed_client.patch(f"{API}/tickets/{tid}", json={"start_at": None})
    assert resp.status_code == 422


async def test_cannot_use_other_users_ticket_as_parent(
    client: AsyncClient,
) -> None:
    # Two registered users; B tries to use A's ticket as parent.
    alice = await client.post(
        f"{API}/users",
        json={"username": "alice_h", "password": "hunter22hunter"},
    )
    assert alice.status_code == 201
    a_ticket = (await client.post(f"{API}/tickets", json={"title": "alice"})).json()["id"]

    await client.delete(f"{API}/sessions/current")

    bob = await client.post(
        f"{API}/users", json={"username": "bob_h", "password": "hunter22hunter"}
    )
    assert bob.status_code == 201

    resp = await client.post(f"{API}/tickets", json={"title": "bob_child", "parent_id": a_ticket})
    assert resp.status_code == 422


async def test_detail_lists_the_whole_ancestor_chain_root_first(
    authed_client: AsyncClient,
) -> None:
    root = (await authed_client.post("/api/v1/tickets", json={"title": "root"})).json()
    mid = (
        await authed_client.post("/api/v1/tickets", json={"title": "mid", "parent_id": root["id"]})
    ).json()
    leaf = (
        await authed_client.post("/api/v1/tickets", json={"title": "leaf", "parent_id": mid["id"]})
    ).json()
    await authed_client.put(f"/api/v1/tickets/{root['id']}/status", json={"status": "Doing"})

    detail = (await authed_client.get(f"/api/v1/tickets/{leaf['id']}")).json()
    assert detail["ancestors"] == [
        {"id": root["id"], "title": "root", "status": "Doing"},
        {"id": mid["id"], "title": "mid", "status": "Open"},
    ]
    root_detail = (await authed_client.get(f"/api/v1/tickets/{root['id']}")).json()
    assert root_detail["ancestors"] == []


async def test_ancestor_chain_follows_a_reparent(authed_client: AsyncClient) -> None:
    a = (await authed_client.post("/api/v1/tickets", json={"title": "a"})).json()
    b = (await authed_client.post("/api/v1/tickets", json={"title": "b"})).json()
    c = (
        await authed_client.post("/api/v1/tickets", json={"title": "c", "parent_id": a["id"]})
    ).json()
    await authed_client.patch(f"/api/v1/tickets/{a['id']}", json={"parent_id": b["id"]})

    detail = (await authed_client.get(f"/api/v1/tickets/{c['id']}")).json()
    assert [x["title"] for x in detail["ancestors"]] == ["b", "a"]
