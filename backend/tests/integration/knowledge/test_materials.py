"""The material library end to end: owner scoping, read state, token reach
and ticket links (ADR 0012)."""

from __future__ import annotations

import uuid
from typing import Any

from httpx import ASGITransport, AsyncClient

API = "/api/v1"
BODY = "## Row versions\nAn UPDATE writes a new version.\n\n## The xmin horizon\nVACUUM waits."


def _fresh(client: AsyncClient) -> AsyncClient:
    """A client on the same app with an empty cookie jar."""
    transport = client._transport
    assert isinstance(transport, ASGITransport)
    return AsyncClient(transport=transport, base_url=str(client.base_url))


async def _token(client: AsyncClient, scopes: list[str]) -> dict[str, str]:
    resp = await client.post(f"{API}/api-tokens", json={"name": "ChatGPT", "scopes": scopes})
    assert resp.status_code == 201, resp.text
    return {"Authorization": f"Bearer {resp.json()['token']}"}


async def _material(client: AsyncClient, **fields: Any) -> dict[str, Any]:
    payload = {"title": "Postgres MVCC", "body": BODY, **fields}
    resp = await client.post(f"{API}/materials", json=payload)
    assert resp.status_code == 201, resp.text
    return dict(resp.json())


async def _ticket(client: AsyncClient, **fields: Any) -> dict[str, Any]:
    resp = await client.post(f"{API}/tickets", json={"title": "Slow stats query", **fields})
    assert resp.status_code == 201, resp.text
    return dict(resp.json())


async def _other_user(client: AsyncClient) -> AsyncClient:
    other = _fresh(client)
    resp = await other.post(
        f"{API}/users",
        json={"username": f"other-{uuid.uuid4().hex[:8]}", "password": "hunter22hunter"},
    )
    assert resp.status_code == 201, resp.text
    return other


async def test_owner_saves_reads_edits_and_deletes_a_material(authed_client: AsyncClient) -> None:
    created = await _material(
        authed_client,
        tags=["Postgres"],
        sources=[{"url": "https://www.postgresql.org/docs/current/mvcc-intro.html"}],
    )

    assert created["origin"] == "Owner"
    assert created["read_state"] == "unread"
    assert created["tags"] == ["postgres"]
    assert [s["slug"] for s in created["sections"]] == ["row-versions", "the-xmin-horizon"]

    read = await authed_client.put(f"{API}/materials/{created['id']}/read")
    assert read.json()["read_state"] == "read"

    edited = await authed_client.patch(
        f"{API}/materials/{created['id']}", json={"body": BODY + "\n\nMore."}
    )
    assert edited.status_code == 200
    assert edited.json()["read_state"] == "updated"

    retitled = await authed_client.patch(f"{API}/materials/{created['id']}", json={"title": "New"})
    assert retitled.json()["read_state"] == "updated"

    unread = await authed_client.delete(f"{API}/materials/{created['id']}/read")
    assert unread.json()["read_state"] == "unread"

    gone = await authed_client.delete(f"{API}/materials/{created['id']}")
    assert gone.status_code == 204
    assert (await authed_client.get(f"{API}/materials/{created['id']}")).status_code == 404


async def test_library_filters_by_read_state_tag_and_text(authed_client: AsyncClient) -> None:
    mvcc = await _material(authed_client, tags=["postgres"])
    await _material(authed_client, title="React Query", body="Invalidation 100%", tags=["web"])
    await authed_client.put(f"{API}/materials/{mvcc['id']}/read")

    async def titles(**params: str) -> list[str]:
        body = (await authed_client.get(f"{API}/materials", params=params)).json()
        return [m["title"] for m in body["items"]]

    assert await titles() == ["React Query", "Postgres MVCC"]
    assert await titles(read="unread") == ["React Query"]
    assert await titles(read="read") == ["Postgres MVCC"]
    assert await titles(tag="Postgres") == ["Postgres MVCC"]
    assert await titles(q="xmin") == ["Postgres MVCC"]
    # % is matched literally, not as a wildcard.
    assert await titles(q="100%") == ["React Query"]
    assert await titles(q="%") == ["React Query"]

    listed = (await authed_client.get(f"{API}/materials", params={"limit": 1})).json()
    assert listed["total"] == 2
    assert len(listed["items"]) == 1
    assert "body" not in listed["items"][0]


async def test_another_users_material_and_ticket_are_not_found(
    authed_client: AsyncClient,
) -> None:
    mine = await _material(authed_client)
    ticket = await _ticket(authed_client)
    other = await _other_user(authed_client)

    assert (await other.get(f"{API}/materials/{mine['id']}")).status_code == 404
    assert (await other.get(f"{API}/materials")).json()["items"] == []
    assert (
        await other.patch(f"{API}/materials/{mine['id']}", json={"title": "x"})
    ).status_code == 404
    theirs = await _material(other)
    link = await other.put(f"{API}/tickets/{ticket['id']}/materials/{theirs['id']}")
    assert link.status_code == 404
    leaked = await other.post(f"{API}/materials", json={"title": "x", "ticket_ids": [ticket["id"]]})
    assert leaked.status_code == 404


async def test_a_read_token_reads_and_a_write_token_saves_as_chatgpt(
    authed_client: AsyncClient,
) -> None:
    ticket = await _ticket(authed_client)
    material = await _material(authed_client)
    reader = await _token(authed_client, ["knowledge:read"])
    writer = await _token(authed_client, ["knowledge:write"])
    bot = _fresh(authed_client)

    assert (await bot.get(f"{API}/materials", headers=reader)).status_code == 200
    assert (await bot.get(f"{API}/materials/{material['id']}", headers=reader)).status_code == 200
    refused = await bot.post(f"{API}/materials", json={"title": "x"}, headers=reader)
    assert refused.status_code == 403

    saved = await bot.post(
        f"{API}/materials",
        json={"title": "Partial indexes", "ticket_ids": [ticket["id"]]},
        headers=writer,
    )
    assert saved.status_code == 201, saved.text
    assert saved.json()["origin"] == "ChatGPT"
    assert saved.json()["tickets"] == [
        {"id": ticket["id"], "title": ticket["title"], "status": "Open", "linked_by": "ChatGPT"}
    ]


async def test_curating_a_material_takes_the_signed_in_browser(
    authed_client: AsyncClient,
) -> None:
    ticket = await _ticket(authed_client)
    material = await _material(authed_client)
    every_scope = await _token(authed_client, ["knowledge:read", "knowledge:write"])
    bot = _fresh(authed_client)
    path = f"{API}/materials/{material['id']}"

    cookie_only = [
        await bot.delete(path, headers=every_scope),
        await bot.put(f"{path}/read", headers=every_scope),
        await bot.delete(f"{path}/read", headers=every_scope),
        await bot.put(
            f"{API}/tickets/{ticket['id']}/materials/{material['id']}", headers=every_scope
        ),
    ]

    assert [r.status_code for r in cookie_only] == [401] * len(cookie_only)
    assert (await authed_client.get(path)).json()["title"] == "Postgres MVCC"


async def test_a_ticket_sees_its_own_and_its_ancestors_materials(
    authed_client: AsyncClient,
) -> None:
    project = await _ticket(authed_client, title="Performance pass")
    child = await _ticket(authed_client, parent_id=project["id"])
    grandchild = await _ticket(authed_client, title="Measure", parent_id=child["id"])
    schema = await _material(authed_client, title="Ticket schema")
    mvcc = await _material(authed_client)
    await authed_client.put(f"{API}/tickets/{project['id']}/materials/{schema['id']}")
    await authed_client.put(f"{API}/tickets/{project['id']}/materials/{mvcc['id']}")
    await authed_client.put(f"{API}/tickets/{child['id']}/materials/{mvcc['id']}")
    # Linking twice is harmless.
    again = await authed_client.put(f"{API}/tickets/{child['id']}/materials/{mvcc['id']}")
    assert again.status_code == 204

    items = (await authed_client.get(f"{API}/tickets/{grandchild['id']}/materials")).json()["items"]

    assert [(m["title"], m["linked_from"], m["ancestor_title"]) for m in items] == [
        ("Postgres MVCC", "ancestor", "Slow stats query"),
        ("Ticket schema", "ancestor", "Performance pass"),
    ]

    own = (await authed_client.get(f"{API}/tickets/{child['id']}/materials")).json()["items"]
    assert [(m["title"], m["linked_from"]) for m in own] == [
        ("Postgres MVCC", "ticket"),
        ("Ticket schema", "ancestor"),
    ]

    await authed_client.delete(f"{API}/tickets/{child['id']}/materials/{mvcc['id']}")
    own = (await authed_client.get(f"{API}/tickets/{child['id']}/materials")).json()["items"]
    assert [m["linked_from"] for m in own] == ["ancestor", "ancestor"]


async def test_a_tickets_read_token_sees_a_tickets_materials_without_bodies(
    authed_client: AsyncClient,
) -> None:
    ticket = await _ticket(authed_client)
    material = await _material(authed_client)
    await authed_client.put(f"{API}/tickets/{ticket['id']}/materials/{material['id']}")
    headers = await _token(authed_client, ["tickets:read"])
    bot = _fresh(authed_client)

    resp = await bot.get(f"{API}/tickets/{ticket['id']}/materials", headers=headers)

    assert resp.status_code == 200
    assert resp.json()["items"][0]["title"] == "Postgres MVCC"
    assert "body" not in resp.json()["items"][0]
    assert (await bot.get(f"{API}/materials", headers=headers)).status_code == 403


async def test_a_description_referencing_a_material_links_it(authed_client: AsyncClient) -> None:
    mine = await _material(authed_client)
    other = await _other_user(authed_client)
    theirs = await _material(other)
    reference = f"See [MVCC §2](material:{mine['id']}#the-xmin-horizon)"

    ticket = await _ticket(authed_client, description=reference)
    linked = (await authed_client.get(f"{API}/tickets/{ticket['id']}/materials")).json()["items"]
    assert [m["id"] for m in linked] == [mine["id"]]

    headers = await _token(authed_client, ["tickets:write"])
    edited = await _fresh(authed_client).patch(
        f"{API}/tickets/{ticket['id']}",
        json={"description": f"Also [theirs](material:{theirs['id']})"},
        headers=headers,
    )
    assert edited.status_code == 200
    linked = (await authed_client.get(f"{API}/tickets/{ticket['id']}/materials")).json()["items"]
    # Someone else's material is never linked; removing a reference keeps the link.
    assert [m["id"] for m in linked] == [mine["id"]]

    detail = (await authed_client.get(f"{API}/materials/{mine['id']}")).json()
    assert detail["tickets"][0]["linked_by"] == "Owner"


async def test_deleting_a_ticket_or_material_removes_only_the_link(
    authed_client: AsyncClient,
) -> None:
    ticket = await _ticket(authed_client)
    kept = await _material(authed_client)
    dropped = await _material(authed_client, title="Dropped")
    for material in (kept, dropped):
        await authed_client.put(f"{API}/tickets/{ticket['id']}/materials/{material['id']}")

    await authed_client.delete(f"{API}/materials/{dropped['id']}")
    items = (await authed_client.get(f"{API}/tickets/{ticket['id']}/materials")).json()["items"]
    assert [m["id"] for m in items] == [kept["id"]]

    await authed_client.delete(f"{API}/tickets/{ticket['id']}")
    assert (await authed_client.get(f"{API}/materials/{kept['id']}")).json()["tickets"] == []


async def test_a_project_filter_covers_the_ticket_and_its_subtasks(
    authed_client: AsyncClient,
) -> None:
    project = await _ticket(authed_client, title="Performance pass")
    child = await _ticket(authed_client, parent_id=project["id"])
    grandchild = await _ticket(authed_client, title="Measure", parent_id=child["id"])
    elsewhere = await _ticket(authed_client, title="Elsewhere")
    on_project = await _material(authed_client, title="Plan")
    on_grandchild = await _material(authed_client, title="EXPLAIN notes")
    unrelated = await _material(authed_client, title="Unrelated")
    for ticket, material in (
        (project, on_project),
        (grandchild, on_grandchild),
        (child, on_grandchild),
        (elsewhere, unrelated),
    ):
        await authed_client.put(f"{API}/tickets/{ticket['id']}/materials/{material['id']}")

    async def titles(ticket_id: str) -> list[str]:
        body = (await authed_client.get(f"{API}/materials", params={"ticket_id": ticket_id})).json()
        return sorted(m["title"] for m in body["items"])

    assert await titles(project["id"]) == ["EXPLAIN notes", "Plan"]
    assert await titles(child["id"]) == ["EXPLAIN notes"]
    assert await titles(elsewhere["id"]) == ["Unrelated"]
    other = await _other_user(authed_client)
    leaked = await other.get(f"{API}/materials", params={"ticket_id": project["id"]})
    assert leaked.json()["items"] == []


async def test_deleting_a_ticket_deletes_materials_created_for_it_unless_used_elsewhere(
    authed_client: AsyncClient,
) -> None:
    project = await _ticket(authed_client, title="Performance pass")
    other = await _ticket(authed_client, title="Billing")
    only_here = await _material(authed_client, title="Only here", ticket_ids=[project["id"]])
    shared = await _material(authed_client, title="Shared", ticket_ids=[project["id"]])
    await authed_client.put(f"{API}/tickets/{other['id']}/materials/{shared['id']}")
    from_library = await _material(authed_client, title="From the library")
    await authed_client.put(f"{API}/tickets/{project['id']}/materials/{from_library['id']}")

    assert only_here["created_for"] == {
        "kind": "ticket",
        "id": project["id"],
        "title": "Performance pass",
    }
    assert from_library["created_for"] is None

    assert (await authed_client.delete(f"{API}/tickets/{project['id']}")).status_code == 204

    assert (await authed_client.get(f"{API}/materials/{only_here['id']}")).status_code == 404
    kept = (await authed_client.get(f"{API}/materials/{shared['id']}")).json()
    assert kept["created_for"] is None
    assert [t["title"] for t in kept["tickets"]] == ["Billing"]
    assert (await authed_client.get(f"{API}/materials/{from_library['id']}")).status_code == 200


async def test_owner_deletes_many_materials_at_once(authed_client: AsyncClient) -> None:
    ticket = await _ticket(authed_client)
    first = await _material(authed_client, title="First", ticket_ids=[ticket["id"]])
    second = await _material(authed_client, title="Second")
    kept = await _material(authed_client, title="Kept")
    other = await _other_user(authed_client)
    theirs = (await other.post(f"{API}/materials", json={"title": "Theirs"})).json()

    resp = await authed_client.post(
        f"{API}/materials/bulk-delete",
        json={"ids": [first["id"], second["id"], theirs["id"], str(uuid.uuid4())]},
    )

    assert resp.status_code == 200, resp.text
    assert resp.json() == {"deleted": 2}
    listed = (await authed_client.get(f"{API}/materials")).json()
    assert [m["id"] for m in listed["items"]] == [kept["id"]]
    research = (await authed_client.get(f"{API}/tickets/{ticket['id']}/materials")).json()
    assert research["items"] == []
    # Another user's id is skipped, never deleted.
    assert (await other.get(f"{API}/materials/{theirs['id']}")).status_code == 200


async def test_bulk_delete_is_cookie_only_and_bounded(authed_client: AsyncClient) -> None:
    material = await _material(authed_client)
    headers = await _token(authed_client, ["knowledge:read", "knowledge:write"])
    bot = _fresh(authed_client)

    refused = await bot.post(
        f"{API}/materials/bulk-delete", json={"ids": [material["id"]]}, headers=headers
    )
    assert refused.status_code == 401
    empty = await authed_client.post(f"{API}/materials/bulk-delete", json={"ids": []})
    assert empty.status_code == 422
    too_many = [str(uuid.uuid4()) for _ in range(101)]
    over = await authed_client.post(f"{API}/materials/bulk-delete", json={"ids": too_many})
    assert over.status_code == 422
    assert (await authed_client.get(f"{API}/materials/{material['id']}")).status_code == 200


async def test_chatgpt_edits_content_only_from_the_version_it_read(
    authed_client: AsyncClient,
) -> None:
    material = await _material(authed_client)
    path = f"{API}/materials/{material['id']}"
    await authed_client.put(f"{path}/read")
    reader = await _token(authed_client, ["knowledge:read"])
    writer = await _token(authed_client, ["knowledge:write"])
    bot = _fresh(authed_client)
    read = (await bot.get(path, headers=reader)).json()

    refused = await bot.patch(path, json={"title": "x"}, headers=reader)
    assert refused.status_code == 403
    blind = await bot.patch(path, json={"title": "x"}, headers=writer)
    assert blind.status_code == 422
    assert "expected_updated_at" in blind.json()["detail"]

    edited = await bot.patch(
        path,
        json={
            "expected_updated_at": read["updated_at"],
            "body": BODY + "\n\n## Freezing\nOld rows are frozen.",
            "tags": ["postgres", "vacuum"],
        },
        headers=writer,
    )
    assert edited.status_code == 200, edited.text
    body = edited.json()
    assert [s["slug"] for s in body["sections"]][-1] == "freezing"
    assert body["tags"] == ["postgres", "vacuum"]
    # The user sees ChatGPT changed what they had read.
    assert body["read_state"] == "updated"

    # Its old copy is stale now: the edit is refused, not applied over the new one.
    stale = await bot.patch(
        path,
        json={"expected_updated_at": read["updated_at"], "title": "Overwrite"},
        headers=writer,
    )
    assert stale.status_code == 409
    assert "Read it again" in stale.json()["detail"]
    assert (await authed_client.get(path)).json()["title"] == "Postgres MVCC"


async def test_the_owner_edits_with_or_without_a_version(authed_client: AsyncClient) -> None:
    material = await _material(authed_client)
    path = f"{API}/materials/{material['id']}"

    plain = await authed_client.patch(path, json={"title": "Plain"})
    assert plain.status_code == 200
    stale = await authed_client.patch(
        path, json={"expected_updated_at": material["updated_at"], "title": "Stale"}
    )
    assert stale.status_code == 409
    only_version = await authed_client.patch(
        path, json={"expected_updated_at": plain.json()["updated_at"]}
    )
    assert only_version.status_code == 422
