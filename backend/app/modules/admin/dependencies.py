import uuid
from collections.abc import Callable

from fastapi import Depends, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.database import AsyncSessionLocal
from app.core.dependencies import get_session
from app.core.exceptions import AppException
from app.core.security import TokenValidationError
from app.modules.admin.auth.service import decode_admin_jwt
from app.modules.admin.constants import (
    ADMIN_DISABLED,
    ADMIN_FORBIDDEN,
    ADMIN_UNAUTHORIZED,
    SUPER_ADMIN_ROLE_NAME,
)
from app.modules.admin.models import AdminPermission, AdminRole, AdminRolePermission, AdminUser

admin_security = HTTPBearer(auto_error=False)


def admin_unauthorized(message: str = "Admin authentication required") -> AppException:
    return AppException(ADMIN_UNAUTHORIZED, message, status.HTTP_401_UNAUTHORIZED)


def admin_forbidden(message: str = "Admin permission denied") -> AppException:
    return AppException(ADMIN_FORBIDDEN, message, status.HTTP_403_FORBIDDEN)


def admin_disabled(message: str = "Admin account disabled") -> AppException:
    return AppException(ADMIN_DISABLED, message, status.HTTP_403_FORBIDDEN)


def _admin_load_options():
    return selectinload(AdminUser.role).selectinload(
        AdminRole.role_permissions,
    ).selectinload(AdminRolePermission.permission)


async def _load_admin(session: AsyncSession, admin_id: uuid.UUID) -> AdminUser | None:
    stmt = (
        select(AdminUser)
        .where(AdminUser.id == admin_id)
        .options(_admin_load_options())
    )
    result = await session.execute(stmt)
    return result.scalar_one_or_none()


def _is_super_admin(admin: AdminUser) -> bool:
    role = admin.role
    return role is not None and role.name == SUPER_ADMIN_ROLE_NAME


async def get_current_admin(
    credentials: HTTPAuthorizationCredentials | None = Depends(admin_security),
    session: AsyncSession = Depends(get_session),
) -> AdminUser:
    if credentials is None:
        raise admin_unauthorized()

    try:
        payload = decode_admin_jwt(credentials.credentials)
        admin_id = uuid.UUID(str(payload["sub"]))
    except TokenValidationError as exc:
        raise admin_unauthorized("Invalid admin token") from exc
    except (JWTError, ValueError, KeyError) as exc:
        raise admin_unauthorized("Invalid admin token") from exc

    admin = await _load_admin(session, admin_id)
    if admin is None:
        raise admin_unauthorized("Invalid admin token")
    if admin.status != "active":
        raise admin_disabled()

    return admin


async def get_admin_permissions(
    admin_user_id: uuid.UUID,
    session: AsyncSession | None = None,
) -> set[str]:
    if session is None:
        async with AsyncSessionLocal() as standalone_session:
            return await get_admin_permissions(admin_user_id, standalone_session)

    admin = await _load_admin(session, admin_user_id)
    if admin is None:
        raise admin_unauthorized("Invalid admin token")
    if admin.status != "active":
        raise admin_disabled()

    if _is_super_admin(admin):
        result = await session.execute(select(AdminPermission.code))
        return set(result.scalars().all())

    role = admin.role
    if role is None:
        return set()

    return {
        role_permission.permission.code
        for role_permission in role.role_permissions
        if role_permission.permission is not None
    }


def require_admin_permission(permission_code: str) -> Callable[..., AdminUser]:
    async def dependency(
        admin: AdminUser = Depends(get_current_admin),
        session: AsyncSession = Depends(get_session),
    ) -> AdminUser:
        if _is_super_admin(admin):
            return admin

        permissions = await get_admin_permissions(admin.id, session)
        if permission_code not in permissions:
            raise admin_forbidden()

        return admin

    return dependency


def require_admin_any_permission(permission_codes: set[str] | list[str] | tuple[str, ...]) -> Callable[..., AdminUser]:
    required = set(permission_codes)

    async def dependency(
        admin: AdminUser = Depends(get_current_admin),
        session: AsyncSession = Depends(get_session),
    ) -> AdminUser:
        if _is_super_admin(admin):
            return admin

        permissions = await get_admin_permissions(admin.id, session)
        if not required.intersection(permissions):
            raise admin_forbidden()

        return admin

    return dependency
