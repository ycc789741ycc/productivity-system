"""Pure parts of personal API tokens: header parsing, hashing, input rules."""

import pytest
from pydantic import ValidationError

from productivity_system.api_tokens.dependencies import parse_bearer_token
from productivity_system.api_tokens.schemas import ApiTokenCreate
from productivity_system.api_tokens.scopes import ApiTokenScope
from productivity_system.api_tokens.service import get_token_hash


class TestParseBearerToken:
    def test_returns_the_token(self) -> None:
        assert parse_bearer_token("Bearer pst_abc") == "pst_abc"

    def test_scheme_is_case_insensitive(self) -> None:
        assert parse_bearer_token("bearer pst_abc") == "pst_abc"

    @pytest.mark.parametrize("header", ["Basic dXNlcjpwYXNz", "pst_abc", "Bearer", "Bearer   "])
    def test_rejects_anything_else(self, header: str) -> None:
        assert parse_bearer_token(header) is None


class TestTokenHash:
    def test_is_stable_and_hex(self) -> None:
        first = get_token_hash("pst_example")
        assert first == get_token_hash("pst_example")
        assert len(first) == 64
        int(first, 16)

    def test_differs_per_secret(self) -> None:
        assert get_token_hash("pst_a") != get_token_hash("pst_b")


class TestApiTokenCreate:
    def test_dedupes_scopes_and_strips_name(self) -> None:
        payload = ApiTokenCreate.model_validate(
            {"name": "  ChatGPT  ", "scopes": ["flashcards:create", "flashcards:create"]}
        )
        assert payload.name == "ChatGPT"
        assert payload.scopes == [ApiTokenScope.FLASHCARDS_CREATE]

    def test_rejects_unknown_scope(self) -> None:
        with pytest.raises(ValidationError):
            ApiTokenCreate.model_validate({"name": "x", "scopes": ["tickets:delete"]})

    def test_rejects_no_scopes(self) -> None:
        with pytest.raises(ValidationError):
            ApiTokenCreate.model_validate({"name": "x", "scopes": []})

    def test_rejects_blank_name(self) -> None:
        with pytest.raises(ValidationError, match="blank"):
            ApiTokenCreate.model_validate({"name": "   ", "scopes": ["flashcards:create"]})


class TestTicketScopes:
    def test_ticket_scopes_are_accepted(self) -> None:
        payload = ApiTokenCreate.model_validate(
            {"name": "ChatGPT", "scopes": ["tickets:read", "tickets:write"]}
        )
        assert payload.scopes == [ApiTokenScope.TICKETS_READ, ApiTokenScope.TICKETS_WRITE]

    def test_there_is_no_delete_scope(self) -> None:
        assert not any("delete" in scope.value for scope in ApiTokenScope)
