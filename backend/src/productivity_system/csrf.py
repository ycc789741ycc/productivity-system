from collections.abc import Awaitable, Callable
from urllib.parse import urlparse

from fastapi import Request
from fastapi.responses import JSONResponse, Response

from productivity_system.config import Settings

_SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})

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
                return JSONResponse({"detail": "Origin not allowed"}, status_code=403)
            return await call_next(request)

        referer = request.headers.get("referer")
        if referer is not None:
            ref_origin = _referer_origin(referer)
            if ref_origin is None or ref_origin not in allowed:
                return JSONResponse({"detail": "Referer not allowed"}, status_code=403)

        return await call_next(request)

    return origin_csrf_middleware
