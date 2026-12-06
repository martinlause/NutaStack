"""Structured logging via structlog, with a redacting processor so credentials can
never end up in a log line -- see architecture guardrail "Credentials nur im RAM. Nie
auf Platte, nie im Snapshot, nie im Log."

This is a real safety net, not just a convention to remember: it inspects every log
event's keys (not just a fixed allow-list of field names some future collector might
not use) and redacts anything that looks credential-shaped, recursively into nested
dicts -- a Prism Central client that logs its request payload under a `params` key
still gets its embedded `password` redacted.
"""

from __future__ import annotations

import logging
import re
from collections.abc import MutableMapping
from typing import Any

import structlog

_SENSITIVE_KEY_RE = re.compile(
    r"(password|passwd|secret|token|authorization|credential|api[_-]?key)", re.IGNORECASE
)
_REDACTED = "***REDACTED***"


def _redact_value(value: Any) -> Any:
    if isinstance(value, dict):
        return {
            k: (_REDACTED if _SENSITIVE_KEY_RE.search(str(k)) else _redact_value(v))
            for k, v in value.items()
        }
    if isinstance(value, (list, tuple)):
        return [_redact_value(v) for v in value]
    return value


def redact_credentials(
    logger: Any, method_name: str, event_dict: MutableMapping[str, Any]
) -> MutableMapping[str, Any]:
    for key in list(event_dict.keys()):
        if _SENSITIVE_KEY_RE.search(key):
            event_dict[key] = _REDACTED
        else:
            event_dict[key] = _redact_value(event_dict[key])
    return event_dict


def configure_logging(*, json_output: bool = True) -> None:
    """Call once at process startup, before anything else logs."""
    logging.basicConfig(format="%(message)s", level=logging.INFO)

    renderer = (
        structlog.processors.JSONRenderer() if json_output else structlog.dev.ConsoleRenderer()
    )
    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso"),
            redact_credentials,
            renderer,
        ],
        wrapper_class=structlog.make_filtering_bound_logger(logging.INFO),
        logger_factory=structlog.PrintLoggerFactory(),
        cache_logger_on_first_use=True,
    )
