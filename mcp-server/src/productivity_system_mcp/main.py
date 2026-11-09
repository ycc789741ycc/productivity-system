"""Entry point: ``uvicorn productivity_system_mcp.main:app``.

Reads the environment once, here, and fails startup if anything required is
missing.
"""

from productivity_system_mcp.audit import update_logging
from productivity_system_mcp.config import get_settings
from productivity_system_mcp.http_app import create_app

_settings = get_settings()
update_logging(_settings.log_level)
app = create_app(_settings)
