from __future__ import annotations

import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any

import bcrypt
from fastapi import status
from jose import jwt

from app.core.config import get_settings
from app.core.exceptions import AppException, INTERNAL_SERVER_ERROR
from app.core.security import ALGORITHM, TokenValidationError, decode_token
from app.modules.users.models import User

USER_TOKEN_TYPE = "user"
_MAX_BCRYPT_PASSWORD_BYTES = 72


def hash_password(password: str) -> str:
    password_bytes = password.encode("utf-8")
    if len(password_bytes) > _MAX_BCRYPT_PASSWORD_BYTES:
        raise ValueError("Password is too long")
    return bcrypt.hashpw(password_bytes, bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    try:
        password_bytes = password.encode("utf-8")
        if len(password_bytes) > _MAX_BCRYPT_PASSWORD_BYTES:
            return False
        return bcrypt.checkpw(password_bytes, password_hash.encode("utf-8"))
    except (AttributeError, TypeError, ValueError):
        return False


def _require_user_jwt_secret() -> str:
    settings = get_settings()
    if not settings.user_jwt_secret:
        raise AppException(
            INTERNAL_SERVER_ERROR,
            "USER_JWT_SECRET is not configured",
            status.HTTP_500_INTERNAL_SERVER_ERROR,
        )
    return settings.user_jwt_secret


def create_user_access_token(user: User) -> str:
    settings = get_settings()
    now = datetime.now(timezone.utc)
    payload: dict[str, Any] = {
        "sub": str(user.id),
        "token_type": USER_TOKEN_TYPE,
        "email": user.email,
        "phone": user.phone,
        "iat": now,
        "exp": now + timedelta(minutes=settings.user_access_token_expire_minutes),
    }
    return jwt.encode(payload, _require_user_jwt_secret(), algorithm=ALGORITHM)


def decode_user_access_token(token: str) -> dict[str, Any]:
    payload = decode_token(
        token,
        _require_user_jwt_secret(),
        require_type=USER_TOKEN_TYPE,
    )
    if payload.get("sub") is None:
        raise TokenValidationError("User token missing subject")
    return payload


def generate_refresh_token() -> str:
    return secrets.token_urlsafe(48)


def hash_refresh_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def generate_code(length: int = 6) -> str:
    if length < 4 or length > 12:
        raise ValueError("Code length must be between 4 and 12")
    upper_bound = 10 ** length
    return f"{secrets.randbelow(upper_bound):0{length}d}"


def hash_code(code: str) -> str:
    return hashlib.sha256(code.encode("utf-8")).hexdigest()


def verify_code(code: str, code_hash: str) -> bool:
    return hmac.compare_digest(hash_code(code), code_hash)