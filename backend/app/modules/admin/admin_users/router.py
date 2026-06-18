import uuid

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_session
from app.core.responses import success
from app.modules.admin.admin_users.schemas import (
    AdminAccountStatus,
    AdminUserCreateRequest,
    AdminUserListFilter,
    AdminUserUpdateRequest,
)
from app.modules.admin.admin_users.service import AdminAccountService
from app.modules.admin.dependencies import require_admin_permission
from app.modules.admin.models import AdminUser

router = APIRouter(prefix="/admin-users", tags=["admin-admin-users"])


@router.get("")
async def list_admin_users(
    keyword: str | None = Query(default=None),
    status: AdminAccountStatus | None = Query(default=None),
    role_id: uuid.UUID | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    _current_admin: AdminUser = Depends(require_admin_permission("admins:view")),
    session: AsyncSession = Depends(get_session),
) -> dict:
    filters = AdminUserListFilter(
        keyword=keyword,
        status=status,
        role_id=role_id,
        page=page,
        page_size=page_size,
    )
    result = await AdminAccountService(session).list_admin_users(filters)
    return success(result.model_dump())


@router.post("")
async def create_admin_user(
    data: AdminUserCreateRequest,
    request: Request,
    current_admin: AdminUser = Depends(require_admin_permission("admins:create")),
    session: AsyncSession = Depends(get_session),
) -> dict:
    result = await AdminAccountService(session).create_admin_user(
        data=data,
        admin=current_admin,
        request=request,
    )
    return success(result.model_dump())


@router.put("/{id}")
async def update_admin_user(
    id: uuid.UUID,
    data: AdminUserUpdateRequest,
    request: Request,
    current_admin: AdminUser = Depends(require_admin_permission("admins:update")),
    session: AsyncSession = Depends(get_session),
) -> dict:
    result = await AdminAccountService(session).update_admin_user(
        admin_user_id=id,
        data=data,
        admin=current_admin,
        request=request,
    )
    return success(result.model_dump())


@router.post("/{id}/disable")
async def disable_admin_user(
    id: uuid.UUID,
    request: Request,
    current_admin: AdminUser = Depends(require_admin_permission("admins:disable")),
    session: AsyncSession = Depends(get_session),
) -> dict:
    result = await AdminAccountService(session).disable_admin_user(
        admin_user_id=id,
        admin=current_admin,
        request=request,
    )
    return success(result.model_dump())