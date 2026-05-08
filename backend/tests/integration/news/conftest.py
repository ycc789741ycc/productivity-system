"""Stub DNS for the synthetic *.test.example hostnames used by news tests.

The SSRF guard in SafeFetcher resolves the host before it talks to httpx,
so respx — which mocks at the httpx transport layer — can't intercept
those hostnames unless we make DNS resolution succeed first. We point
every *.test.example name at 8.8.8.8 (public, not in any private/
loopback/link-local range) so the guard accepts it and respx can mock
the actual HTTP exchange.
"""

from __future__ import annotations

import socket
from collections.abc import Iterator

import pytest

_FAKE_PUBLIC_ADDR = ("8.8.8.8", 0)


@pytest.fixture(autouse=True)
def fake_test_example_dns(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    real_getaddrinfo = socket.getaddrinfo

    def fake(host: str, *args: object, **kwargs: object) -> list[tuple]:  # type: ignore[type-arg]
        if isinstance(host, str) and host.endswith(".test.example"):
            return [(socket.AF_INET, socket.SOCK_STREAM, 0, "", _FAKE_PUBLIC_ADDR)]
        return real_getaddrinfo(host, *args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(socket, "getaddrinfo", fake)
    yield
