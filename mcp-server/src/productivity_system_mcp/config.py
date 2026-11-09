"""Configuration, read once from the environment at startup.

The backend URL and token are required: a missing one fails startup instead
of serving tools that cannot work. Only timeouts and the log level default.
"""

from functools import lru_cache
from typing import Annotated, Any, Literal

from pydantic import AnyHttpUrl, Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

LogLevel = Literal["CRITICAL", "ERROR", "WARNING", "INFO", "DEBUG"]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore", case_sensitive=False)

    # Where productivity-system's backend answers, on the compose network.
    mcp_backend_url: AnyHttpUrl
    # A personal API token with flashcards:create and flashcards:tags:read
    # (Settings -> API tokens). Acts as the user who created it.
    mcp_backend_api_token: SecretStr = Field(min_length=1)
    # Host headers this server answers to (DNS-rebinding protection), e.g.
    # the compose service name and port tunnel-client calls it by.
    mcp_allowed_hosts: Annotated[list[str], NoDecode] = Field(min_length=1)

    mcp_backend_timeout_seconds: float = Field(default=15.0, gt=0, le=60)
    log_level: LogLevel = "INFO"

    @field_validator("mcp_allowed_hosts", mode="before")
    @classmethod
    def _split_hosts(cls, value: Any) -> Any:
        if isinstance(value, str):
            return [host.strip() for host in value.split(",") if host.strip()]
        return value

    @field_validator("log_level", mode="before")
    @classmethod
    def _upper_log_level(cls, value: Any) -> Any:
        if isinstance(value, str):
            return value.strip().upper() or "INFO"
        return value


@lru_cache
def get_settings() -> Settings:
    return Settings()
