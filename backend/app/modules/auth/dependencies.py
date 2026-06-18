from __future__ import annotations

import uuid

from fastapi import Depends, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import AsyncSessionLocal
from app.core.exceptions import AppException, USER_BANNED, USER_DISABLED, USER_UNAUTHORIZED
from app.core.security import TokenValidationError
from app.modules.auth.security import decode_user_access_token
from app.modules.users.models import User

user_security = HTTPBearer(auto_error=False)


async def get_session() -> AsyncSession:
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


def user_unauthorized(message: str = "User authentication required") -> AppException:
    return AppException(USER_UNAUTHORIZED, message, status.HTTP_401_UNAUTHORIZED)


def user_disabled(message: str = "User account disabled") -> AppException:
    return AppException(USER_DISABLED, message, status.HTTP_403_FORBIDDEN)


def user_banned(message: str = "User account banned") -> AppException:
    return AppException(USER_BANNED, message, status.HTTP_403_FORBIDDEN)


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(user_security),
    session: AsyncSession = Depends(get_session),
) -> User:
    if credentials is None:
        raise user_unauthorized()

    try:
        payload = decode_user_access_token(credentials.credentials)
        user_id = uuid.UUID(str(payload["sub"]))
    except TokenValidationError as exc:
        raise user_unauthorized("Invalid user token") from exc
    except (JWTError, ValueError, KeyError) as exc:
        raise user_unauthorized("Invalid user token") from exc

    user = await session.get(User, user_id)
    if user is None or user.status == "deleted":
        raise user_unauthorized("User not found")
    return user


async def require_active_user(
    user: User = Depends(get_current_user),
) -> User:
    if user.status == "disabled":
        raise user_disabled()
    if user.status == "banned":
        raise user_banned()
    if user.status != "active":
        raise user_unauthorized("User is not active")
    return user


async def get_current_user_id(
    user: User = Depends(require_active_user),
) -> uuid.UUID:
    return user.id


async def get_optional_user_id(
    credentials: HTTPAuthorizationCredentials | None = Depends(user_security),
    session: AsyncSession = Depends(get_session),
) -> str | None:
    if credentials is None:
        return None
    try:
        payload = decode_user_access_token(credentials.credentials)
        user_id = uuid.UUID(str(payload["sub"]))
        user = await session.get(User, user_id)
    except (TokenValidationError, JWTError, ValueError, KeyError):
        return None
    if user is None or user.status != "active":
        return None
    return str(user.id)