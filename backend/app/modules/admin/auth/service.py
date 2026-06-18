import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

import bcrypt
from fastapi import status
from jose import jwt
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import get_settings
from app.core.exceptions import AppException, INTERNAL_SERVER_ERROR
from app.core.security import ALGORITHM, TokenValidationError, decode_token
from app.modules.admin.auth.schemas import AdminLoginResponse, AdminProfile
from app.modules.admin.constants import ADMIN_DISABLED, ADMIN_UNAUTHORIZED
from app.modules.admin.models import AdminRole, AdminRolePermission, AdminUser

ADMIN_TOKEN_TYPE = "admin"
INVALID_ADMIN_CREDENTIALS_MESSAGE = "账号或密码错误"


def verify_admin_password(password: str, password_hash: str) -> bool:
    try:
        password_bytes = password.encode("utf-8")
        if len(password_bytes) > 72:
            return False
        return bcrypt.checkpw(password_bytes, password_hash.encode("utf-8"))
    except (TypeError, ValueError):
        return False


def create_admin_jwt(admin: AdminUser) -> str:
    settings = get_settings()
    if not settings.admin_jwt_secret:
        raise AppException(
            INTERNAL_SERVER_ERROR,
            "ADMIN_JWT_SECRET is not configured",
            status.HTTP_500_INTERNAL_SERVER_ERROR,
        )

    now = datetime.now(timezone.utc)
    payload: dict[str, Any] = {
        "sub": str(admin.id),
        "email": admin.email,
        "role_id": str(admin.role_id) if admin.role_id else None,
        "token_type": ADMIN_TOKEN_TYPE,
        "iat": now,
        "exp": now + timedelta(minutes=settings.admin_jwt_expire_minutes),
    }
    return jwt.encode(payload, settings.admin_jwt_secret, algorithm=ALGORITHM)


def decode_admin_jwt(token: str) -> dict[str, Any]:
    settings = get_settings()
    if not settings.admin_jwt_secret:
        raise TokenValidationError("ADMIN_JWT_SECRET is not configured")

    payload = decode_token(
        token,
        settings.admin_jwt_secret,
        require_type=ADMIN_TOKEN_TYPE,
    )
    if payload.get("sub") is None or payload.get("email") is None or "role_id" not in payload:
        raise TokenValidationError("Admin token missing required claims")
    return payload


def build_admin_profile(admin: AdminUser) -> AdminProfile:
    role = admin.role
    role_permissions = role.role_permissions if role else []
    permissions = sorted(
        {
            role_permission.permission.code
            for role_permission in role_permissions
            if role_permission.permission is not None
        }
    )

    return AdminProfile(
        id=str(admin.id),
        email=admin.email,
        nickname=admin.nickname,
        role=role.name if role else None,
        permissions=permissions,
    )


def _invalid_credentials() -> AppException:
    return AppException(
        ADMIN_UNAUTHORIZED,
        INVALID_ADMIN_CREDENTIALS_MESSAGE,
        status.HTTP_401_UNAUTHORIZED,
    )


def _admin_load_options():
    return selectinload(AdminUser.role).selectinload(
        AdminRole.role_permissions,
    ).selectinload(AdminRolePermission.permission)


class AdminAuthService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_admin_by_email(self, email: str) -> AdminUser | None:
        stmt = (
            select(AdminUser)
            .where(AdminUser.email == email.strip().lower())
            .options(_admin_load_options())
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_admin_by_id(self, admin_id: uuid.UUID) -> AdminUser | None:
        stmt = (
            select(AdminUser)
            .where(AdminUser.id == admin_id)
            .options(_admin_load_options())
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def login(self, email: str, password: str) -> AdminLoginResponse:
        admin = await self.get_admin_by_email(email)
        if admin is None or not verify_admin_password(password, admin.password_hash):
            raise _invalid_credentials()

        if admin.status != "active":
            raise AppException(
                ADMIN_DISABLED,
                "管理员账号不可用",
                status.HTTP_403_FORBIDDEN,
            )

        admin.last_login_at = datetime.now(timezone.utc)
        await self.session.flush()

        return AdminLoginResponse(
            access_token=create_admin_jwt(admin),
            admin=build_admin_profile(admin),
        )