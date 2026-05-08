"""Symmetric encryption for per-user secrets stored in Postgres.

We use Fernet (AES-128-CBC + HMAC-SHA256) from the ``cryptography``
package because it bundles authenticated encryption with a stable
on-the-wire format and a single short key. The Fernet key comes from
``Settings.settings_encryption_key`` and is loaded once per process.

Threat model: an attacker with read access to the database (backup
leak, SQL injection) cannot recover plaintext credentials without also
having the Fernet key (which lives only in env / process memory).
Rotating the key invalidates all stored credentials — they will fail
to decrypt and the app falls back to env-var defaults.
"""

from __future__ import annotations

from cryptography.fernet import Fernet, InvalidToken

from productivity_system.config import Settings


class CryptoError(Exception):
    """Raised on decryption failure (wrong key, corrupted ciphertext)."""


def _fernet(settings: Settings) -> Fernet:
    return Fernet(settings.settings_encryption_key.get_secret_value().encode())


def encrypt_secret(settings: Settings, plaintext: str) -> bytes:
    """Encrypt ``plaintext`` with the configured Fernet key.

    Empty strings are encrypted as-is — callers should pass ``None`` to
    signal "no value" (the column is nullable). Distinguishing the two
    is the caller's responsibility.
    """
    return _fernet(settings).encrypt(plaintext.encode())


def decrypt_secret(settings: Settings, ciphertext: bytes) -> str:
    """Decrypt a previously-encrypted secret. Raises ``CryptoError`` on
    failure (typically a key rotation or DB corruption)."""
    try:
        return _fernet(settings).decrypt(ciphertext).decode()
    except InvalidToken as exc:
        raise CryptoError("decryption failed (key mismatch or corrupted token)") from exc
