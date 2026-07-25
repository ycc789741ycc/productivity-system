"""Live validation of AI provider credentials.

Hits the provider's ``GET /models`` endpoint with the supplied API key.
That's a low-cost auth probe (no token usage) that returns 401 on a bad
key, 200 on a good one. Any non-auth failure (timeout, DNS, 5xx) is
reported back to the caller so the UI can show a useful message.

We don't import the SDK modules at module load time — both pull in
heavyweight dependencies and we want this module usable when the
provider is "none".
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

from productivity_system.user_settings.service import ResolvedAIConfig

logger = logging.getLogger(__name__)

_VALIDATION_TIMEOUT_SECONDS = 8.0


@dataclass(frozen=True)
class ValidationResult:
    ok: bool
    error: str | None  # None on success; a short user-facing message on failure


async def validate_credentials(config: ResolvedAIConfig) -> ValidationResult:
    """Probe the provider with the given key. Returns ``ok=True`` when no
    validation is needed (provider is ``"none"`` or the key is missing —
    those are caught elsewhere)."""
    if config.provider == "none" or config.api_key is None:
        return ValidationResult(ok=True, error=None)

    api_key = config.api_key.get_secret_value()
    try:
        if config.provider == "claude":
            return await _validate_claude(api_key)
        if config.provider == "openai":
            return await _validate_openai(api_key)
        if config.provider == "vllm":
            if not config.base_url:
                return ValidationResult(ok=False, error="A base URL is required for vLLM.")
            return await _validate_vllm(api_key, config.base_url)
    except Exception as exc:  # noqa: BLE001 - last-resort: surface as validation failure
        logger.warning("credential validation failed unexpectedly: %s", exc)
        return ValidationResult(ok=False, error=f"validation failed: {exc}")
    return ValidationResult(ok=True, error=None)


async def _validate_claude(api_key: str) -> ValidationResult:
    from anthropic import (
        APIConnectionError,
        APIStatusError,
        AsyncAnthropic,
        AuthenticationError,
        PermissionDeniedError,
    )

    client = AsyncAnthropic(api_key=api_key, timeout=_VALIDATION_TIMEOUT_SECONDS)
    try:
        await client.models.list(limit=1)
    except AuthenticationError:
        return ValidationResult(ok=False, error="Anthropic rejected the API key (401).")
    except PermissionDeniedError:
        return ValidationResult(
            ok=False, error="The Anthropic key is missing the required permissions (403)."
        )
    except APIStatusError as exc:
        return ValidationResult(ok=False, error=f"Anthropic API error: {exc.status_code}")
    except APIConnectionError as exc:
        return ValidationResult(ok=False, error=f"Could not reach Anthropic: {exc}")
    return ValidationResult(ok=True, error=None)


async def _validate_vllm(api_key: str, base_url: str) -> ValidationResult:
    from openai import APIConnectionError, APIStatusError, AsyncOpenAI, AuthenticationError

    client = AsyncOpenAI(api_key=api_key, base_url=base_url, timeout=_VALIDATION_TIMEOUT_SECONDS)
    try:
        await client.models.list()
    except AuthenticationError:
        return ValidationResult(ok=False, error="The vLLM server rejected the API key (401).")
    except APIStatusError as exc:
        return ValidationResult(ok=False, error=f"vLLM server error: {exc.status_code}")
    except APIConnectionError as exc:
        return ValidationResult(ok=False, error=f"Could not reach the vLLM server: {exc}")
    return ValidationResult(ok=True, error=None)


async def _validate_openai(api_key: str) -> ValidationResult:
    from openai import (
        APIConnectionError,
        APIStatusError,
        AsyncOpenAI,
        AuthenticationError,
        PermissionDeniedError,
    )

    client = AsyncOpenAI(api_key=api_key, timeout=_VALIDATION_TIMEOUT_SECONDS)
    try:
        await client.models.list()
    except AuthenticationError:
        return ValidationResult(ok=False, error="OpenAI rejected the API key (401).")
    except PermissionDeniedError:
        return ValidationResult(
            ok=False, error="The OpenAI key is missing the required permissions (403)."
        )
    except APIStatusError as exc:
        return ValidationResult(ok=False, error=f"OpenAI API error: {exc.status_code}")
    except APIConnectionError as exc:
        return ValidationResult(ok=False, error=f"Could not reach OpenAI: {exc}")
    return ValidationResult(ok=True, error=None)
