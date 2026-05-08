"""SSRF guard + body cap behavior for SafeFetcher.

We exercise the validator with literal IPs to avoid DNS in unit tests.
The transport layer is mocked via ``httpx.MockTransport`` so no real
network is touched.
"""

from __future__ import annotations

import httpx
import pytest

from productivity_system.news.errors import ResponseTooLargeError, UnsafeURLError
from productivity_system.news.fetcher import SafeFetcher, _validate_url


@pytest.mark.parametrize(
    "url, reason_substring",
    [
        ("http://127.0.0.1/", "loopback"),
        ("http://10.0.0.5/", "private"),
        ("http://192.168.1.1/", "private"),
        ("http://172.16.0.1/", "private"),
        ("http://169.254.169.254/latest/meta-data/", "metadata"),
        ("http://[::1]/", "loopback"),
        # IPv4-mapped IPv6 must not bypass the loopback / private checks.
        ("http://[::ffff:127.0.0.1]/", "IPv4-mapped"),
        ("http://[::ffff:10.0.0.1]/", "IPv4-mapped"),
        ("http://[::ffff:169.254.169.254]/", "IPv4-mapped"),
        ("ftp://example.com/", "scheme 'ftp' not allowed"),
        ("file:///etc/passwd", "scheme 'file' not allowed"),
        ("http:///no-host", "missing a host"),
    ],
)
async def test_validate_url_rejects_unsafe(url: str, reason_substring: str) -> None:
    with pytest.raises(UnsafeURLError) as exc:
        await _validate_url(url)
    assert reason_substring in str(exc.value)


@pytest.mark.parametrize(
    "url",
    [
        "http://8.8.8.8/",
        "https://1.1.1.1/",
    ],
)
async def test_validate_url_accepts_public_ip(url: str) -> None:
    await _validate_url(url)  # should not raise


def _mock_client(handler) -> httpx.AsyncClient:  # type: ignore[no-untyped-def]
    return httpx.AsyncClient(transport=httpx.MockTransport(handler), follow_redirects=False)


async def test_fetch_returns_body_under_cap() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200, content=b"<html>hi</html>", headers={"Content-Type": "text/html"}
        )

    async with _mock_client(handler) as client:
        fetcher = SafeFetcher(timeout_seconds=5, max_bytes=1024, client=client)
        result = await fetcher.fetch("http://8.8.8.8/")
    assert result.status_code == 200
    assert result.body == b"<html>hi</html>"
    assert result.content_type == "text/html"


async def test_fetch_enforces_size_cap() -> None:
    big = b"x" * 2048

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=big)

    async with _mock_client(handler) as client:
        fetcher = SafeFetcher(timeout_seconds=5, max_bytes=512, client=client)
        with pytest.raises(ResponseTooLargeError):
            await fetcher.fetch("http://8.8.8.8/")


async def test_fetch_revalidates_redirect_target() -> None:
    """A redirect that points at a private IP is rejected, not followed."""

    def handler(request: httpx.Request) -> httpx.Response:
        if str(request.url) == "http://8.8.8.8/start":
            return httpx.Response(302, headers={"Location": "http://127.0.0.1/secret"})
        return httpx.Response(200, content=b"should not be reached")

    async with _mock_client(handler) as client:
        fetcher = SafeFetcher(timeout_seconds=5, max_bytes=1024, client=client)
        with pytest.raises(UnsafeURLError):
            await fetcher.fetch("http://8.8.8.8/start")


async def test_fetch_follows_safe_redirect() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if str(request.url) == "http://8.8.8.8/start":
            return httpx.Response(302, headers={"Location": "http://1.1.1.1/end"})
        return httpx.Response(200, content=b"final")

    async with _mock_client(handler) as client:
        fetcher = SafeFetcher(timeout_seconds=5, max_bytes=1024, client=client)
        result = await fetcher.fetch("http://8.8.8.8/start")
    assert result.body == b"final"
