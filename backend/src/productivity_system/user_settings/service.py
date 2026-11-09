"""Read/write per-user settings, with encryption + provider resolution.

The router exposes a single PATCH endpoint that accepts a payload and
calls ``upsert_settings``. Reading goes through ``get_settings_view``
which returns a struct safe to send to the client (no plaintext key).

The summarizer pipeline calls ``resolve_ai_config`` to get the
effective ``(provider, key, model)`` triple after applying user → env
precedence — that's the only contract the news module depends on.

A single ``api_key_encrypted`` column carries the credential for
whichever provider is currently selected; switching providers replaces
the key. ``news_ai_model`` is an optional override scoped to the chosen
provider; the registry in ``news.summarizer.models`` is the source of
truth for which models are valid.
"""

from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass

from pydantic import SecretStr
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession

from productivity_system.config import NewsAIProvider, Settings
from productivity_system.news.summarizer.catalog import (
    ModelCatalog,
    get_fallback_models,
    get_models_by_provider,
    get_models_for_user,
    get_models_with_unsaved_key,
)
from productivity_system.news.summarizer.models import (
    DEFAULT_MODEL_BY_PROVIDER,
    MODELS_BY_PROVIDER,
    get_effective_model,
)
from productivity_system.user_settings.crypto import (
    CryptoError,
    decrypt_secret,
    encrypt_secret,
)
from productivity_system.user_settings.models import ModelCatalogCache, UserSettings
from productivity_system.user_settings.schemas import (
    CatalogProvider,
    ProviderModelsRead,
    UserSettingsRead,
)

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ResolvedAIConfig:
    """Final summarizer inputs after env + user-override resolution."""

    provider: NewsAIProvider
    api_key: SecretStr | None  # None means: fall through to NullSummarizer
    model: str | None  # None when provider is "none"; concrete model otherwise
    # Only set (and only meaningful) when provider == "vllm".
    base_url: str | None = None


async def get_or_none(db: AsyncSession, user_id: uuid.UUID) -> UserSettings | None:
    return await db.get(UserSettings, user_id)


async def _invalidate_model_catalog(db: AsyncSession, user_id: uuid.UUID) -> None:
    """Drop every cached model list for this user.

    Called whenever the API key changes — the cached IDs were
    authenticated against the previous key and may not reflect what the
    new key has access to.
    """
    await db.execute(delete(ModelCatalogCache).where(ModelCatalogCache.user_id == user_id))


def _decrypt_or_none(settings: Settings, ciphertext: bytes | None) -> str | None:
    if ciphertext is None:
        return None
    try:
        return decrypt_secret(settings, ciphertext)
    except CryptoError:
        # Stored ciphertext can't be decrypted — most likely the master
        # key was rotated. Treat as "no key set" rather than 500ing the
        # whole API surface; the user can re-enter the key.
        logger.warning("user-settings: ciphertext failed to decrypt; ignoring")
        return None


def _last4(value: str | None) -> str | None:
    if not value:
        return None
    return value[-4:] if len(value) >= 4 else value


def _fallback_available_models() -> dict[str, list[str]]:
    return {provider: get_fallback_models(provider) for provider in MODELS_BY_PROVIDER}


async def _resolve_available_models(
    db: AsyncSession,
    settings: Settings,
    user_id: uuid.UUID,
    *,
    keyed_provider: str | None,
    api_key_plain: str | None,
) -> dict[str, list[str]]:
    """Cache-backed model catalog lookup with a hardcoded fallback.

    Wrapped so a failure inside the catalog layer (DB hiccup, missing
    table during migration window, SDK quirk) cannot bring down the
    settings endpoint — the dropdown still gets the registry list.
    """
    try:
        return await get_models_by_provider(
            db,
            user_id=user_id,
            keyed_provider=keyed_provider,
            api_key=api_key_plain,
        )
    except Exception as exc:  # noqa: BLE001 - last-resort fallback so GET /settings stays up
        logger.warning("model catalog lookup failed; serving hardcoded list: %s", exc)
        return _fallback_available_models()


async def get_settings_view(
    db: AsyncSession, settings: Settings, user_id: uuid.UUID
) -> UserSettingsRead:
    row = await get_or_none(db, user_id)

    enabled: bool = row.news_ai_enabled if row else True
    user_provider: str | None = row.news_ai_provider if row else None
    user_model: str | None = row.news_ai_model if row else None
    user_base_url: str | None = row.news_ai_base_url if row else None
    api_plain = _decrypt_or_none(settings, row.api_key_encrypted) if row else None

    effective_provider: str = (
        "none" if not enabled else (user_provider or settings.news_ai_provider)
    )
    effective_model = get_effective_model(effective_provider, user_model)

    # The user's stored key only authenticates against the provider they
    # picked — pass it to the catalog only for that provider so we don't
    # accidentally probe OpenAI with an Anthropic key.
    keyed_provider = user_provider if user_provider in MODELS_BY_PROVIDER else None
    available_models = await _resolve_available_models(
        db,
        settings,
        user_id,
        keyed_provider=keyed_provider,
        api_key_plain=api_plain,
    )

    return UserSettingsRead.model_construct(
        news_ai_enabled=enabled,
        news_ai_provider=user_provider,  # type: ignore[arg-type]
        news_ai_model=user_model,
        news_ai_base_url=user_base_url,
        effective_provider=effective_provider,  # type: ignore[arg-type]
        effective_model=effective_model,
        api_key_configured=bool(api_plain),
        api_key_last4=_last4(api_plain),
        available_models=available_models,
        default_models=dict(DEFAULT_MODEL_BY_PROVIDER),
        digest_prompt=row.digest_prompt if row else None,
        updated_at=row.updated_at if row else None,
    )


def _get_env_api_key(settings: Settings, provider: str) -> str | None:
    env_key: SecretStr | None = (
        settings.anthropic_api_key if provider == "claude" else settings.openai_api_key
    )
    return env_key.get_secret_value() if env_key is not None else None


async def get_provider_models_view(
    db: AsyncSession,
    settings: Settings,
    user_id: uuid.UUID,
    *,
    provider: CatalogProvider,
    unsaved_api_key: str | None,
    is_refresh: bool,
) -> ProviderModelsRead:
    """Return ``provider``'s model list for the settings dropdown.

    With ``unsaved_api_key`` (typed but not saved), look it up live and
    leave the cache alone. Otherwise use the key the summarizer would use
    for that provider — the user's saved key if it belongs to it, else
    the server's env key — through the per-user cache.
    """
    catalog: ModelCatalog
    try:
        if unsaved_api_key:
            catalog = await get_models_with_unsaved_key(provider, unsaved_api_key)
        else:
            row = await get_or_none(db, user_id)
            saved_provider = (row.news_ai_provider if row else None) or settings.news_ai_provider
            saved_key = _decrypt_or_none(settings, row.api_key_encrypted) if row else None
            api_key = (
                saved_key
                if saved_key and saved_provider == provider
                else _get_env_api_key(settings, provider)
            )
            catalog = await get_models_for_user(
                db,
                user_id=user_id,
                provider=provider,
                api_key=api_key,
                is_refresh=is_refresh,
            )
    except Exception as exc:  # noqa: BLE001 - keep the dropdown populated; reason is returned
        logger.warning("provider model lookup failed; serving registry: %s", exc)
        catalog = ModelCatalog(
            models=get_fallback_models(provider),
            source="fallback",
            error="Could not load the model list.",
        )

    return ProviderModelsRead(
        provider=provider,
        models=catalog.models,
        default_model=DEFAULT_MODEL_BY_PROVIDER[provider],
        source=catalog.source,
        error=catalog.error,
    )


async def upsert_settings(
    db: AsyncSession,
    settings: Settings,
    user_id: uuid.UUID,
    *,
    payload: dict[str, object],
) -> UserSettings:
    """Apply a PATCH payload to the user's settings row, creating it if
    needed. ``payload`` should already be filtered with ``exclude_unset``
    so absent keys leave existing values alone."""
    row = await get_or_none(db, user_id)
    if row is None:
        row = UserSettings(user_id=user_id)
        db.add(row)

    if "news_ai_enabled" in payload:
        enabled = payload["news_ai_enabled"]
        if isinstance(enabled, bool):
            row.news_ai_enabled = enabled

    if "news_ai_provider" in payload:
        provider = payload["news_ai_provider"]
        # None or "" clears the override — fall back to env default.
        row.news_ai_provider = provider if isinstance(provider, str) and provider else None

    if "news_ai_model" in payload:
        model = payload["news_ai_model"]
        # None or "" clears the override. Otherwise we accept any string;
        # cross-provider validity is checked at resolution time so the
        # value persists across provider toggles without being clobbered.
        row.news_ai_model = model if isinstance(model, str) and model else None

    if "news_ai_base_url" in payload:
        base_url = payload["news_ai_base_url"]
        # None or "" clears the override. Schema-level validation already
        # enforces the http(s):// scheme and strips whitespace.
        row.news_ai_base_url = base_url if isinstance(base_url, str) and base_url else None

    if "api_key" in payload:
        raw = payload["api_key"]
        if raw is None or raw == "":
            row.api_key_encrypted = None
        elif isinstance(raw, str):
            row.api_key_encrypted = encrypt_secret(settings, raw)
        # Whenever the key changes (set, replaced, or cleared), drop any
        # cached model catalogs for this user so the next read re-fetches
        # with the new credential rather than serving a list authenticated
        # against the previous one.
        await _invalidate_model_catalog(db, user_id)

    if "digest_prompt" in payload:
        raw_prompt = payload["digest_prompt"]
        # None or "" clears the override — fall back to the built-in default.
        row.digest_prompt = (
            raw_prompt.strip() if isinstance(raw_prompt, str) and raw_prompt.strip() else None
        )

    await db.flush()
    await db.refresh(row)
    return row


def resolve_ai_config(settings: Settings, user_settings: UserSettings | None) -> ResolvedAIConfig:
    """Return the effective ``(provider, api_key, model)`` triple.

    Master switch: if the user has explicitly disabled the feature
    (``news_ai_enabled = False``), short-circuit to all-None regardless
    of provider/key. Otherwise: provider resolution is user override →
    env default; key resolution prefers the user's stored key (decrypted)
    over the env-var key for that provider; model resolution prefers the
    user's stored model when it is valid for the resolved provider, else
    falls back to that provider's default.
    """
    # Use ``is False`` rather than truthiness: a freshly-constructed
    # in-memory ``UserSettings`` has ``news_ai_enabled = None`` until
    # SQLAlchemy applies the server default on flush. We treat that as
    # "enabled" (the new-row default) rather than "disabled".
    if user_settings is not None and user_settings.news_ai_enabled is False:
        return ResolvedAIConfig(provider="none", api_key=None, model=None)

    user_provider: str | None = user_settings.news_ai_provider if user_settings else None
    if user_provider in {"claude", "openai", "vllm", "none"}:
        provider: NewsAIProvider = user_provider  # type: ignore[assignment]
    else:
        provider = settings.news_ai_provider

    if provider == "none":
        return ResolvedAIConfig(provider="none", api_key=None, model=None)

    user_model: str | None = user_settings.news_ai_model if user_settings else None
    model = get_effective_model(provider, user_model)

    user_ciphertext: bytes | None = (
        user_settings.api_key_encrypted if user_settings is not None else None
    )
    user_plain = _decrypt_or_none(settings, user_ciphertext) if user_ciphertext else None

    if provider == "vllm":
        # Self-hosted: there's no env-var fallback for the endpoint the way
        # Claude/OpenAI have a default hostname. No base URL means the
        # provider isn't usable yet, so fall through like a missing key
        # does for the other providers.
        base_url = user_settings.news_ai_base_url if user_settings else None
        if not base_url:
            return ResolvedAIConfig(provider="vllm", api_key=None, model=model, base_url=None)
        # Most vLLM deployments don't enforce auth, but the OpenAI-compatible
        # client still requires a non-empty api_key string — fall back to
        # the placeholder vLLM's own docs recommend for unauthenticated
        # servers rather than leaving it unset.
        vllm_api_key = SecretStr(user_plain) if user_plain else SecretStr("EMPTY")
        return ResolvedAIConfig(
            provider="vllm", api_key=vllm_api_key, model=model, base_url=base_url
        )

    env_key: SecretStr | None = (
        settings.anthropic_api_key if provider == "claude" else settings.openai_api_key
    )

    api_key: SecretStr | None
    if user_plain:
        api_key = SecretStr(user_plain)
    elif env_key is not None:
        api_key = env_key
    else:
        api_key = None
    return ResolvedAIConfig(provider=provider, api_key=api_key, model=model)
