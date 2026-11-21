"""Time estimates on tickets: stored, validated, cleared and recorded."""

from httpx import AsyncClient

API = "/api/v1"


async def test_estimate_round_trips(authed_client: AsyncClient) -> None:
    created = await authed_client.post(
        f"{API}/tickets", json={"title": "Draft budget", "estimate_minutes": 480}
    )
    assert created.status_code == 201, created.text
    tid = created.json()["id"]
    assert created.json()["estimate_minutes"] == 480

    patched = await authed_client.patch(f"{API}/tickets/{tid}", json={"estimate_minutes": 30})
    assert patched.status_code == 200
    assert patched.json()["estimate_minutes"] == 30

    cleared = await authed_client.patch(f"{API}/tickets/{tid}", json={"estimate_minutes": None})
    assert cleared.json()["estimate_minutes"] is None


async def test_new_ticket_has_no_estimate(authed_client: AsyncClient) -> None:
    created = await authed_client.post(f"{API}/tickets", json={"title": "x"})
    assert created.json()["estimate_minutes"] is None


async def test_estimate_outside_the_sizes_is_422(authed_client: AsyncClient) -> None:
    bad = await authed_client.post(f"{API}/tickets", json={"title": "x", "estimate_minutes": 45})
    assert bad.status_code == 422

    created = await authed_client.post(f"{API}/tickets", json={"title": "x"})
    tid = created.json()["id"]
    bad_patch = await authed_client.patch(f"{API}/tickets/{tid}", json={"estimate_minutes": 300})
    assert bad_patch.status_code == 422


async def test_estimate_change_is_in_history(authed_client: AsyncClient) -> None:
    created = await authed_client.post(f"{API}/tickets", json={"title": "x"})
    tid = created.json()["id"]
    await authed_client.patch(f"{API}/tickets/{tid}", json={"estimate_minutes": 120})

    events = (await authed_client.get(f"{API}/tickets/{tid}/events")).json()["items"]
    assert events[0]["kind"] == "updated"
    assert events[0]["changes"]["estimate_minutes"] == {"from": None, "to": 120}
