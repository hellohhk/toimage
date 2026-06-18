import uuid

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_session
from app.core.responses import success
from app.modules.admin.dependencies import require_admin_permission
from app.modules.admin.models import AdminUser
from app.modules.admin.style_presets.schemas import (
    AdminStylePresetCreateRequest,
    AdminStylePresetListFilter,
    AdminStylePresetUpdateRequest,
)
from app.modules.admin.style_presets.service import AdminStylePresetService

router = APIRouter(prefix="/style-presets", tags=["admin-style-presets"])


@router.get("")
async def list_style_presets(
    enabled: bool | None = Query(default=None),
    keyword: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    _current_admin: AdminUser = Depends(require_admin_permission("style_presets:view")),
    session: AsyncSession = Depends(get_session),
) -> dict:
    filters = AdminStylePresetListFilter(
        enabled=enabled,
        keyword=keyword,
        page=page,
        page_size=page_size,
    )
    result = await AdminStylePresetService(session).list_style_presets(filters)
    return success(result.model_dump())


@router.post("")
async def create_style_preset(
    data: AdminStylePresetCreateRequest,
    request: Request,
    current_admin: AdminUser = Depends(require_admin_permission("style_presets:create")),
    session: AsyncSession = Depends(get_session),
) -> dict:
    result = await AdminStylePresetService(session).create_style_preset(
        data=data,
        admin=current_admin,
        request=request,
    )
    return success(result.model_dump())


@router.put("/{id}")
async def update_style_preset(
    id: uuid.UUID,
    data: AdminStylePresetUpdateRequest,
    request: Request,
    current_admin: AdminUser = Depends(require_admin_permission("style_presets:update")),
    session: AsyncSession = Depends(get_session),
) -> dict:
    result = await AdminStylePresetService(session).update_style_preset(
        preset_id=id,
        data=data,
        admin=current_admin,
        request=request,
    )
    return success(result.model_dump())


@router.delete("/{id}")
async def delete_style_preset(
    id: uuid.UUID,
    request: Request,
    current_admin: AdminUser = Depends(require_admin_permission("style_presets:delete")),
    session: AsyncSession = Depends(get_session),
) -> dict:
    result = await AdminStylePresetService(session).delete_style_preset(
        preset_id=id,
        admin=current_admin,
        request=request,
    )
    return success(result.model_dump())


@router.post("/{id}/enable")
async def enable_style_preset(
    id: uuid.UUID,
    request: Request,
    current_admin: AdminUser = Depends(require_admin_permission("style_presets:update")),
    session: AsyncSession = Depends(get_session),
) -> dict:
    result = await AdminStylePresetService(session).enable_style_preset(
        preset_id=id,
        admin=current_admin,
        request=request,
    )
    return success(result.model_dump())


@router.post("/{id}/disable")
async def disable_style_preset(
    id: uuid.UUID,
    request: Request,
    current_admin: AdminUser = Depends(require_admin_permission("style_presets:update")),
    session: AsyncSession = Depends(get_session),
) -> dict:
    result = await AdminStylePresetService(session).disable_style_preset(
        preset_id=id,
        admin=current_admin,
        request=request,
    )
    return success(result.model_dump())