from functools import lru_cache
from typing import Annotated, Any, Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

AIProvider = Literal["claude", "openai", "vllm", "none"]
LogLevel = Literal["CRITICAL", "ERROR", "WARNING", "INFO", "DEBUG"]

_DEFAULT_CSRF_ORIGINS: tuple[str, ...] = (
    "http://localhost:5173",
    "http://localhost:8000",
    "http://localhost:8088",
    "http://127.0.0.1:5173",
    "http://127.0.0.1:8000",
    "http://127.0.0.1:8088",
)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    database_url: str = Field(
        ...,
        description="PostgreSQL DSN, e.g. postgresql+asyncpg://user:pass@host:5432/db",
    )

    admin_username: str = Field(..., min_length=1, max_length=64)
    admin_password: SecretStr = Field(..., min_length=8)

    session_cookie_name: str = Field(default="tk_session", min_length=1, max_length=64)
    session_lifetime_days: int = Field(default=7, ge=1, le=365)
    cookie_secure: bool = True
    cookie_samesite: Literal["lax", "strict", "none"] = "lax"

    environment: Literal["dev", "test", "prod"] = "dev"

    # Console log level. Unset or blank derives from `environment`
    # (test -> WARNING, otherwise INFO). An unrecognised value fails fast at
    # startup rather than silently falling back to a default.
    log_level: LogLevel | None = None

    # Origins permitted on the Origin / Referer header for state-mutating
    # requests. Defends against cross-site fetch CSRF beyond what
    # SameSite=Lax provides. Same-origin requests (no Origin header) and
    # non-mutating verbs are allowed regardless.
    # NoDecode disables pydantic-settings' implicit JSON decoding for this
    # field so the raw env string reaches the field_validator below — which
    # then accepts comma-separated values, JSON, or a single bare origin.
    csrf_allowed_origins: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: list(_DEFAULT_CSRF_ORIGINS)
    )

    # --- AI provider ----------------------------------------------------
    # Server-wide default provider for flashcard answer generation; users can
    # override it in Settings. "none" disables AI. The ``news_`` prefix is
    # historical (the removed news module introduced it) and is kept so
    # existing ``.env`` files keep working.
    news_ai_provider: AIProvider = "none"
    anthropic_api_key: SecretStr | None = None
    openai_api_key: SecretStr | None = None

    # --- User settings encryption --------------------------------------
    # Fernet key (urlsafe base64-encoded 32-byte secret) used to encrypt
    # per-user credentials at rest. Required: rotating it invalidates all
    # stored user keys (they decrypt to None and the app falls back to env
    # defaults). Generate with:
    #     python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
    settings_encryption_key: SecretStr = Field(..., min_length=44, max_length=44)

    @field_validator("csrf_allowed_origins", mode="before")
    @classmethod
    def _parse_origins(cls, value: Any) -> Any:
        # Accept three forms from the env var:
        #   - JSON list:           ["http://a", "http://b"]   (replaces defaults — full control)
        #   - comma-separated:     http://a,http://b           (added to defaults — convenience)
        #   - single bare origin:  http://a                    (added to defaults)
        # Empty or whitespace falls back to the built-in default list so that
        # `CSRF_ALLOWED_ORIGINS=` (unset/blank in docker-compose) does not
        # silently lock everyone out.
        if not isinstance(value, str):
            return value
        stripped = value.strip()
        if not stripped:
            return list(_DEFAULT_CSRF_ORIGINS)
        if stripped.startswith("["):
            return value
        extras = [origin.strip() for origin in stripped.split(",") if origin.strip()]
        # Merge defaults + extras, preserving order, deduping.
        seen: set[str] = set()
        merged: list[str] = []
        for origin in (*_DEFAULT_CSRF_ORIGINS, *extras):
            if origin not in seen:
                seen.add(origin)
                merged.append(origin)
        return merged

    @field_validator("log_level", mode="before")
    @classmethod
    def _normalize_log_level(cls, value: Any) -> Any:
        # `case_sensitive=False` (model_config above) lowercases env var *names*,
        # not values, so LOG_LEVEL=info would fail the Literal. Uppercase here;
        # the Literal then rejects typos like LOG_LEVEL=verbose with a clear
        # ValidationError instead of a silent default. Blank -> None so that
        # `LOG_LEVEL=` left empty in .env derives from `environment`, mirroring
        # how _parse_origins treats an empty CSRF_ALLOWED_ORIGINS.
        if isinstance(value, str):
            stripped = value.strip()
            return stripped.upper() if stripped else None
        return value


@lru_cache
def get_settings() -> Settings:
    return Settings()
