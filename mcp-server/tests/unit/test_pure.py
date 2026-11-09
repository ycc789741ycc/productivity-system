"""Pure helpers: idempotency keys, error messages, configuration."""

import pytest
from pydantic import ValidationError

from productivity_system_mcp.backend_client import BackendRejectedError
from productivity_system_mcp.config import Settings
from productivity_system_mcp.tools import get_idempotency_key, get_rejection_message
from tests.conftest import build_settings


def test_idempotency_key_is_stable_and_backend_compatible() -> None:
    cards = [{"front": "q", "back": "a", "tags": ["x"]}]
    key = get_idempotency_key(cards)
    assert key == get_idempotency_key([{"tags": ["x"], "back": "a", "front": "q"}])
    assert key.startswith("chatgpt-")
    assert 8 <= len(key) <= 128


def test_idempotency_key_changes_with_content_and_order() -> None:
    a, b = {"front": "1", "back": "1"}, {"front": "2", "back": "2"}
    assert get_idempotency_key([a, b]) != get_idempotency_key([b, a])
    assert get_idempotency_key([a]) != get_idempotency_key([{"front": "1", "back": "x"}])


def test_rejection_message_with_string_detail() -> None:
    error = BackendRejectedError(409, "key reused")
    assert "key reused" in get_rejection_message(error)


def test_rejection_message_caps_listed_problems() -> None:
    detail = [{"loc": ["body", "cards", i, "back"], "msg": "bad"} for i in range(30)]
    message = get_rejection_message(BackendRejectedError(422, detail))
    assert message.count("bad") == 10
    assert "card 1 back: bad" in message


def test_settings_split_allowed_hosts() -> None:
    settings = build_settings(mcp_allowed_hosts="mcp-server:8000, localhost:*")
    assert settings.mcp_allowed_hosts == ["mcp-server:8000", "localhost:*"]


@pytest.mark.parametrize(
    "missing", ["mcp_backend_url", "mcp_backend_api_token", "mcp_allowed_hosts"]
)
def test_required_settings_fail_fast(missing: str) -> None:
    values = {
        "mcp_backend_url": "http://backend:8000",
        "mcp_backend_api_token": "pst_x",
        "mcp_allowed_hosts": "mcp-server:8000",
    }
    del values[missing]
    with pytest.raises(ValidationError):
        Settings.model_validate(values)
