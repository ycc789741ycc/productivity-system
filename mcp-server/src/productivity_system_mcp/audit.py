"""Structured logging, and one audit line per tool call.

The audit line records what happened, never what was in it: tool, outcome,
latency, request id and item count. Card text, ticket titles and
descriptions, tags and the token never reach the log.
"""

from __future__ import annotations

import json
import logging
import sys
import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

SERVICE_NAME = "productivity-system-mcp"
AUDIT_LOGGER = "productivity_system_mcp.audit"

# Fields of a LogRecord that are logging's own, not ours to serialise.
_RESERVED = set(vars(logging.makeLogRecord({}))) | {"message", "asctime"}


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        entry: dict[str, Any] = {
            "timestamp": datetime.fromtimestamp(record.created, UTC).isoformat(),
            "level": record.levelname,
            "service": SERVICE_NAME,
            "logger": record.name,
            "message": record.getMessage(),
        }
        entry.update({k: v for k, v in vars(record).items() if k not in _RESERVED})
        if record.exc_info:
            entry["exception"] = self.formatException(record.exc_info)
        return json.dumps(entry, default=str)


def update_logging(level: str) -> None:
    """Send every log line, the SDK's and uvicorn's included, out as JSON."""
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(level)
    for name in ("uvicorn", "uvicorn.error", "uvicorn.access"):
        logger = logging.getLogger(name)
        logger.handlers = []
        logger.propagate = True


@dataclass
class ToolCallAudit:
    tool: str
    trace_id: str
    # How many cards or tickets the call sent or returned; never their content.
    item_count: int | None = None
    outcome: str = "ok"
    error_kind: str | None = None
    extra: dict[str, Any] = field(default_factory=dict)


@contextmanager
def execute_audited_call(tool: str, trace_id: str) -> Iterator[ToolCallAudit]:
    """Time the call and log one audit line when it ends, however it ends."""
    audit = ToolCallAudit(tool=tool, trace_id=trace_id)
    started = time.perf_counter()
    try:
        yield audit
    except Exception as exc:
        audit.outcome = "error"
        audit.error_kind = audit.error_kind or type(exc).__name__
        raise
    finally:
        logging.getLogger(AUDIT_LOGGER).info(
            "tool call",
            extra={
                "tool": audit.tool,
                "trace_id": audit.trace_id,
                "outcome": audit.outcome,
                "error_kind": audit.error_kind,
                "item_count": audit.item_count,
                "latency_ms": round((time.perf_counter() - started) * 1000, 1),
                **audit.extra,
            },
        )
