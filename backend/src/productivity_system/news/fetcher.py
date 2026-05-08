"""SSRF-guarded outbound HTTP fetcher.

The news feature lets an authenticated user point the server at any URL
they like. Without guardrails, that becomes an SSRF primitive against
internal services (cloud metadata, intranet apps, localhost). We resolve
the destination host before connecting, reject anything that resolves to
a private / loopback / link-local / cloud-metadata address, follow
redirects manually with re-validation, and stream the body with a
hard byte cap so a malicious endpoint can't drown the process.

Residual risk — DNS rebinding: ``_validate_url`` resolves the hostname
once with ``getaddrinfo``, and then ``httpx`` performs its own DNS
lookup when it opens the TCP connection. A low-TTL hostname could
resolve to a public IP during validation and to a private IP at connect
time. Closing this window cleanly requires a custom resolver (or
connecting to the pre-resolved IP and setting the ``Host`` header,
which breaks SNI for HTTPS). The single-user, local deployment this
project targets accepts that residual risk; revisit if the threat
model changes.
"""

from __future__ import annotations

import asyncio
import ipaddress
import socket
from dataclasses import dataclass
from urllib.parse import urlparse

import httpx

from productivity_system.news.errors import ResponseTooLargeError, UnsafeURLError

# Cloud-provider instance metadata services. 169.254.x.x is also caught by
# the link-local check; we list it explicitly so the error message is clear.
_BLOCKED_HOST_IPS: frozenset[str] = frozenset(
    {
        "169.254.169.254",  # AWS / GCP / Azure metadata
        "fd00:ec2::254",  # AWS IMDS over IPv6
    }
)
_ALLOWED_SCHEMES: frozenset[str] = frozenset({"http", "https"})
_MAX_REDIRECTS = 5
_DEFAULT_USER_AGENT = "ProductivitySystemNewsBot/0.1 (+local)"


@dataclass(frozen=True)
class FetchResult:
    url: str
    status_code: int
    content_type: str | None
    body: bytes


def _ip_is_disallowed(ip: ipaddress.IPv4Address | ipaddress.IPv6Address) -> str | None:
    """Return a reason string if the IP is blocked, else None.

    IPv6 embeddings (``::ffff:a.b.c.d``, 6to4, Teredo) are checked **before**
    the generic ``is_private`` / ``is_loopback`` properties so the embedded
    IPv4 address is reported as the actual reason. (Python's IPv6
    ``is_private`` already covers the IPv4-mapped block, but reporting
    "IPv4-mapped private network address" is far more useful for
    debugging — and the recursion ensures we don't miss the embedded
    metadata IP when only ``_BLOCKED_HOST_IPS`` would catch it.)
    """
    if str(ip) in _BLOCKED_HOST_IPS:
        return "cloud metadata endpoint"

    if isinstance(ip, ipaddress.IPv6Address):
        if ip.ipv4_mapped is not None:
            embedded_reason = _ip_is_disallowed(ip.ipv4_mapped)
            if embedded_reason:
                return f"IPv4-mapped {embedded_reason}"
        if ip.sixtofour is not None:
            embedded_reason = _ip_is_disallowed(ip.sixtofour)
            if embedded_reason:
                return f"6to4-embedded {embedded_reason}"
        if ip.teredo is not None:
            # Teredo returns (server_ip, client_ip); the client IP is the
            # one that traffic ultimately reaches.
            embedded_reason = _ip_is_disallowed(ip.teredo[1])
            if embedded_reason:
                return f"Teredo-embedded {embedded_reason}"

    if ip.is_loopback:
        return "loopback address"
    if ip.is_private:
        return "private network address"
    if ip.is_link_local:
        return "link-local address"
    if ip.is_multicast:
        return "multicast address"
    if ip.is_unspecified:
        return "unspecified address"
    if ip.is_reserved:
        return "reserved address"
    return None


async def _validate_url(url: str) -> None:
    """Reject schemes other than http/https and any host that resolves to a
    disallowed IP range. Raises UnsafeURLError on rejection."""
    parsed = urlparse(url)
    if parsed.scheme not in _ALLOWED_SCHEMES:
        raise UnsafeURLError(f"scheme {parsed.scheme!r} not allowed")
    host = parsed.hostname
    if not host:
        raise UnsafeURLError("URL is missing a host")

    # Literal IPs short-circuit DNS resolution.
    try:
        literal = ipaddress.ip_address(host)
    except ValueError:
        literal = None
    if literal is not None:
        reason = _ip_is_disallowed(literal)
        if reason:
            raise UnsafeURLError(f"{host}: {reason}")
        return

    loop = asyncio.get_running_loop()
    try:
        infos = await loop.getaddrinfo(host, None, type=socket.SOCK_STREAM)
    except socket.gaierror as exc:
        raise UnsafeURLError(f"DNS lookup failed for {host}: {exc}") from exc

    if not infos:
        raise UnsafeURLError(f"DNS lookup returned no addresses for {host}")

    # If *any* resolved address is in a disallowed range we reject the
    # whole URL. Anything else risks DNS rebinding bypassing the guard.
    for info in infos:
        sockaddr = info[4]
        addr_str = sockaddr[0]
        try:
            ip_obj = ipaddress.ip_address(addr_str)
        except ValueError:
            continue
        reason = _ip_is_disallowed(ip_obj)
        if reason:
            raise UnsafeURLError(f"{host} resolves to {ip_obj} ({reason})")


async def _read_body_capped(response: httpx.Response, max_bytes: int) -> bytes:
    """Read the body in chunks up to `max_bytes`; raise if exceeded."""
    chunks: list[bytes] = []
    total = 0
    async for chunk in response.aiter_bytes():
        total += len(chunk)
        if total > max_bytes:
            raise ResponseTooLargeError(f"response exceeded cap of {max_bytes} bytes")
        chunks.append(chunk)
    return b"".join(chunks)


class SafeFetcher:
    """Async HTTP fetcher with SSRF + redirect + size guards.

    A single instance owns one `httpx.AsyncClient` and is meant to be
    reused across many fetches inside a single pipeline run. Call
    ``aclose`` when done (typically via ``async with``).
    """

    def __init__(
        self,
        *,
        timeout_seconds: float,
        max_bytes: int,
        user_agent: str = _DEFAULT_USER_AGENT,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self._max_bytes = max_bytes
        self._client = client or httpx.AsyncClient(
            timeout=httpx.Timeout(timeout_seconds),
            follow_redirects=False,
            headers={"User-Agent": user_agent, "Accept": "text/html, */*;q=0.1"},
        )
        self._owns_client = client is None

    async def __aenter__(self) -> SafeFetcher:
        return self

    async def __aexit__(self, *_: object) -> None:
        await self.aclose()

    async def aclose(self) -> None:
        if self._owns_client:
            await self._client.aclose()

    async def fetch(self, url: str) -> FetchResult:
        """Fetch a URL, following redirects manually with re-validation.

        Raises:
            UnsafeURLError: URL or any redirect target is rejected.
            ResponseTooLargeError: body exceeds the configured cap.
            httpx.HTTPError: transport-level failure.
        """
        current = url
        for _ in range(_MAX_REDIRECTS + 1):
            await _validate_url(current)
            request = self._client.build_request("GET", current)
            response = await self._client.send(request, stream=True)
            try:
                if response.is_redirect:
                    location = response.headers.get("Location")
                    if not location:
                        raise UnsafeURLError(f"redirect from {current} missing Location header")
                    current = str(httpx.URL(current).join(location))
                    continue
                body = await _read_body_capped(response, self._max_bytes)
                return FetchResult(
                    url=str(response.url),
                    status_code=response.status_code,
                    content_type=response.headers.get("Content-Type"),
                    body=body,
                )
            finally:
                await response.aclose()
        raise UnsafeURLError(f"too many redirects (>{_MAX_REDIRECTS}) from {url}")
