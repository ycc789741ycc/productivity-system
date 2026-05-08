"""Single source of truth for which models are valid per provider.

Both the summarizer implementations and the API surface that the
frontend dropdown reads come from this module — keeping them in sync
prevents the UI from offering a model the runtime can't use (or vice
versa). Each tuple is ordered with the recommended default first.
"""

from __future__ import annotations

CLAUDE_MODELS: tuple[str, ...] = (
    "claude-haiku-4-5",
    "claude-sonnet-4-6",
    "claude-opus-4-7",
)

OPENAI_MODELS: tuple[str, ...] = (
    "gpt-4o-mini",
    "gpt-4o",
    "gpt-4-turbo",
)

MODELS_BY_PROVIDER: dict[str, tuple[str, ...]] = {
    "claude": CLAUDE_MODELS,
    "openai": OPENAI_MODELS,
}

DEFAULT_MODEL_BY_PROVIDER: dict[str, str] = {
    "claude": CLAUDE_MODELS[0],
    "openai": OPENAI_MODELS[0],
}


def is_valid_model(provider: str, model: str | None) -> bool:
    if model is None:
        return False
    allowed = MODELS_BY_PROVIDER.get(provider)
    return allowed is not None and model in allowed


def default_model_for(provider: str) -> str | None:
    return DEFAULT_MODEL_BY_PROVIDER.get(provider)
