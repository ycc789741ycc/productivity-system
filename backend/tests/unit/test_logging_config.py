"""Tests that backend log messages actually reach the console."""

from __future__ import annotations

import io
import logging
import re
from collections.abc import Iterator

import pytest
from pydantic import ValidationError

from productivity_system import logging_config
from productivity_system.config import Settings
from productivity_system.logging_config import (
    CONSOLE_HANDLER_NAME,
    configure_logging,
    resolve_level,
)

_TOUCHED_LOGGERS = (
    "",
    "productivity_system",
    "uvicorn",
    "uvicorn.error",
    "uvicorn.access",
    *logging_config._THIRD_PARTY_LEVELS,
)

_ISO_TIMESTAMP = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}")


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch: pytest.MonkeyPatch) -> None:
    # An ambient LOG_LEVEL / ENVIRONMENT in the developer's shell would
    # otherwise flip the assertions below.
    monkeypatch.delenv("LOG_LEVEL", raising=False)
    monkeypatch.delenv("ENVIRONMENT", raising=False)


@pytest.fixture
def isolated_logging() -> Iterator[None]:
    """Restore global logging state, so configuring it here cannot leak."""
    saved = {
        name: (
            logging.getLogger(name).handlers[:],
            logging.getLogger(name).level,
            logging.getLogger(name).propagate,
        )
        for name in _TOUCHED_LOGGERS
    }
    saved_disable = logging.root.manager.disable
    # logging._handlers is the global name -> handler map behind
    # getHandlerByName(); dictConfig adds to it, so restore it too or a
    # configured handler stays visible to later tests.
    saved_named = dict(logging._handlers)  # type: ignore[attr-defined]
    logging_config._configured = False
    try:
        yield
    finally:
        for name, (handlers, level, propagate) in saved.items():
            logger = logging.getLogger(name)
            logger.handlers[:] = handlers
            logger.setLevel(level)
            logger.propagate = propagate
        logging._handlers.clear()  # type: ignore[attr-defined]
        logging._handlers.update(saved_named)  # type: ignore[attr-defined]
        logging.root.manager.disable = saved_disable
        logging_config._configured = False


def _settings(**overrides: object) -> Settings:
    # _env_file=None keeps a developer's backend/.env out of these assertions;
    # Settings.model_config otherwise reads it.
    base: dict[str, object] = {
        "database_url": "postgresql+asyncpg://u:p@localhost:5432/db",
        "admin_username": "tester",
        "admin_password": "supersecret-please-change",
        "settings_encryption_key": "50Nk6V3WuLw3c0_ufMKIByuqWorowRbN7j9HdNHrlXo=",
        "environment": "dev",
    }
    return Settings(_env_file=None, **{**base, **overrides})  # type: ignore[arg-type]


def _console_handler() -> logging.StreamHandler[io.TextIOBase]:
    handler = logging.getHandlerByName(CONSOLE_HANDLER_NAME)
    assert isinstance(handler, logging.StreamHandler), (
        "configure_logging did not install the console handler"
    )
    return handler


def test_console_handler_writes_formatted_record_to_stderr(
    isolated_logging: None,
) -> None:
    # caplog cannot prove this: it installs its own root handler and bypasses
    # our formatter entirely. Capture the real handler's stream instead.
    import sys

    configure_logging(_settings(log_level="INFO"), force=True)
    handler = _console_handler()
    assert isinstance(handler, logging.StreamHandler)
    assert handler.stream is sys.stderr

    buffer = io.StringIO()
    handler.setStream(buffer)
    logging.getLogger("productivity_system.demo").info("hello console")

    written = buffer.getvalue()
    assert "hello console" in written
    assert "INFO" in written
    assert "productivity_system.demo" in written
    assert _ISO_TIMESTAMP.search(written) is not None


def test_info_is_emitted_and_debug_suppressed_at_info_level(
    isolated_logging: None,
) -> None:
    # Regression test for the original bug: every logger.info call was dropped.
    configure_logging(_settings(log_level="INFO"), force=True)
    buffer = io.StringIO()
    _console_handler().setStream(buffer)

    logger = logging.getLogger("productivity_system.demo")
    logger.info("visible info")
    logger.debug("hidden debug")

    written = buffer.getvalue()
    assert "visible info" in written
    assert "hidden debug" not in written


def test_warning_level_suppresses_info(isolated_logging: None) -> None:
    configure_logging(_settings(log_level="WARNING"), force=True)
    assert not logging.getLogger("productivity_system").isEnabledFor(logging.INFO)
    assert logging.getLogger("productivity_system").isEnabledFor(logging.WARNING)


def test_configure_logging_is_idempotent(isolated_logging: None) -> None:
    configure_logging(_settings(log_level="INFO"), force=True)
    first = _console_handler()
    # Repeated module import or a second create_app() must not stack handlers.
    configure_logging(_settings(log_level="INFO"))
    configure_logging(_settings(log_level="INFO"))
    assert logging.getLogger().handlers == [first]
    assert _console_handler() is first


def test_configure_logging_is_a_noop_in_test_environment(
    isolated_logging: None,
) -> None:
    # Proves the integration suite's caplog/capture handlers survive.
    before = logging.getLogger().handlers[:]
    configure_logging(_settings(environment="test"))
    assert logging.getLogger().handlers == before
    assert logging.getHandlerByName(CONSOLE_HANDLER_NAME) is None


def test_uvicorn_loggers_share_the_console_handler(isolated_logging: None) -> None:
    configure_logging(_settings(log_level="INFO"), force=True)
    handler = _console_handler()
    for name in ("uvicorn", "uvicorn.error", "uvicorn.access"):
        logger = logging.getLogger(name)
        assert logger.handlers == [handler], name
        # propagate=False plus a root handler means exactly one handler per
        # record: one format, no duplicated lines.
        assert logger.propagate is False, name


def test_third_party_loggers_are_pinned_even_at_debug(isolated_logging: None) -> None:
    # Security regression test: DEBUG must not cascade into SDK loggers that
    # print bearer tokens or bound SQL parameters.
    configure_logging(_settings(log_level="DEBUG"), force=True)
    assert logging.getLogger("productivity_system").level == logging.DEBUG
    for name in logging_config._THIRD_PARTY_LEVELS:
        assert logging.getLogger(name).level == logging.WARNING, name


@pytest.mark.parametrize("raw", ["verbose", "trace", "10", "warn"])
def test_invalid_log_level_is_rejected(raw: str) -> None:
    with pytest.raises(ValidationError):
        _settings(log_level=raw)


@pytest.mark.parametrize("raw", ["info", "Info", " debug "])
def test_log_level_is_normalized_to_upper_case(raw: str) -> None:
    assert _settings(log_level=raw).log_level == raw.strip().upper()


@pytest.mark.parametrize("raw", ["", "   "])
def test_blank_log_level_derives_the_default(raw: str) -> None:
    assert _settings(log_level=raw).log_level is None


def test_level_defaults_derive_from_environment() -> None:
    assert resolve_level(_settings(environment="dev")) == "INFO"
    assert resolve_level(_settings(environment="prod")) == "INFO"
    assert resolve_level(_settings(environment="test")) == "WARNING"
    # An explicit level always wins over the derived default.
    assert resolve_level(_settings(environment="test", log_level="DEBUG")) == "DEBUG"
