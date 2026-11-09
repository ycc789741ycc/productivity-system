"""The ASGI app: Streamable HTTP at /mcp plus /health.

Stateless with JSON responses, which is what tunnel-client forwards best: no
session to keep pinned across its polls.
"""

from mcp.server.transport_security import TransportSecuritySettings
from starlette.applications import Starlette

from productivity_system_mcp.config import Settings
from productivity_system_mcp.tools import create_server

# A card batch is at most 50 x ~10 KB; anything far larger is not ours.
MAX_REQUEST_BODY_BYTES = 1024 * 1024


def create_app(settings: Settings) -> Starlette:
    server = create_server(settings)
    return server.streamable_http_app(
        streamable_http_path="/mcp",
        stateless_http=True,
        json_response=True,
        max_request_body_size=MAX_REQUEST_BODY_BYTES,
        transport_security=TransportSecuritySettings(
            enable_dns_rebinding_protection=True,
            allowed_hosts=settings.mcp_allowed_hosts,
            allowed_origins=[],
        ),
    )
