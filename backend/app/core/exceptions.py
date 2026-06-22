from fastapi import HTTPException, status


class AppException(HTTPException):
    """Custom application exception with structured error code."""

    def __init__(
        self,
        code: str,
        message: str,
        status_code: int = status.HTTP_500_INTERNAL_SERVER_ERROR,
        extra: dict | None = None,
    ) -> None:
        self.code = code
        self.message = message
        self.extra = extra or {}
        detail = {"code": code, "message": message, **self.extra}
        super().__init__(status_code=status_code, detail=detail)


# ─── Error Code Constants ──────────────────────────────────────────────────────

# Authentication / Authorization
UNAUTHORIZED = "UNAUTHORIZED"
FORBIDDEN = "FORBIDDEN"
USER_UNAUTHORIZED = "USER_UNAUTHORIZED"
USER_DISABLED = "USER_DISABLED"

# Resource not found
ASSET_NOT_FOUND = "ASSET_NOT_FOUND"
JOB_NOT_FOUND = "JOB_NOT_FOUND"

# Request validation / business logic
INVALID_IMAGE_FORMAT = "INVALID_IMAGE_FORMAT"
INVALID_IMAGE_CONTENT = "INVALID_IMAGE_CONTENT"
IMAGE_METADATA_MISMATCH = "IMAGE_METADATA_MISMATCH"
INVALID_MASK_SIZE = "INVALID_MASK_SIZE"
INVALID_FILE_SIZE = "INVALID_FILE_SIZE"
INSUFFICIENT_CREDITS = "INSUFFICIENT_CREDITS"
SUBSCRIPTION_EXPIRED = "SUBSCRIPTION_EXPIRED"
USER_BANNED = "USER_BANNED"
FEATURE_DISABLED = "FEATURE_DISABLED"
ADMIN_LOGIN_RATE_LIMITED = "ADMIN_LOGIN_RATE_LIMITED"

# External service errors
OPENAI_API_ERROR = "OPENAI_API_ERROR"
OPENAI_RATE_LIMITED = "OPENAI_RATE_LIMITED"
OPENAI_TIMEOUT = "OPENAI_TIMEOUT"
R2_CONFIG_INVALID = "R2_CONFIG_INVALID"

# Payment
PAYMENT_VERIFY_FAILED = "PAYMENT_VERIFY_FAILED"

# Generic server error
INTERNAL_SERVER_ERROR = "INTERNAL_SERVER_ERROR"


# ─── Convenience Constructors ──────────────────────────────────────────────────

def unauthorized(message: str = "Authentication required") -> AppException:
    return AppException(UNAUTHORIZED, message, status.HTTP_401_UNAUTHORIZED)


def forbidden(message: str = "Permission denied") -> AppException:
    return AppException(FORBIDDEN, message, status.HTTP_403_FORBIDDEN)


def asset_not_found(asset_id: str | None = None) -> AppException:
    msg = f"Asset not found: {asset_id}" if asset_id else "Asset not found"
    return AppException(ASSET_NOT_FOUND, msg, status.HTTP_404_NOT_FOUND)


def job_not_found(job_id: str | None = None) -> AppException:
    msg = f"Job not found: {job_id}" if job_id else "Job not found"
    return AppException(JOB_NOT_FOUND, msg, status.HTTP_404_NOT_FOUND)


def invalid_image_format(supported: str = "PNG, JPEG, WebP") -> AppException:
    return AppException(
        INVALID_IMAGE_FORMAT,
        f"Unsupported image format. Supported: {supported}",
        status.HTTP_400_BAD_REQUEST,
    )


def invalid_mask_size() -> AppException:
    return AppException(
        INVALID_MASK_SIZE,
        "Mask dimensions must match the target image",
        status.HTTP_400_BAD_REQUEST,
    )


def insufficient_credits(current: float, required: float) -> AppException:
    return AppException(
        INSUFFICIENT_CREDITS,
        f"Insufficient credits: current={current}, required={required}",
        status.HTTP_402_PAYMENT_REQUIRED,
    )


def subscription_expired() -> AppException:
    return AppException(
        SUBSCRIPTION_EXPIRED,
        "Your subscription has expired. Please renew to continue.",
        status.HTTP_403_FORBIDDEN,
    )


def openai_api_error(detail: str = "OpenAI API request failed") -> AppException:
    return AppException(OPENAI_API_ERROR, detail, status.HTTP_502_BAD_GATEWAY)


def openai_timeout(detail: str = "OpenAI image model request timed out") -> AppException:
    return AppException(OPENAI_TIMEOUT, detail, status.HTTP_504_GATEWAY_TIMEOUT)


def openai_rate_limited(retry_after: int | None = None) -> AppException:
    msg = f"OpenAI rate limit exceeded{' — retry after ' + str(retry_after) + 's' if retry_after else ''}"
    return AppException(OPENAI_RATE_LIMITED, msg, status.HTTP_429_TOO_MANY_REQUESTS)


def payment_verify_failed(reason: str = "Verification failed") -> AppException:
    return AppException(PAYMENT_VERIFY_FAILED, reason, status.HTTP_400_BAD_REQUEST)


def internal_error(detail: str = "Internal server error") -> AppException:
    return AppException(INTERNAL_SERVER_ERROR, detail, status.HTTP_500_INTERNAL_SERVER_ERROR)
