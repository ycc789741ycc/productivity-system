"""Per-subscription top-K + cross-subscription digest endpoints.

Provider validation calls (Anthropic / OpenAI) are intercepted via
respx so the tests don't hit any real network.
"""

from __future__ import annotations

import respx
from httpx import AsyncClient, Response

API = "/api/v1"
ANTHROPIC_MODELS_URL = "https://api.anthropic.com/v1/models"
ANTHROPIC_MESSAGES_URL = "https://api.anthropic.com/v1/messages"


async def test_subscription_create_accepts_max_articles(authed_client: AsyncClient) -> None:
    resp = await authed_client.post(
        f"{API}/news/subscriptions",
        json={
            "name": "Hand-tuned",
            "source_url": "https://example.com/feed",
            "max_articles": 5,
        },
    )
    assert resp.status_code == 201
    body = resp.json()
    assert body["max_articles"] == 5


async def test_subscription_default_max_articles(authed_client: AsyncClient) -> None:
    resp = await authed_client.post(
        f"{API}/news/subscriptions",
        json={"name": "Default", "source_url": "https://example2.com/feed"},
    )
    assert resp.status_code == 201
    assert resp.json()["max_articles"] == 20


async def test_patch_subscription_updates_top_k(authed_client: AsyncClient) -> None:
    create = await authed_client.post(
        f"{API}/news/subscriptions",
        json={"name": "patchable", "source_url": "https://patch.example/"},
    )
    sub_id = create.json()["id"]
    patch = await authed_client.patch(
        f"{API}/news/subscriptions/{sub_id}",
        json={"max_articles": 7, "name": "patched"},
    )
    assert patch.status_code == 200
    body = patch.json()
    assert body["max_articles"] == 7
    assert body["name"] == "patched"


async def test_patch_subscription_rejects_invalid_top_k(authed_client: AsyncClient) -> None:
    create = await authed_client.post(
        f"{API}/news/subscriptions",
        json={"name": "x", "source_url": "https://x.example/"},
    )
    sub_id = create.json()["id"]
    bad = await authed_client.patch(
        f"{API}/news/subscriptions/{sub_id}", json={"max_articles": 0}
    )
    assert bad.status_code == 422
    huge = await authed_client.patch(
        f"{API}/news/subscriptions/{sub_id}", json={"max_articles": 999}
    )
    assert huge.status_code == 422


async def test_get_digest_when_none_exists_returns_null(
    authed_client: AsyncClient,
) -> None:
    resp = await authed_client.get(f"{API}/news/digest")
    assert resp.status_code == 200
    assert resp.json() is None


async def test_default_prompt_endpoint_returns_built_in(
    authed_client: AsyncClient,
) -> None:
    resp = await authed_client.get(f"{API}/news/digest/default-prompt")
    assert resp.status_code == 200
    body = resp.json()
    assert isinstance(body, str)
    assert "tech" in body.lower() or "technology" in body.lower()


async def test_generate_digest_409_when_no_posts(authed_client: AsyncClient) -> None:
    resp = await authed_client.post(f"{API}/news/digest")
    assert resp.status_code == 409
    assert "subscription" in resp.json()["detail"].lower() or "post" in resp.json()["detail"].lower()


@respx.mock
async def test_generate_digest_502_when_no_provider(authed_client: AsyncClient) -> None:
    """When the user has no AI provider configured, generation surfaces a
    502 so the UI can show a meaningful error instead of a cryptic 500."""
    # Seed one post directly via the database so there's something to digest.
    create = await authed_client.post(
        f"{API}/news/subscriptions",
        json={"name": "seed", "source_url": "https://seed.test.example/"},
    )
    sub_id = create.json()["id"]
    # Directly insert a post via the API isn't supported, so just call
    # /digest with no posts ⇒ 409. We instead test the no-provider path
    # by configuring claude with a key (validate succeeds), then having
    # the digest call fail because no posts exist. Simpler 409 case is
    # covered above; this test seeds via /refresh with a mocked source.
    respx.get("https://seed.test.example/").mock(
        return_value=Response(
            200,
            html='<main><article><h2><a href="/p1">Hi</a></h2></article></main>',
        )
    )
    respx.get("https://seed.test.example/p1").mock(
        return_value=Response(200, html="<html><body><p>body</p></body></html>")
    )
    refresh = await authed_client.post(f"{API}/news/subscriptions/{sub_id}/refresh")
    assert refresh.status_code == 200
    # No provider configured ⇒ generate should 502.
    gen = await authed_client.post(f"{API}/news/digest")
    assert gen.status_code == 502
    assert "provider" in gen.json()["detail"].lower() or "ai" in gen.json()["detail"].lower()


@respx.mock
async def test_generate_digest_happy_path(authed_client: AsyncClient) -> None:
    """End-to-end: configure Claude → seed a post → generate digest →
    verify content persists and is echoed on subsequent GET."""
    # 1. Configure user with Claude + a (mocked) valid key.
    respx.get(ANTHROPIC_MODELS_URL).mock(return_value=Response(200, json={"data": []}))
    save = await authed_client.patch(
        f"{API}/user/settings",
        json={"news_ai_provider": "claude", "api_key": "sk-ant-good"},
    )
    assert save.status_code == 200

    # 2. Seed a subscription with one post.
    create = await authed_client.post(
        f"{API}/news/subscriptions",
        json={"name": "Trends", "source_url": "https://feed.test.example/"},
    )
    sub_id = create.json()["id"]
    respx.get("https://feed.test.example/").mock(
        return_value=Response(
            200,
            html=(
                "<main><article><h2><a href='/p1'>"
                "AI accelerator news</a></h2></article></main>"
            ),
        )
    )
    respx.get("https://feed.test.example/p1").mock(
        return_value=Response(
            200,
            html=(
                "<html><body><article>"
                "<h1>AI accelerator news</h1>"
                "<p>Some content here about a new chip.</p>"
                "</article></body></html>"
            ),
        )
    )
    # Per-post summarizer (anthropic messages) — return empty bullets so
    # the post still persists with title/excerpt.
    respx.post(ANTHROPIC_MESSAGES_URL).mock(
        return_value=Response(
            200,
            json={
                "id": "msg",
                "type": "message",
                "role": "assistant",
                "content": [{"type": "text", "text": "[]"}],
                "model": "claude-haiku-4-5",
                "stop_reason": "end_turn",
                "usage": {"input_tokens": 1, "output_tokens": 1},
            },
        )
    )
    refresh = await authed_client.post(f"{API}/news/subscriptions/{sub_id}/refresh")
    assert refresh.status_code == 200

    # 3. Re-mock anthropic messages for the digest call (free-form prose
    # this time). respx doesn't accumulate calls across mocks for the
    # same URL pattern, so the existing mock continues to match.
    respx.post(ANTHROPIC_MESSAGES_URL).mock(
        return_value=Response(
            200,
            json={
                "id": "msg2",
                "type": "message",
                "role": "assistant",
                "content": [
                    {
                        "type": "text",
                        "text": "Edge AI accelerators continue to mature.",
                    }
                ],
                "model": "claude-haiku-4-5",
                "stop_reason": "end_turn",
                "usage": {"input_tokens": 1, "output_tokens": 5},
            },
        )
    )
    gen = await authed_client.post(f"{API}/news/digest")
    assert gen.status_code == 200, gen.text
    body = gen.json()
    assert "Edge AI" in body["content"]
    assert body["is_default_prompt"] is True

    # 4. GET round-trips the persisted digest.
    fetched = (await authed_client.get(f"{API}/news/digest")).json()
    assert fetched["content"] == body["content"]


@respx.mock
async def test_user_can_set_custom_digest_prompt(authed_client: AsyncClient) -> None:
    respx.get(ANTHROPIC_MODELS_URL).mock(return_value=Response(200, json={"data": []}))
    await authed_client.patch(
        f"{API}/user/settings",
        json={"news_ai_provider": "claude", "api_key": "sk-ant-good"},
    )
    update = await authed_client.patch(
        f"{API}/user/settings",
        json={"digest_prompt": "Summarize everything in haiku."},
    )
    assert update.status_code == 200
    assert update.json()["digest_prompt"] == "Summarize everything in haiku."

    # Empty string clears the override.
    cleared = await authed_client.patch(
        f"{API}/user/settings",
        json={"digest_prompt": ""},
    )
    assert cleared.status_code == 200
    assert cleared.json()["digest_prompt"] is None
