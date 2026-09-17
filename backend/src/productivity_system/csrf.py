import logging
from collections.abc import Awaitable, Callable
from urllib.parse import urlparse

from fastapi import Request
from fastapi.responses import JSONResponse, Response

from productivity_system.config import Settings

logger = logging.getLogger(__name__)

_SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})

# Origin and Referer are attacker-controlled, so cap them before logging: a
# multi-kilobyte header must not bloat the log stream. They are also rendered
# with %r so embedded newlines and control characters are escaped rather than
# forging extra log lines.
_MAX_LOGGED_ORIGIN = 128

CallNext = Callable[[Request], Awaitable[Response]]
HttpMiddleware = Callable[[Request, CallNext], Awaitable[Response]]


def _referer_origin(referer: str) -> str | None:
    parsed = urlparse(referer)
    if not parsed.scheme or not parsed.netloc:
        return None
    return f"{parsed.scheme}://{parsed.netloc}"


def build_origin_csrf_middleware(settings: Settings) -> HttpMiddleware:
    """Return middleware that rejects mutating requests whose Origin or
    Referer is not allow-listed.

    Layered on top of SameSite=Lax cookies: blocks cross-site fetch
    POST/PUT/PATCH/DELETE that browsers send with credentials. Requests
    with no Origin and no Referer (CLI tools, server-to-server) pass —
    they cannot ride a victim's cookie.
    """
    allowed = frozenset(settings.csrf_allowed_origins)

    async def origin_csrf_middleware(request: Request, call_next: CallNext) -> Response:
        if request.method in _SAFE_METHODS:
            return await call_next(request)

        origin = request.headers.get("origin")
        if origin is not None:
            if origin not in allowed:
                # Log the path, never request.url: query strings can carry tokens.
                logger.warning(
                    "csrf: rejected %s %s - origin not allow-listed: %r",
                    request.method,
                    request.url.path,
                    origin[:_MAX_LOGGED_ORIGIN],
                )
                return JSONResponse({"detail": "Origin not allowed"}, status_code=403)
            return await call_next(request)

        referer = request.headers.get("referer")
        if referer is not None:
            ref_origin = _referer_origin(referer)
            if ref_origin is None or ref_origin not in allowed:
                # The derived scheme://netloc only — the raw Referer carries the
                # referring page's path and query string.
                logger.warning(
                    "csrf: rejected %s %s - referer origin not allow-listed: %r",
                    request.method,
                    request.url.path,
                    (ref_origin or "<unparseable>")[:_MAX_LOGGED_ORIGIN],
                )
                return JSONResponse({"detail": "Referer not allowed"}, status_code=403)

        return await call_next(request)

    return origin_csrf_middleware
