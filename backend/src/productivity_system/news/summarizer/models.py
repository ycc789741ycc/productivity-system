"""Single source of truth for which models are valid per provider.

Both the summarizer implementations and the API surface that the
frontend dropdown reads come from this module — keeping them in sync
prevents the UI from offering a model the runtime can't use (or vice
versa). Each tuple is ordered with the recommended default first.

The tuples are the *fallback* lineup: the settings page prefers the live
``/models`` list (see ``catalog.py``) and only shows these when no key is
available or the provider can't be reached. Refresh them from the
providers' model pages when a lineup changes; every default model in the
codebase reads from ``DEFAULT_MODEL_BY_PROVIDER``.
"""

from __future__ import annotations

import re
from typing import Any

CLAUDE_MODELS: tuple[str, ...] = (
    "claude-haiku-5-5",
    "claude-sonnet-5-5",
    "claude-opus-5-5",
)

# Cheapest current tier first: summaries and digests are high-volume,
# short-output work. Lineup per developers.openai.com/api/docs/models.
OPENAI_MODELS: tuple[str, ...] = (
    "gpt-6-luna",
    "gpt-6.1-terra",
    "gpt-6.1-sol",
    "gpt-6-astra",
)

MODELS_BY_PROVIDER: dict[str, tuple[str, ...]] = {
    "claude": CLAUDE_MODELS,
    "openai": OPENAI_MODELS,
}

DEFAULT_MODEL_BY_PROVIDER: dict[str, str] = {
    "claude": CLAUDE_MODELS[0],
    "openai": OPENAI_MODELS[0],
}

# Model-id families each provider serves. Checked by name rather than
# against the tuples above so a model from the live ``/models`` list is
# accepted even when the registry hasn't caught up with it yet.
_MODEL_FAMILY_BY_PROVIDER: dict[str, re.Pattern[str]] = {
    "claude": re.compile(r"^claude-"),
    "openai": re.compile(r"^(gpt-|chatgpt-|o\d)"),
}

# OpenAI reasoning families (o-series, GPT-5 onward) reject a non-default
# ``temperature`` and spend part of ``max_completion_tokens`` on hidden
# reasoning before writing any visible output.
_OPENAI_REASONING_MODEL = re.compile(r"^(o\d|gpt-([5-9]|\d{2,}))")

# Reasoning tokens count against ``max_completion_tokens``; without this
# headroom a short budget can be spent entirely on reasoning and come
# back as an empty completion.
OPENAI_REASONING_TOKEN_HEADROOM = 4000
_OPENAI_REASONING_EFFORT = "low"


def is_model_for_provider(provider: str, model: str) -> bool:
    """Whether ``model`` names one of ``provider``'s model families."""
    family = _MODEL_FAMILY_BY_PROVIDER.get(provider)
    return family is not None and bool(family.match(model))


def get_effective_model(provider: str, model: str | None) -> str | None:
    """Resolve the model the pipeline will call for ``provider``.

    For Claude and OpenAI: the user's ``model`` when it belongs to that
    provider (a model kept from a previous provider is ignored), else the
    provider's default. vLLM serves whatever name it was started with, so
    its model passes through; ``"none"`` resolves to ``None``.
    """
    default = DEFAULT_MODEL_BY_PROVIDER.get(provider)
    if default is None:
        return model if provider == "vllm" else None
    if model and is_model_for_provider(provider, model):
        return model
    return default


def is_openai_reasoning_model(model: str) -> bool:
    return bool(_OPENAI_REASONING_MODEL.match(model))


def get_openai_chat_params(
    model: str, *, max_output_tokens: int, temperature: float
) -> dict[str, Any]:
    """Return the model-dependent Chat Completions arguments.

    ``max_completion_tokens`` is accepted by every current model (the
    legacy ``max_tokens`` is rejected by reasoning models). Reasoning
    models get no ``temperature``, a low effort level, and extra token
    headroom; older chat models get the requested ``temperature``.
    """
    if is_openai_reasoning_model(model):
        return {
            "max_completion_tokens": max_output_tokens + OPENAI_REASONING_TOKEN_HEADROOM,
            "reasoning_effort": _OPENAI_REASONING_EFFORT,
        }
    return {"max_completion_tokens": max_output_tokens, "temperature": temperature}
