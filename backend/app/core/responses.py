from typing import Any, Generic, TypeVar

from pydantic import BaseModel, ConfigDict

T = TypeVar("T")


class ErrorDetail(BaseModel):
    """Error payload embedded in failed responses."""

    model_config = ConfigDict(extra="forbid")

    code: str
    message: str


class SuccessResponse(BaseModel, Generic[T]):
    """Unified success response — wraps all successful API data."""

    model_config = ConfigDict(extra="forbid")

    success: bool = True
    data: T


class ErrorResponse(BaseModel):
    """Unified error response — returned for all failures."""

    model_config = ConfigDict(extra="forbid")

    success: bool = False
    error: ErrorDetail


# ─── Constructor Helpers ───────────────────────────────────────────────────────

Success: type[SuccessResponse[Any]] = SuccessResponse[Any]
Error: type[ErrorResponse] = ErrorResponse


def success(data: Any) -> dict[str, Any]:
    """Build a success response dict without the Generic wrapper."""
    return SuccessResponse[Any](success=True, data=data).model_dump()


def fail(code: str, message: str) -> dict[str, Any]:
    """Build an error response dict."""
    return ErrorResponse(
        success=False,
        error=ErrorDetail(code=code, message=message),
    ).model_dump()
