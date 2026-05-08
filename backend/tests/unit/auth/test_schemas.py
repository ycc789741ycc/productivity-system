import pytest
from pydantic import ValidationError

from productivity_system.auth.schemas import LoginRequest, RegisterRequest


def test_login_accepts_short_username() -> None:
    # LoginRequest stays permissive so users provisioned via env var
    # (which only requires min_length=1) can still log in.
    LoginRequest(username="x", password="any-password")


@pytest.mark.parametrize(
    "name",
    ["alice", "bob_42", "user.name", "a-b", "abc", "alice@example.com", "alice@host"],
)
def test_register_accepts_valid_usernames(name: str) -> None:
    RegisterRequest(username=name, password="hunter22hunter")


@pytest.mark.parametrize(
    "name",
    ["ab", "", "has space", "weird*chars", "back\\slash", "with/slash", "a" * 65],
)
def test_register_rejects_invalid_usernames(name: str) -> None:
    with pytest.raises(ValidationError):
        RegisterRequest(username=name, password="hunter22hunter")


def test_register_requires_min_password_length() -> None:
    with pytest.raises(ValidationError):
        RegisterRequest(username="alice", password="short")


def test_register_rejects_unknown_field() -> None:
    with pytest.raises(ValidationError):
        RegisterRequest.model_validate(
            {"username": "alice", "password": "hunter22hunter", "role": "admin"}
        )
