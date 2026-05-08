"""Per-user ticket isolation: a registered user cannot see tickets from
another user, and ticket lifecycle endpoints scope by owner."""

from httpx import ASGITransport, AsyncClient

API = "/api/v1"


async def _make_client(client: AsyncClient) -> AsyncClient:
    """Spin up a second client sharing the same transport (same app instance)
    so cookies are isolated per AsyncClient."""
    transport = client._transport
    assert isinstance(transport, ASGITransport)
    return AsyncClient(transport=transport, base_url=str(client.base_url))


async def test_users_cannot_see_each_others_tickets(client: AsyncClient) -> None:
    # Register two users on independent clients.
    alice = await _make_client(client)
    bob = await _make_client(client)

    r = await alice.post(
        f"{API}/users", json={"username": "alice_iso", "password": "hunter22hunter"}
    )
    assert r.status_code == 201
    r = await bob.post(f"{API}/users", json={"username": "bob_iso", "password": "hunter22hunter"})
    assert r.status_code == 201

    # Alice creates a ticket.
    created = await alice.post(f"{API}/tickets", json={"title": "alice-only"})
    assert created.status_code == 201
    ticket_id = created.json()["id"]

    # Bob's list does not contain it.
    bob_list = await bob.get(f"{API}/tickets")
    assert bob_list.status_code == 200
    assert bob_list.json()["items"] == []

    # Bob cannot fetch it directly either.
    bob_detail = await bob.get(f"{API}/tickets/{ticket_id}")
    assert bob_detail.status_code == 404

    # Bob cannot transition it.
    bob_transition = await bob.put(f"{API}/tickets/{ticket_id}/status", json={"status": "Doing"})
    assert bob_transition.status_code == 404

    # Bob cannot delete it.
    bob_delete = await bob.delete(f"{API}/tickets/{ticket_id}")
    assert bob_delete.status_code == 404

    # Alice still sees the ticket unchanged.
    alice_detail = await alice.get(f"{API}/tickets/{ticket_id}")
    assert alice_detail.status_code == 200
    assert alice_detail.json()["status"] == "Open"

    await alice.aclose()
    await bob.aclose()
