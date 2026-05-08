from __future__ import annotations

import pytest
from cryptography.fernet import Fernet
from pydantic import SecretStr

from productivity_system.config import Settings
from productivity_system.user_settings.crypto import (
    CryptoError,
    decrypt_secret,
    encrypt_secret,
)


def _settings(key: str | None = None) -> Settings:
    return Settings(
        database_url="postgresql+asyncpg://x:x@localhost/x",
        admin_username="admin",
        admin_password=SecretStr("supersecret"),
        settings_encryption_key=SecretStr(key or Fernet.generate_key().decode()),
    )


def test_round_trip() -> None:
    settings = _settings()
    cipher = encrypt_secret(settings, "sk-test-12345")
    assert isinstance(cipher, bytes)
    assert b"sk-test" not in cipher
    assert decrypt_secret(settings, cipher) == "sk-test-12345"


def test_decrypt_with_wrong_key_raises_crypto_error() -> None:
    s1 = _settings()
    s2 = _settings()
    cipher = encrypt_secret(s1, "secret")
    with pytest.raises(CryptoError):
        decrypt_secret(s2, cipher)


def test_empty_string_round_trips() -> None:
    settings = _settings()
    cipher = encrypt_secret(settings, "")
    assert decrypt_secret(settings, cipher) == ""
