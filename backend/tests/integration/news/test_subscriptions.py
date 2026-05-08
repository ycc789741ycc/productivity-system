"""HTTP-level CRUD on /api/v1/news/subscriptions."""

from __future__ import annotations

import respx
from httpx import AsyncClient, Response


async def test_unauthenticated_listing_returns_401(client: AsyncClient) -> None:
    resp = await client.get("/api/v1/news/subscriptions")
    assert resp.status_code == 401


@respx.mock
async def test_news_ai_provider_matches_settings_endpoint(authed_client: AsyncClient) -> None:
    """The ``ai_provider`` returned by the news endpoints must match the
    user's ``effective_provider`` from /user/settings — otherwise the News
    page status disagrees with the Settings page."""
    # 1. Both endpoints agree on "none" for a user with no settings row.
    news = (await authed_client.get("/api/v1/news/subscriptions")).json()
    settings = (await authed_client.get("/api/v1/user/settings")).json()
    assert news["ai_provider"] == settings["effective_provider"] == "none"

    # 2. Configure claude with a (mocked) valid key. Both endpoints flip together.
    respx.get("https://api.anthropic.com/v1/models").mock(
        return_value=Response(200, json={"data": []})
    )
    save = await authed_client.patch(
        "/api/v1/user/settings",
        json={"news_ai_provider": "claude", "api_key": "sk-ant-good"},
    )
    assert save.status_code == 200
    news = (await authed_client.get("/api/v1/news/subscriptions")).json()
    settings = (await authed_client.get("/api/v1/user/settings")).json()
    assert news["ai_provider"] == settings["effective_provider"] == "claude"

    # 3. Disable via the master toggle. Both endpoints flip back to "none".
    disable = await authed_client.patch("/api/v1/user/settings", json={"news_ai_enabled": False})
    assert disable.status_code == 200
    news = (await authed_client.get("/api/v1/news/subscriptions")).json()
    settings = (await authed_client.get("/api/v1/user/settings")).json()
    assert news["ai_provider"] == settings["effective_provider"] == "none"


async def test_create_list_get_delete_flow(authed_client: AsyncClient) -> None:
    # List is empty for a fresh user.
    resp = await authed_client.get("/api/v1/news/subscriptions")
    assert resp.status_code == 200
    body = resp.json()
    assert body["items"] == []
    assert body["ai_provider"] == "none"

    # Create.
    resp = await authed_client.post(
        "/api/v1/news/subscriptions",
        json={"name": "Example Blog", "source_url": "https://example.com/"},
    )
    assert resp.status_code == 201
    sub = resp.json()
    assert sub["name"] == "Example Blog"
    assert sub["source_url"].rstrip("/") == "https://example.com"
    sub_id = sub["id"]

    # Duplicate URL conflicts.
    dup = await authed_client.post(
        "/api/v1/news/subscriptions",
        json={"name": "dup", "source_url": "https://example.com/"},
    )
    assert dup.status_code == 409

    # Detail with empty post list.
    resp = await authed_client.get(f"/api/v1/news/subscriptions/{sub_id}")
    assert resp.status_code == 200
    detail = resp.json()
    assert detail["subscription"]["id"] == sub_id
    assert detail["posts"] == []

    # Delete; subsequent fetch is 404.
    resp = await authed_client.delete(f"/api/v1/news/subscriptions/{sub_id}")
    assert resp.status_code == 204
    resp = await authed_client.get(f"/api/v1/news/subscriptions/{sub_id}")
    assert resp.status_code == 404


async def test_blank_name_rejected(authed_client: AsyncClient) -> None:
    resp = await authed_client.post(
        "/api/v1/news/subscriptions",
        json={"name": "   ", "source_url": "https://example.com/"},
    )
    assert resp.status_code == 422


async def test_invalid_url_rejected(authed_client: AsyncClient) -> None:
    resp = await authed_client.post(
        "/api/v1/news/subscriptions",
        json={"name": "no scheme", "source_url": "not-a-url"},
    )
    assert resp.status_code == 422


async def test_isolation_between_users(client: AsyncClient) -> None:
    """A subscription created by one user is invisible to another."""
    # Register user A and create a subscription.
    a_resp = await client.post(
        "/api/v1/users",
        json={"username": "alice_news", "password": "alicepass1"},
    )
    assert a_resp.status_code == 201
    sub_resp = await client.post(
        "/api/v1/news/subscriptions",
        json={"name": "A's Blog", "source_url": "https://a.example.com/"},
    )
    assert sub_resp.status_code == 201
    sub_id = sub_resp.json()["id"]
    await client.delete("/api/v1/sessions")

    # Register user B; their list is empty and direct fetch is 404.
    b_resp = await client.post(
        "/api/v1/users",
        json={"username": "bob_news", "password": "bobpassword"},
    )
    assert b_resp.status_code == 201
    listing = await client.get("/api/v1/news/subscriptions")
    assert listing.status_code == 200
    assert listing.json()["items"] == []
    direct = await client.get(f"/api/v1/news/subscriptions/{sub_id}")
    assert direct.status_code == 404
