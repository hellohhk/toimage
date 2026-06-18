import uuid

from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_session
from app.core.responses import success
from app.modules.admin.dependencies import require_admin_permission
from app.modules.admin.models import AdminUser
from app.modules.admin.roles.schemas import (
    RoleCreateRequest,
    RolePermissionsUpdateRequest,
    RoleUpdateRequest,
)
from app.modules.admin.roles.service import AdminRoleService

router = APIRouter(prefix="/roles", tags=["admin-roles"])
permissions_router = APIRouter(prefix="/permissions", tags=["admin-permissions"])


@router.get("")
async def list_roles(
    _current_admin: AdminUser = Depends(require_admin_permission("roles:manage")),
    session: AsyncSession = Depends(get_session),
) -> dict:
    result = await AdminRoleService(session).list_roles()
    return success(result.model_dump())


@router.post("")
async def create_role(
    data: RoleCreateRequest,
    request: Request,
    current_admin: AdminUser = Depends(require_admin_permission("roles:manage")),
    session: AsyncSession = Depends(get_session),
) -> dict:
    result = await AdminRoleService(session).create_role(
        data=data,
        admin=current_admin,
        request=request,
    )
    return success(result.model_dump())


@router.put("/{id}")
async def update_role(
    id: uuid.UUID,
    data: RoleUpdateRequest,
    request: Request,
    current_admin: AdminUser = Depends(require_admin_permission("roles:manage")),
    session: AsyncSession = Depends(get_session),
) -> dict:
    result = await AdminRoleService(session).update_role(
        role_id=id,
        data=data,
        admin=current_admin,
        request=request,
    )
    return success(result.model_dump())


@permissions_router.get("")
async def list_permissions(
    _current_admin: AdminUser = Depends(require_admin_permission("roles:manage")),
    session: AsyncSession = Depends(get_session),
) -> dict:
    result = await AdminRoleService(session).list_permissions()
    return success(result.model_dump())


@router.put("/{id}/permissions")
async def update_role_permissions(
    id: uuid.UUID,
    data: RolePermissionsUpdateRequest,
    request: Request,
    current_admin: AdminUser = Depends(require_admin_permission("roles:manage")),
    session: AsyncSession = Depends(get_session),
) -> dict:
    result = await AdminRoleService(session).update_role_permissions(
        role_id=id,
        data=data,
        admin=current_admin,
        request=request,
    )
    return success(result.model_dump())