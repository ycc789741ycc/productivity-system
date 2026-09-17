"""Console logging configuration for the backend process.

Without this module nothing configures Python's ``logging``, so application
loggers fall through to ``logging.lastResort`` — a bare stderr handler fixed at
WARNING with no formatter, which drops every ``logger.info`` call outright.

Ordering matters and is why this is applied at import time of
``productivity_system.main`` rather than inside ``create_app()``: uvicorn
applies its own ``LOGGING_CONFIG`` in ``Config.__init__`` and only imports the
app later, from ``Config.load()``. Our ``dictConfig`` therefore runs second and
wins, which keeps log configuration owned by the app in one place — no
``--log-config`` / ``--log-level`` flags on the uvicorn command line.

Everything is emitted on **stderr**, including the uvicorn access log (which
uvicorn itself sends to stdout). One stream keeps application and server
diagnostics in correct relative order; Docker captures both streams alike, so
the only difference is ordering.
"""

from __future__ import annotations

import logging
import logging.config
from typing import Any

from productivity_system.config import Settings, get_settings

CONSOLE_HANDLER_NAME = "console"

_CONSOLE_FORMAT = "%(asctime)s %(levelname)-8s [%(process)d] %(name)s: %(message)s"
_DATE_FORMAT = "%Y-%m-%dT%H:%M:%S%z"

# These pins are a security control, not a matter of taste: they cap chatty
# third-party loggers at WARNING *regardless* of LOG_LEVEL, so LOG_LEVEL=DEBUG
# raises the verbosity of our own code and uvicorn only. Do not relax an entry
# without review — a temporary local override is the right tool for debugging.
#   sqlalchemy.*/asyncpg — echo full SQL including bound parameter values
#   httpx / httpcore     — log outbound request lines including query strings
#   anthropic / openai   — DEBUG includes request headers (Authorization: Bearer)
#   apscheduler          — per-job noise; news.scheduler logs what matters
#   watchfiles           — under --reload, DEBUG logs every filesystem event
#   multipart            — DEBUG dumps request body fragments
_THIRD_PARTY_LEVELS: dict[str, str] = {
    "sqlalchemy.engine": "WARNING",
    "sqlalchemy.pool": "WARNING",
    "asyncpg": "WARNING",
    "httpx": "WARNING",
    "httpcore": "WARNING",
    "anthropic": "WARNING",
    "openai": "WARNING",
    "apscheduler": "WARNING",
    "watchfiles": "WARNING",
    "multipart": "WARNING",
}

# Loggers pulled onto our handler. Naming all three uvicorn loggers is required:
# a non-incremental dictConfig only strips handlers off loggers it names, so
# otherwise they keep uvicorn's own handler and two formats interleave.
_OWNED_LOGGERS: tuple[str, ...] = (
    "productivity_system",
    "uvicorn",
    "uvicorn.error",
    "uvicorn.access",
)

_configured = False


def resolve_level(settings: Settings) -> str:
    """Return the effective console log level for ``settings``.

    An explicit ``LOG_LEVEL`` always wins. Otherwise INFO, except under the test
    environment where pytest reports captured output itself.
    """
    if settings.log_level is not None:
        return settings.log_level
    return "WARNING" if settings.environment == "test" else "INFO"


def _build_config(level: str) -> dict[str, Any]:
    owned = {
        name: {"level": level, "handlers": [CONSOLE_HANDLER_NAME], "propagate": False}
        for name in _OWNED_LOGGERS
    }
    # Third-party loggers get a level only and inherit the root handler, so they
    # stay capped without being pulled out of the propagation chain.
    pinned = {name: {"level": lvl} for name, lvl in _THIRD_PARTY_LEVELS.items()}
    return {
        "version": 1,
        # Never disable loggers that already exist: module-level loggers are
        # created at import time, and pytest attaches its own capture handlers.
        "disable_existing_loggers": False,
        "formatters": {
            "console": {"format": _CONSOLE_FORMAT, "datefmt": _DATE_FORMAT},
        },
        "handlers": {
            CONSOLE_HANDLER_NAME: {
                "class": "logging.StreamHandler",
                "stream": "ext://sys.stderr",
                "formatter": "console",
                # Gating lives on the loggers; the handler passes everything on.
                "level": "NOTSET",
            },
        },
        "loggers": {**owned, **pinned},
        "root": {"level": level, "handlers": [CONSOLE_HANDLER_NAME]},
    }


def configure_logging(settings: Settings | None = None, *, force: bool = False) -> None:
    """Install the console logging configuration. Safe to call repeatedly.

    Args:
        settings: Settings to read the level from; loaded on demand when omitted.
        force: Reconfigure even when already configured or under the test
            environment. Intended for this module's own unit tests, which
            restore global logging state afterwards.
    """
    global _configured
    if _configured and not force:
        return

    settings = settings if settings is not None else get_settings()

    # pytest owns logging during tests: a non-incremental dictConfig detaches the
    # root handlers, including pytest's LogCaptureHandler, which would silently
    # break caplog for the rest of the session. The integration conftest builds
    # an app per test, so this would otherwise fire repeatedly mid-run.
    if settings.environment == "test" and not force:
        _configured = True
        return

    logging.config.dictConfig(_build_config(resolve_level(settings)))
    _configured = True
