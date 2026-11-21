"""HTTP-level CRUD on /api/v1/user/settings.

PATCH validates the credential against the provider's API. We use respx
to intercept those validation calls so the tests don't hit the real
Anthropic / OpenAI endpoints.
"""

from __future__ import annotations

import respx
from httpx import AsyncClient, Response

from productivity_system.ai.models import DEFAULT_MODEL_BY_PROVIDER

ANTHROPIC_MODELS_URL = "https://api.anthropic.com/v1/models"
OPENAI_MODELS_URL = "https://api.openai.com/v1/models"
VLLM_MODELS_URL = "http://vllm.internal:8000/v1/models"


async def test_unauthenticated_returns_401(client: AsyncClient) -> None:
    resp = await client.get("/api/v1/user/settings")
    assert resp.status_code == 401


async def test_get_returns_defaults_for_user_with_no_row(authed_client: AsyncClient) -> None:
    resp = await authed_client.get("/api/v1/user/settings")
    assert resp.status_code == 200
    body = resp.json()
    assert body["news_ai_enabled"] is True
    assert body["news_ai_provider"] is None
    assert body["news_ai_model"] is None
    assert body["effective_provider"] == "none"
    assert body["effective_model"] is None
    assert body["api_key_configured"] is False
    assert body["api_key_last4"] is None
    # Available models registry is exposed so the UI dropdown stays in sync.
    assert "claude" in body["available_models"]
    assert "openai" in body["available_models"]
    assert DEFAULT_MODEL_BY_PROVIDER["claude"] in body["available_models"]["claude"]
    assert DEFAULT_MODEL_BY_PROVIDER["openai"] in body["available_models"]["openai"]
    assert body["default_models"] == DEFAULT_MODEL_BY_PROVIDER


@respx.mock
async def test_setting_model_within_provider(authed_client: AsyncClient) -> None:
    respx.get(ANTHROPIC_MODELS_URL).mock(return_value=Response(200, json={"data": []}))
    resp = await authed_client.patch(
        "/api/v1/user/settings",
        json={
            "news_ai_provider": "claude",
            "news_ai_model": "claude-opus-4-7",
            "api_key": "sk-ant-good",
        },
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["news_ai_model"] == "claude-opus-4-7"
    assert body["effective_model"] == "claude-opus-4-7"


@respx.mock
async def test_stale_model_falls_back_when_provider_changes(
    authed_client: AsyncClient,
) -> None:
    """User picks a Claude model, then switches to OpenAI without picking a
    new model. The stored model is preserved (so switching back recovers it)
    but ``effective_model`` is OpenAI's default."""
    respx.get(ANTHROPIC_MODELS_URL).mock(return_value=Response(200, json={"data": []}))
    respx.get(OPENAI_MODELS_URL).mock(return_value=Response(200, json={"data": []}))
    await authed_client.patch(
        "/api/v1/user/settings",
        json={
            "news_ai_provider": "claude",
            "news_ai_model": "claude-opus-4-7",
            "api_key": "sk-ant-good",
        },
    )
    swap = await authed_client.patch(
        "/api/v1/user/settings",
        json={"news_ai_provider": "openai", "api_key": "sk-openai-1"},
    )
    body = swap.json()
    # Stored value is preserved …
    assert body["news_ai_model"] == "claude-opus-4-7"
    # … but resolution falls through to the OpenAI default.
    assert body["effective_model"] == DEFAULT_MODEL_BY_PROVIDER["openai"]


@respx.mock
async def test_disabling_short_circuits_resolution(authed_client: AsyncClient) -> None:
    """Toggling enabled=False forces effective_provider to 'none' even when a
    valid claude provider + key is configured."""
    respx.get(ANTHROPIC_MODELS_URL).mock(return_value=Response(200, json={"data": []}))
    seed = await authed_client.patch(
        "/api/v1/user/settings",
        json={"news_ai_provider": "claude", "api_key": "sk-ant-good"},
    )
    assert seed.status_code == 200
    assert seed.json()["news_ai_enabled"] is True
    assert seed.json()["effective_provider"] == "claude"

    # Disabling should not validate (no respx mock needed for the second call,
    # since validation is skipped). After resetting respx, any HTTP call would 404.
    respx.reset()
    disabled = await authed_client.patch(
        "/api/v1/user/settings",
        json={"news_ai_enabled": False},
    )
    assert disabled.status_code == 200
    body = disabled.json()
    assert body["news_ai_enabled"] is False
    assert body["effective_provider"] == "none"
    # Provider + key are preserved so re-enabling does not lose state.
    assert body["news_ai_provider"] == "claude"
    assert body["api_key_configured"] is True

    # Re-enable: validation runs again, so we need the mock back.
    respx.get(ANTHROPIC_MODELS_URL).mock(return_value=Response(200, json={"data": []}))
    re_enabled = await authed_client.patch("/api/v1/user/settings", json={"news_ai_enabled": True})
    assert re_enabled.status_code == 200
    assert re_enabled.json()["news_ai_enabled"] is True
    assert re_enabled.json()["effective_provider"] == "claude"


async def test_patch_with_provider_none_does_not_validate(authed_client: AsyncClient) -> None:
    """No HTTP call should be needed when AI is disabled."""
    resp = await authed_client.patch(
        "/api/v1/user/settings",
        json={"news_ai_provider": "none"},
    )
    assert resp.status_code == 200
    assert resp.json()["news_ai_provider"] == "none"


@respx.mock
async def test_patch_with_valid_claude_key_persists(authed_client: AsyncClient) -> None:
    respx.get(ANTHROPIC_MODELS_URL).mock(return_value=Response(200, json={"data": []}))
    resp = await authed_client.patch(
        "/api/v1/user/settings",
        json={"news_ai_provider": "claude", "api_key": "sk-ant-good"},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["news_ai_provider"] == "claude"
    assert body["api_key_configured"] is True
    assert body["api_key_last4"] == "good"


@respx.mock
async def test_patch_with_valid_openai_key_persists(authed_client: AsyncClient) -> None:
    respx.get(OPENAI_MODELS_URL).mock(return_value=Response(200, json={"data": []}))
    resp = await authed_client.patch(
        "/api/v1/user/settings",
        json={"news_ai_provider": "openai", "api_key": "sk-openai-1234"},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["news_ai_provider"] == "openai"
    assert body["api_key_configured"] is True


@respx.mock
async def test_patch_with_invalid_key_returns_400_and_does_not_persist(
    authed_client: AsyncClient,
) -> None:
    respx.get(ANTHROPIC_MODELS_URL).mock(return_value=Response(401, json={"error": "no"}))
    resp = await authed_client.patch(
        "/api/v1/user/settings",
        json={"news_ai_provider": "claude", "api_key": "sk-ant-bad"},
    )
    assert resp.status_code == 400
    detail = resp.json()["detail"].lower()
    assert "rejected" in detail or "401" in detail

    # The PATCH was rejected before commit, so GET shows the user still
    # has no row at all (the upsert was rolled back).
    fetched = (await authed_client.get("/api/v1/user/settings")).json()
    assert fetched["news_ai_provider"] is None
    assert fetched["api_key_configured"] is False


@respx.mock
async def test_patch_clearing_a_key_does_not_validate(authed_client: AsyncClient) -> None:
    """Clearing (api_key='') leaves config without a key — nothing to validate."""
    respx.get(ANTHROPIC_MODELS_URL).mock(return_value=Response(200, json={"data": []}))
    seed = await authed_client.patch(
        "/api/v1/user/settings",
        json={"news_ai_provider": "claude", "api_key": "sk-ant-AAAA"},
    )
    assert seed.status_code == 200

    # Now clear the key; provider stays "claude" but falls back to env
    # (which is unset in tests), so config.api_key is None and the probe
    # is skipped. Removing the respx mock means a probe attempt would 404.
    respx.reset()
    cleared = await authed_client.patch("/api/v1/user/settings", json={"api_key": ""})
    assert cleared.status_code == 200
    assert cleared.json()["api_key_configured"] is False


@respx.mock
async def test_patch_with_vllm_base_url_and_model_persists(authed_client: AsyncClient) -> None:
    respx.get(VLLM_MODELS_URL).mock(return_value=Response(200, json={"data": []}))
    resp = await authed_client.patch(
        "/api/v1/user/settings",
        json={
            "news_ai_provider": "vllm",
            "news_ai_base_url": "http://vllm.internal:8000/v1",
            "news_ai_model": "my-local-model",
            "api_key": "vllm-token",
        },
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["news_ai_provider"] == "vllm"
    assert body["news_ai_base_url"] == "http://vllm.internal:8000/v1"
    assert body["news_ai_model"] == "my-local-model"
    assert body["effective_provider"] == "vllm"
    assert body["effective_model"] == "my-local-model"
    assert body["api_key_configured"] is True


async def test_patch_rejects_vllm_base_url_without_scheme(authed_client: AsyncClient) -> None:
    resp = await authed_client.patch(
        "/api/v1/user/settings",
        json={"news_ai_provider": "vllm", "news_ai_base_url": "vllm.internal:8000/v1"},
    )
    assert resp.status_code == 422


@respx.mock
async def test_patch_with_invalid_vllm_server_returns_400(authed_client: AsyncClient) -> None:
    respx.get(VLLM_MODELS_URL).mock(return_value=Response(401, json={"error": "unauthorized"}))
    resp = await authed_client.patch(
        "/api/v1/user/settings",
        json={
            "news_ai_provider": "vllm",
            "news_ai_base_url": "http://vllm.internal:8000/v1",
            "api_key": "wrong-token",
        },
    )
    assert resp.status_code == 400


async def test_patch_rejects_unknown_field(authed_client: AsyncClient) -> None:
    resp = await authed_client.patch(
        "/api/v1/user/settings",
        json={"news_ai_provider": "claude", "shadow_field": "evil"},
    )
    assert resp.status_code == 422


async def test_patch_rejects_invalid_provider(authed_client: AsyncClient) -> None:
    resp = await authed_client.patch(
        "/api/v1/user/settings",
        json={"news_ai_provider": "not-a-real-provider"},
    )
    assert resp.status_code == 422


@respx.mock
async def test_get_never_echoes_full_key(authed_client: AsyncClient) -> None:
    respx.get(ANTHROPIC_MODELS_URL).mock(return_value=Response(200, json={"data": []}))
    full_key = "sk-ant-this-should-stay-secret"
    await authed_client.patch(
        "/api/v1/user/settings",
        json={"news_ai_provider": "claude", "api_key": full_key},
    )
    body = (await authed_client.get("/api/v1/user/settings")).json()
    assert full_key not in str(body)
    assert "api_key" not in body


async def test_digest_prompt_is_gone_with_the_news_module(authed_client: AsyncClient) -> None:
    read = await authed_client.get("/api/v1/user/settings")
    assert "digest_prompt" not in read.json()
    # The update schema forbids unknown fields, so a stale client is told.
    resp = await authed_client.patch("/api/v1/user/settings", json={"digest_prompt": "x"})
    assert resp.status_code == 422


async def test_news_routes_are_gone(authed_client: AsyncClient) -> None:
    for path in ("/api/v1/news/subscriptions", "/api/v1/news/digest"):
        assert (await authed_client.get(path)).status_code == 404


async def test_weekly_capacity_round_trips(authed_client: AsyncClient) -> None:
    resp = await authed_client.get("/api/v1/user/settings")
    assert resp.json()["weekly_capacity_hours"] is None

    resp = await authed_client.patch("/api/v1/user/settings", json={"weekly_capacity_hours": 30})
    assert resp.status_code == 200, resp.text
    assert resp.json()["weekly_capacity_hours"] == 30

    resp = await authed_client.patch("/api/v1/user/settings", json={"weekly_capacity_hours": None})
    assert resp.json()["weekly_capacity_hours"] is None


async def test_weekly_capacity_out_of_range_is_422(authed_client: AsyncClient) -> None:
    for value in (0, 169, -5):
        resp = await authed_client.patch(
            "/api/v1/user/settings", json={"weekly_capacity_hours": value}
        )
        assert resp.status_code == 422, value
