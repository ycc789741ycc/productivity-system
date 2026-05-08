from httpx import AsyncClient

API = "/api/v1"


async def _create(client: AsyncClient, title: str = "x") -> str:
    r = await client.post(f"{API}/tickets", json={"title": title})
    ticket_id: str = r.json()["id"]
    return ticket_id


async def test_open_to_doing_to_done(authed_client: AsyncClient) -> None:
    tid = await _create(authed_client)

    doing = await authed_client.put(f"{API}/tickets/{tid}/status", json={"status": "Doing"})
    assert doing.status_code == 200
    assert doing.json()["status"] == "Doing"
    assert doing.json()["resolved_at"] is None

    done = await authed_client.put(f"{API}/tickets/{tid}/status", json={"status": "Done"})
    assert done.status_code == 200
    assert done.json()["status"] == "Done"
    assert done.json()["resolved_at"] is not None


async def test_open_to_done_is_invalid(authed_client: AsyncClient) -> None:
    tid = await _create(authed_client)
    resp = await authed_client.put(f"{API}/tickets/{tid}/status", json={"status": "Done"})
    assert resp.status_code == 422


async def test_open_to_failed_is_allowed(authed_client: AsyncClient) -> None:
    tid = await _create(authed_client)
    resp = await authed_client.put(f"{API}/tickets/{tid}/status", json={"status": "Failed"})
    assert resp.status_code == 200
    assert resp.json()["resolved_at"] is not None


async def test_reopen_clears_resolved_at(authed_client: AsyncClient) -> None:
    tid = await _create(authed_client)
    await authed_client.put(f"{API}/tickets/{tid}/status", json={"status": "Doing"})
    await authed_client.put(f"{API}/tickets/{tid}/status", json={"status": "Done"})

    reopened = await authed_client.put(f"{API}/tickets/{tid}/status", json={"status": "Open"})
    assert reopened.status_code == 200
    assert reopened.json()["status"] == "Open"
    assert reopened.json()["resolved_at"] is None


async def test_doing_back_to_open_clears_resolved_at(
    authed_client: AsyncClient,
) -> None:
    tid = await _create(authed_client)
    await authed_client.put(f"{API}/tickets/{tid}/status", json={"status": "Doing"})

    rolled = await authed_client.put(f"{API}/tickets/{tid}/status", json={"status": "Open"})
    assert rolled.status_code == 200
    assert rolled.json()["resolved_at"] is None


async def test_done_to_failed_is_invalid(authed_client: AsyncClient) -> None:
    tid = await _create(authed_client)
    await authed_client.put(f"{API}/tickets/{tid}/status", json={"status": "Doing"})
    await authed_client.put(f"{API}/tickets/{tid}/status", json={"status": "Done"})

    resp = await authed_client.put(f"{API}/tickets/{tid}/status", json={"status": "Failed"})
    assert resp.status_code == 422


async def test_transition_unknown_ticket_returns_404(
    authed_client: AsyncClient,
) -> None:
    resp = await authed_client.put(
        f"{API}/tickets/00000000-0000-0000-0000-000000000000/status",
        json={"status": "Doing"},
    )
    assert resp.status_code == 404
