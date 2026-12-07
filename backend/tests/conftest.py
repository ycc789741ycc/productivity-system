"""Fixtures shared by both test tiers."""

from __future__ import annotations

from collections.abc import Iterator

import httpx
import pytest
import respx


@pytest.fixture(autouse=True)
def _route_httpx2_through_respx(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Send the provider SDKs' requests to respx's routes.

    anthropic 2.x and openai 3.x moved from httpx to httpx2, which respx does
    not patch, so a test's ``respx.get(...)`` route would never see their
    requests and they would go to the network. This forwards every httpx2
    transport request to respx's global router, translating the request and
    response between the two libraries, so the tests keep one way of mocking
    a provider whichever httpx its SDK uses. An unmatched request fails the
    way respx fails one (``AllMockedAssertionError``): nothing reaches the
    network.
    """
    try:
        import httpx2
    except ImportError:  # no SDK on httpx2 yet: respx already covers them
        yield
        return

    async def handle_async_request(
        self: httpx2.AsyncHTTPTransport, request: httpx2.Request
    ) -> httpx2.Response:
        body = await request.aread()
        mirrored = httpx.Request(
            request.method,
            str(request.url),
            headers=list(request.headers.raw),
            content=body,
        )
        response = await respx.mock.async_handler(mirrored)
        return httpx2.Response(
            response.status_code,
            headers=list(response.headers.raw),
            content=await response.aread(),
            request=request,
        )

    monkeypatch.setattr(httpx2.AsyncHTTPTransport, "handle_async_request", handle_async_request)
    yield
