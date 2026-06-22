"""
FastAPI exception handlers — map application exceptions to structured JSON responses.

All handlers log via the centralized structured logger so every error
includes request_id, error code, and stack trace context.
"""

from __future__ import annotations

import traceback
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import ValidationError

from app.core.exceptions import AppException, INTERNAL_SERVER_ERROR
from app.core.logging import get_logger
from app.core.middleware import get_request_id

log = get_logger(__name__)


# ─── AppException ─────────────────────────────────────────────────────────────

async def app_exception_handler(
    request: Request, exc: AppException,
) -> JSONResponse:
    """Handle structured application exceptions — maps to specific HTTP codes."""
    req_id = get_request_id()
    log.warning(
        "app_exception",
        error_code=exc.code,
        error_message=exc.message,
        status_code=exc.status_code,
        path=request.url.path,
        method=request.method,
        request_id=req_id,
    )
    headers = {"X-Request-ID": req_id} if req_id else {}
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "success": False,
            "error": {
                "code": exc.code,
                "message": exc.message,
                "request_id": req_id,
                **exc.extra,
            },
        },
        headers=headers,
    )


# ─── Validation errors ─────────────────────────────────────────────────────────

async def validation_exception_handler(
    request: Request, exc: RequestValidationError,
) -> JSONResponse:
    """Handle FastAPI / Pydantic request validation failures (422)."""
    req_id = get_request_id()
    errors = exc.errors()
    messages = "; ".join(
        f"{'.'.join(str(p) for p in e['loc'])}: {e['msg']}"
        for e in errors
    )
    log.warning(
        "validation_error",
        path=request.url.path,
        method=request.method,
        error_count=len(errors),
        request_id=req_id,
    )
    headers = {"X-Request-ID": req_id} if req_id else {}
    return JSONResponse(
        status_code=422,
        content={
            "success": False,
            "error": {
                "code": "VALIDATION_ERROR",
                "message": messages,
                "request_id": req_id,
            },
        },
        headers=headers,
    )


async def pydantic_validation_handler(
    request: Request, exc: ValidationError,
) -> JSONResponse:
    """Handle Pydantic model validation errors from data classes (422)."""
    req_id = get_request_id()
    errors = exc.errors()
    messages = "; ".join(
        f"{'.'.join(str(p) for p in e['loc'])}: {e['msg']}"
        for e in errors
    )
    log.warning(
        "pydantic_validation_error",
        path=request.url.path,
        method=request.method,
        error_count=len(errors),
        request_id=req_id,
    )
    headers = {"X-Request-ID": req_id} if req_id else {}
    return JSONResponse(
        status_code=422,
        content={
            "success": False,
            "error": {
                "code": "VALIDATION_ERROR",
                "message": messages,
                "request_id": req_id,
            },
        },
        headers=headers,
    )


# ─── Unhandled exceptions ────────────────────────────────────────────────────

async def generic_exception_handler(
    request: Request, exc: Exception,
) -> JSONResponse:
    """Catch-all handler — logs full stack trace and returns a sanitised 500."""
    req_id = get_request_id()
    exc_type = type(exc).__name__
    exc_msg = str(exc)

    tb_lines = [
        f"{f.filename}:{f.lineno} in {f.name}"
        for f in traceback.extract_tb(exc.__traceback__)
        if "app/" in f.filename
    ]

    log.error(
        "unhandled_exception",
        error_type=exc_type,
        error_message=exc_msg,
        path=request.url.path,
        method=request.method,
        request_id=req_id,
        stacktrace=tb_lines[-5:],
    )

    headers = {"X-Request-ID": req_id} if req_id else {}
    return JSONResponse(
        status_code=500,
        content={
            "success": False,
            "error": {
                "code": INTERNAL_SERVER_ERROR,
                "message": "An unexpected error occurred. Please try again later.",
                "request_id": req_id,
            },
        },
        headers=headers,
    )


# ─── Registration ───────────────────────────────────────────────────────────────

def register_exception_handlers(app: FastAPI) -> None:
    """Attach all exception handlers to the FastAPI app."""
    app.add_exception_handler(AppException, app_exception_handler)
    app.add_exception_handler(RequestValidationError, validation_exception_handler)
    app.add_exception_handler(ValidationError, pydantic_validation_handler)
    app.add_exception_handler(Exception, generic_exception_handler)
