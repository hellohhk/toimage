"""
FastAPI middleware for request lifecycle management.

Provides:
  1. Request ID — injected into every request/response
  2. Structured request logging — method, path, status, duration, user agent
  3. Contextvars propagation — makes request_id available to any async code
     within the request lifecycle without passing it explicitly.
"""

from __future__ import annotations

import re
import time
import uuid
from contextvars import ContextVar
from typing import Callable

from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import Response, JSONResponse

from app.core.logging import get_logger, _redact_dict

# ─── Context variables ─────────────────────────────────────────────────────────

# Request-scoped context.  Set by middleware; readable anywhere in the call stack.
request_id_var: ContextVar[str] = ContextVar("request_id", default="")


def get_request_id() -> str:
    """Read the current request ID from context, or empty string if not set."""
    return request_id_var.get()


# ─── Request logging middleware ─────────────────────────────────────────────────

_SENSITIVE_HEADERS = frozenset({
    "authorization", "cookie", "x-api-key",
    "x-auth-token", "x-csrf-token",
})


class RequestLoggingMiddleware(BaseHTTPMiddleware):
    """
    Middleware that:
      - Generates (or propagates via X-Request-ID header) a request ID.
      - Logs each request at INFO level on completion.
      - Sets ``request_id_var`` so any downstream code can read it.

    The request ID is returned in the ``X-Request-ID`` response header.
    """

    async def dispatch(
        self, request: Request, call_next: RequestResponseEndpoint,
    ) -> Response:
        # ── Acquire request ID ───────────────────────────────────────────────
        request_id = (
            request.headers.get("x-request-id")
            or request.headers.get("x-correlation-id")
            or str(uuid.uuid4())
        )

        # Set context variable so any code in the call stack can read it
        token = request_id_var.set(request_id)
        start_time = time.perf_counter()

        # ── Call downstream handler ──────────────────────────────────────────
        try:
            response = await call_next(request)
        except Exception:
            # Unhandled exception — log before re-raising so the log line appears
            # even if the exception escapes.
            duration_ms = (time.perf_counter() - start_time) * 1000
            log = get_logger("http", request_id=request_id)
            log.error(
                "request_failed",
                method=request.method,
                path=_redact_path(request.url.path),
                status_code=500,
                duration_ms=round(duration_ms, 1),
                client_ip=_client_ip(request),
            )
            raise
        finally:
            request_id_var.reset(token)

        # ── Post-processing ────────────────────────────────────────────────
        duration_ms = (time.perf_counter() - start_time) * 1000

        log = get_logger("http", request_id=request_id)
        log_fields = {
            "method": request.method,
            "path": _redact_path(request.url.path),
            "status_code": response.status_code,
            "duration_ms": round(duration_ms, 1),
            "client_ip": _client_ip(request),
            "user_agent": request.headers.get("user-agent", ""),
        }

        if response.status_code >= 500:
            log.error("request_complete", **log_fields)
        elif response.status_code >= 400:
            log.warning("request_complete", **log_fields)
        else:
            log.info("request_complete", **log_fields)

        # Inject request ID into response headers
        response.headers["X-Request-ID"] = request_id
        return response


# ─── Helpers ───────────────────────────────────────────────────────────────────

def _client_ip(request: Request) -> str:
    """Best-effort client IP, checking common proxy headers."""
    return (
        request.headers.get("x-forwarded-for", "").split(",")[0].strip()
        or request.headers.get("x-real-ip", "")
        or request.client.host if request.client else "unknown"
    )


_REDACTED_PATH_PATTERNS = re.compile(r"/v\d+/billing/(?:ios|android)/verify$")


def _redact_path(path: str) -> str:
    """
    Return the path with sensitive segments replaced.

    Billing verify paths are not redacted (the product_id is not secret),
    but query strings are always stripped.
    """
    # Strip query string
    return path.split("?")[0]
