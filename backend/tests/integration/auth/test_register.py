from httpx import AsyncClient

API = "/api/v1"


async def test_register_creates_user_and_starts_session(client: AsyncClient) -> None:
    resp = await client.post(
        f"{API}/users",
        json={"username": "alice", "password": "hunter22hunter"},
    )
    assert resp.status_code == 201
    body = resp.json()
    assert body["user"]["username"] == "alice"
    assert "expires_at" in body["session"]
    cookie_header = resp.headers.get("set-cookie", "")
    assert "tk_session=" in cookie_header
    assert "HttpOnly" in cookie_header

    me = await client.get(f"{API}/sessions/current")
    assert me.status_code == 200
    assert me.json()["user"]["username"] == "alice"


async def test_register_rejects_duplicate_username(client: AsyncClient) -> None:
    first = await client.post(
        f"{API}/users",
        json={"username": "carol", "password": "hunter22hunter"},
    )
    assert first.status_code == 201

    second = await AsyncClient(
        transport=client._transport,
        base_url=str(client.base_url),
    ).post(
        f"{API}/users",
        json={"username": "carol", "password": "anothergoodpw"},
    )
    assert second.status_code == 409


async def test_register_rejects_short_password(client: AsyncClient) -> None:
    resp = await client.post(
        f"{API}/users",
        json={"username": "dan", "password": "short"},
    )
    assert resp.status_code == 422


async def test_register_rejects_invalid_username(client: AsyncClient) -> None:
    resp = await client.post(
        f"{API}/users",
        json={"username": "with space", "password": "hunter22hunter"},
    )
    assert resp.status_code == 422


async def test_register_accepts_special_chars_in_password(client: AsyncClient) -> None:
    """Passwords are unrestricted beyond length; symbols like @ # ! must pass
    through register and login intact."""
    pw = "P@ss w0rd!#&"
    register = await client.post(f"{API}/users", json={"username": "specials_user", "password": pw})
    assert register.status_code == 201

    # Log out then log back in with the same password to confirm round-trip.
    await client.delete(f"{API}/sessions/current")
    login = await client.post(f"{API}/sessions", json={"username": "specials_user", "password": pw})
    assert login.status_code == 201
