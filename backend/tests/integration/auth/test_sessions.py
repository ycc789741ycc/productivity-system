from httpx import AsyncClient

API = "/api/v1"


async def test_login_success_sets_httponly_cookie(client: AsyncClient) -> None:
    resp = await client.post(
        f"{API}/sessions",
        json={"username": "tester", "password": "supersecret-please-change"},
    )
    assert resp.status_code == 201
    body = resp.json()
    assert body["user"]["username"] == "tester"
    cookie_header = resp.headers.get("set-cookie", "")
    assert "tk_session=" in cookie_header
    assert "HttpOnly" in cookie_header


async def test_login_wrong_password_returns_401(client: AsyncClient) -> None:
    resp = await client.post(
        f"{API}/sessions",
        json={"username": "tester", "password": "wrong"},
    )
    assert resp.status_code == 401


async def test_login_unknown_user_returns_401(client: AsyncClient) -> None:
    resp = await client.post(
        f"{API}/sessions",
        json={"username": "nobody", "password": "supersecret-please-change"},
    )
    assert resp.status_code == 401


async def test_get_current_session_requires_auth(client: AsyncClient) -> None:
    resp = await client.get(f"{API}/sessions/current")
    assert resp.status_code == 401


async def test_get_current_session_returns_user(authed_client: AsyncClient) -> None:
    resp = await authed_client.get(f"{API}/sessions/current")
    assert resp.status_code == 200
    body = resp.json()
    assert body["user"]["username"] == "tester"
    assert "expires_at" in body["session"]


async def test_logout_revokes_session(authed_client: AsyncClient) -> None:
    resp = await authed_client.delete(f"{API}/sessions/current")
    assert resp.status_code == 204

    follow = await authed_client.get(f"{API}/sessions/current")
    assert follow.status_code == 401


async def test_login_with_garbage_payload_returns_422(client: AsyncClient) -> None:
    resp = await client.post(f"{API}/sessions", json={"username": ""})
    assert resp.status_code == 422


async def test_disallowed_origin_is_blocked(client: AsyncClient) -> None:
    resp = await client.post(
        f"{API}/sessions",
        json={"username": "tester", "password": "supersecret-please-change"},
        headers={"Origin": "http://evil.example"},
    )
    assert resp.status_code == 403


async def test_allowed_origin_passes_through(client: AsyncClient) -> None:
    resp = await client.post(
        f"{API}/sessions",
        json={"username": "tester", "password": "supersecret-please-change"},
        headers={"Origin": "http://localhost:5173"},
    )
    assert resp.status_code == 201


async def test_get_requests_skip_origin_check(client: AsyncClient) -> None:
    # Safe verbs are not gated by the CSRF middleware; the call is still
    # rejected as 401 because there is no session, but it isn't a 403.
    resp = await client.get(f"{API}/sessions/current", headers={"Origin": "http://evil.example"})
    assert resp.status_code == 401
