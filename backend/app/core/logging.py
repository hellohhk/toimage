"""
Centralized structured logging configuration.

Sets up structlog with:
  - JSON output in production (for log aggregation)
  - Colored console output in development
  - Per-module log level control via env vars
  - Automatic redaction of sensitive fields

Usage:
    from app.core.logging import get_logger, setup_logging

    # Initialize once at app startup
    setup_logging()

    # Get a logger for a module
    log = get_logger(__name__)

    # Log with context (automatically includes request_id/job_id when set)
    log = get_logger(__name__, request_id="abc", job_id="xyz")
    log.info("processing", images_count=4, elapsed_ms=1200)
"""

from __future__ import annotations

import logging
import os
import re
import sys
import time
import uuid
from typing import Any

from app.core.config import get_settings

# ─── Sensitive field patterns ───────────────────────────────────────────────────

_SENSITIVE_PATTERNS: list[re.Pattern[str]] = [
    re.compile(r"(sk[-ABab]\w{20,})", re.IGNORECASE),
    re.compile(r"(Bearer\s+)([A-Za-z0-9_\-]+\.[A-Za-z0-9_\-]+\.[A-Za-z0-9_\-]+)"),
    re.compile(r"(api[_-]?key['\"]?\s*[:=]\s*['\"]?)([A-Za-z0-9_\-]{16,})", re.IGNORECASE),
    re.compile(r"(['\"]password['\"]\s*:\s*['\"])([^'\"]+)", re.IGNORECASE),
    re.compile(r"(authorization['\"]?\s*:\s*['\"]?)(Bearer\s+[^'\"\s]+)", re.IGNORECASE),
    re.compile(r"([\"'](?:receipt|purchase[_-]?token)[\"']\s*:\s*[\"'])([A-Za-z0-9_\-]{50,})", re.IGNORECASE),
    re.compile(r"(\"private_key\"\s*:\s*\")([^\"]+)", re.IGNORECASE),
]


def _redact(value: str) -> str:
    """Replace sensitive patterns with [REDACTED] in a string."""
    result = value
    for pattern in _SENSITIVE_PATTERNS:
        result = pattern.sub(r"\1[REDACTED]", result)
    return result


def _redact_dict(data: dict[str, Any]) -> dict[str, Any]:
    """Recursively redact sensitive fields in a dict."""
    sensitive_keys = {
        "api_key", "apikey", "apiKey", "secret", "secret_key",
        "token", "authorization", "bearer", "password", "private_key",
        "purchase_token", "receipt", "receipt_data", "raw_receipt",
    }
    result: dict[str, Any] = {}
    for k, v in data.items():
        if any(sk in k.lower() for sk in sensitive_keys):
            result[k] = "[REDACTED]"
        elif isinstance(v, dict):
            result[k] = _redact_dict(v)
        elif isinstance(v, str):
            result[k] = _redact(v)
        else:
            result[k] = v
    return result


# ─── Timing helper ──────────────────────────────────────────────────────────────

class Timer:
    """Context manager for timing blocks. Usage: with Timer() as t: ...; log.info("took", ms=t.ms)"""

    __slots__ = ("_start", "ms")

    def __init__(self) -> None:
        self._start: float = 0.0
        self.ms: float = 0.0

    def __enter__(self) -> "Timer":
        self._start = time.perf_counter()
        return self

    def __exit__(self, *_: Any) -> None:
        self.ms = (time.perf_counter() - self._start) * 1000.0


# ─── Logger factory ─────────────────────────────────────────────────────────────

_loggers: dict[str, Any] = {}
_structlog_available = False

try:
    import structlog
    HAS_STRUCTLOG = True
    _structlog_available = True
except ImportError:
    HAS_STRUCTLOG = False


class _StdLibLoggerWrapper:
    """
    Thin wrapper around stdlib Logger that supports the same `.info(...)` /
    `.warning(...)` / `.error(...)` interface as structlog.

    Passes all args/kwargs through to the underlying Logger.
    Redacts sensitive values before logging.
    """

    __slots__ = ("_logger", "_ctx")

    def __init__(self, logger: logging.Logger, ctx: dict[str, Any] | None = None) -> None:
        self._logger = logger
        self._ctx: dict[str, Any] = dict(ctx) if ctx else {}

    def bind(self, **ctx: Any) -> "_StdLibLoggerWrapper":
        """Return a new wrapper with additional context merged in."""
        merged = {**self._ctx, **ctx}
        return _StdLibLoggerWrapper(self._logger, merged)

    def _log(self, level: int, event: str, **kwargs: Any) -> None:
        safe_ctx = _redact_dict(self._ctx)
        safe_kwargs = _redact_dict(kwargs)
        parts = [event] if not safe_ctx else [event]
        for k, v in safe_ctx.items():
            if isinstance(v, (str, int, float, bool)) or v is None:
                parts.append(f"{k}={v}")
            else:
                parts.append(f"{k}={v!r}")
        for k, v in safe_kwargs.items():
            if isinstance(v, (str, int, float, bool)) or v is None:
                parts.append(f"{k}={v}")
            else:
                parts.append(f"{k}={v!r}")
        msg = " ".join(parts)
        self._logger.log(level, "%s", msg)

    def debug(self, event: str, **kwargs: Any) -> None:
        self._log(logging.DEBUG, event, **kwargs)

    def info(self, event: str, **kwargs: Any) -> None:
        self._log(logging.INFO, event, **kwargs)

    def warning(self, event: str, **kwargs: Any) -> None:
        self._log(logging.WARNING, event, **kwargs)

    def error(self, event: str, **kwargs: Any) -> None:
        self._log(logging.ERROR, event, **kwargs)

    def critical(self, event: str, **kwargs: Any) -> None:
        self._log(logging.CRITICAL, event, **kwargs)

    def exception(self, event: str, **kwargs: Any) -> None:
        self._log(logging.ERROR, event, **kwargs)


def get_logger(name: str, **ctx: Any) -> Any:
    """
    Return a logger bound to *name*.

    When structlog is installed and APP_ENV=production, returns a structlog
    logger with structured JSON output.  In development, returns a stdlib
    wrapper that formats messages readably.

    Extra keyword arguments are pre-bound as context fields so every
    subsequent log entry automatically carries them.
    """
    if name not in _loggers:
        settings = get_settings()
        if HAS_STRUCTLOG and settings.app_env == "production":
            _loggers[name] = structlog.get_logger(name)
        else:
            _loggers[name] = _StdLibLoggerWrapper(logging.getLogger(name))

    logger = _loggers[name]
    if ctx:
        return _StdLibLoggerWrapper(logging.getLogger(name), ctx)
    return logger


# ─── Setup ───────────────────────────────────────────────────────────────────────

def setup_logging() -> None:
    """
    Configure the root logger.

    Call once at application startup before any other modules are imported.

    Production (APP_ENV=production) + structlog installed:
      - structlog processes logs into structured JSON
      - Timestamps in ISO-8601 UTC
      - Stack trace rendering for errors

    Development:
      - Standard logging with colorized console handler
      - Configurable level via LOG_LEVEL env var (default INFO)
    """
    settings = get_settings()
    log_level = os.environ.get("LOG_LEVEL", "DEBUG" if settings.debug else "INFO").upper()

    root = logging.getLogger()
    root.setLevel(log_level)

    for h in list(root.handlers):
        root.removeHandler(h)

    handler = logging.StreamHandler(sys.stdout)
    handler.setLevel(log_level)

    if HAS_STRUCTLOG and settings.app_env == "production":
        _setup_structlog(handler, log_level)
    else:
        handler.setFormatter(
            logging.Formatter(
                fmt="%(asctime)s  %(levelname)-8s  %(name)s  %(message)s",
                datefmt="%H:%M:%S",
            )
        )

    root.addHandler(handler)
    root.setLevel(log_level)


def _setup_structlog(handler: logging.Handler, level: str) -> None:
    """Configure structlog for production JSON output."""
    import structlog

    processors = [
        structlog.contextvars.merge_contextvars,
        structlog.stdlib.add_log_level,
        structlog.stdlib.add_logger_name,
        structlog.stdlib.PositionalArgumentsFormatter(),
        structlog.processors.TimeStamper(fmt="isoZ", utc=True),
        structlog.processors.StackInfoRenderer(),
        structlog.processors.UnicodeDecoder(),
        _RedactProcessor(),
        structlog.processors.format_exc_info,
        structlog.processors.JSONRenderer(),
    ]

    structlog.configure(
        processors=processors,
        wrapper_class=structlog.stdlib.BoundLogger,
        context_class=dict,
        logger_factory=structlog.PrintLoggerFactory(),
        cache_logger_on_first_use=True,
    )

    handler.setFormatter(logging.Formatter("%(message)s"))


# ─── Custom structlog processor ────────────────────────────────────────────────

if HAS_STRUCTLOG:

    class _RedactProcessor:
        def __call__(
            self, _: Any, __: Any, event_dict: dict[str, Any],
        ) -> dict[str, Any]:
            return _redact_dict(event_dict)

else:

    class _RedactProcessor:
        def __call__(self, _: Any, __: Any, event_dict: dict[str, Any]) -> dict[str, Any]:
            return _redact_dict(event_dict)


# ─── Context variable helpers ──────────────────────────────────────────────────

def new_request_id() -> str:
    """Generate a fresh request ID."""
    return str(uuid.uuid4())


def new_job_id() -> str:
    """Generate a fresh job ID."""
    return str(uuid.uuid4())
