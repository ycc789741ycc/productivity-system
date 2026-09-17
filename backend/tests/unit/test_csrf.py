"""Tests for the Origin/Referer CSRF middleware and its log output."""

from __future__ import annotations

import logging

import pytest
from fastapi import Request
from fastapi.responses import JSONResponse, Response

from productivity_system.config import Settings
from productivity_system.csrf import build_origin_csrf_middleware

CSRF_LOGGER = "productivity_system.csrf"


def _settings(**overrides: object) -> Settings:
    base: dict[str, object] = {
        "database_url": "postgresql+asyncpg://u:p@localhost:5432/db",
        "admin_username": "tester",
        "admin_password": "supersecret-please-change",
        "settings_encryption_key": "50Nk6V3WuLw3c0_ufMKIByuqWorowRbN7j9HdNHrlXo=",
        "environment": "dev",
    }
    return Settings(_env_file=None, **{**base, **overrides})  # type: ignore[arg-type]


def _request(method: str, path: str, **headers: str) -> Request:
    raw_headers = [(k.encode("latin-1"), v.encode("latin-1")) for k, v in headers.items()]
    return Request(
        {
            "type": "http",
            "http_version": "1.1",
            "method": method,
            "scheme": "http",
            "path": path,
            "raw_path": path.encode(),
            "query_string": b"",
            "root_path": "",
            "headers": raw_headers,
            "client": ("127.0.0.1", 53124),
            "server": ("testserver", 80),
        }
    )


async def _call_next(request: Request) -> Response:
    return JSONResponse({"detail": "passed"}, status_code=200)


async def test_rejected_origin_is_logged_as_warning(caplog: pytest.LogCaptureFixture) -> None:
    middleware = build_origin_csrf_middleware(_settings())
    request = _request("POST", "/api/v1/sessions", origin="http://evil.example")

    with caplog.at_level(logging.WARNING, logger=CSRF_LOGGER):
        response = await middleware(request, _call_next)

    assert response.status_code == 403
    records = [r for r in caplog.records if r.name == CSRF_LOGGER]
    assert len(records) == 1
    message = records[0].getMessage()
    assert "POST" in message
    assert "/api/v1/sessions" in message
    assert "http://evil.example" in message


async def test_allowed_origin_passes_without_logging(caplog: pytest.LogCaptureFixture) -> None:
    settings = _settings()
    middleware = build_origin_csrf_middleware(settings)
    request = _request("POST", "/api/v1/sessions", origin=settings.csrf_allowed_origins[0])

    with caplog.at_level(logging.WARNING, logger=CSRF_LOGGER):
        response = await middleware(request, _call_next)

    assert response.status_code == 200
    assert [r for r in caplog.records if r.name == CSRF_LOGGER] == []


async def test_logged_origin_is_truncated(caplog: pytest.LogCaptureFixture) -> None:
    # A multi-kilobyte header must not bloat the log stream.
    middleware = build_origin_csrf_middleware(_settings())
    request = _request("POST", "/api/v1/tickets", origin="http://evil.example/" + "a" * 4096)

    with caplog.at_level(logging.WARNING, logger=CSRF_LOGGER):
        await middleware(request, _call_next)

    message = next(r for r in caplog.records if r.name == CSRF_LOGGER).getMessage()
    assert len(message) < 400


async def test_logged_origin_escapes_control_characters(
    caplog: pytest.LogCaptureFixture,
) -> None:
    # %r rendering must keep an attacker from forging an extra log line.
    middleware = build_origin_csrf_middleware(_settings())
    request = _request("POST", "/api/v1/tickets", origin="http://evil\r\n2026-01-01 INFO fake")

    with caplog.at_level(logging.WARNING, logger=CSRF_LOGGER):
        await middleware(request, _call_next)

    message = next(r for r in caplog.records if r.name == CSRF_LOGGER).getMessage()
    assert "\\r\\n" in message
    assert "\n" not in message


async def test_referer_rejection_logs_only_the_derived_origin(
    caplog: pytest.LogCaptureFixture,
) -> None:
    middleware = build_origin_csrf_middleware(_settings())
    request = _request(
        "POST", "/api/v1/tickets", referer="http://evil.example/page?token=SECRET123"
    )

    with caplog.at_level(logging.WARNING, logger=CSRF_LOGGER):
        response = await middleware(request, _call_next)

    assert response.status_code == 403
    message = next(r for r in caplog.records if r.name == CSRF_LOGGER).getMessage()
    assert "http://evil.example" in message
    assert "SECRET123" not in message
    assert "/page" not in message


async def test_unparseable_referer_is_logged_as_placeholder(
    caplog: pytest.LogCaptureFixture,
) -> None:
    middleware = build_origin_csrf_middleware(_settings())
    request = _request("POST", "/api/v1/tickets", referer="not-a-url")

    with caplog.at_level(logging.WARNING, logger=CSRF_LOGGER):
        response = await middleware(request, _call_next)

    assert response.status_code == 403
    message = next(r for r in caplog.records if r.name == CSRF_LOGGER).getMessage()
    assert "<unparseable>" in message


async def test_safe_method_and_headerless_request_are_not_logged(
    caplog: pytest.LogCaptureFixture,
) -> None:
    middleware = build_origin_csrf_middleware(_settings())

    with caplog.at_level(logging.WARNING, logger=CSRF_LOGGER):
        assert (await middleware(_request("GET", "/api/v1/tickets"), _call_next)).status_code == 200
        # No Origin and no Referer: a CLI/server-to-server call, allowed by design.
        assert (
            await middleware(_request("POST", "/api/v1/tickets"), _call_next)
        ).status_code == 200

    assert [r for r in caplog.records if r.name == CSRF_LOGGER] == []
