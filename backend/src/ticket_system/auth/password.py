import contextlib

from argon2 import PasswordHasher
from argon2.exceptions import Argon2Error

_hasher = PasswordHasher()

# Pre-computed hash used to perform a constant-time verify when the requested
# username does not exist, masking the user-presence timing oracle.
_DUMMY_HASH = _hasher.hash("dummy-for-timing-attack-mitigation")


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        _hasher.verify(password_hash, password)
    except Argon2Error:
        return False
    return True


def fake_verify(password: str) -> None:
    with contextlib.suppress(Argon2Error):
        _hasher.verify(_DUMMY_HASH, password)
