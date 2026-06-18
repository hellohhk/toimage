import uuid

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_session
from app.core.responses import success
from app.modules.admin.announcements.schemas import (
    AdminAnnouncementCreateRequest,
    AdminAnnouncementListFilter,
    AdminAnnouncementUpdateRequest,
    AnnouncementPlatform,
)
from app.modules.admin.announcements.service import AdminAnnouncementService
from app.modules.admin.dependencies import require_admin_permission
from app.modules.admin.models import AdminUser

router = APIRouter(prefix="/announcements", tags=["admin-announcements"])


@router.get("")
async def list_announcements(
    platform: AnnouncementPlatform | None = Query(default=None),
    enabled: bool | None = Query(default=None),
    keyword: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    _current_admin: AdminUser = Depends(require_admin_permission("announcements:view")),
    session: AsyncSession = Depends(get_session),
) -> dict:
    filters = AdminAnnouncementListFilter(
        platform=platform,
        enabled=enabled,
        keyword=keyword,
        page=page,
        page_size=page_size,
    )
    result = await AdminAnnouncementService(session).list_announcements(filters)
    return success(result.model_dump())


@router.post("")
async def create_announcement(
    data: AdminAnnouncementCreateRequest,
    request: Request,
    current_admin: AdminUser = Depends(require_admin_permission("announcements:create")),
    session: AsyncSession = Depends(get_session),
) -> dict:
    result = await AdminAnnouncementService(session).create_announcement(
        data=data,
        admin=current_admin,
        request=request,
    )
    return success(result.model_dump())


@router.put("/{id}")
async def update_announcement(
    id: uuid.UUID,
    data: AdminAnnouncementUpdateRequest,
    request: Request,
    current_admin: AdminUser = Depends(require_admin_permission("announcements:update")),
    session: AsyncSession = Depends(get_session),
) -> dict:
    result = await AdminAnnouncementService(session).update_announcement(
        announcement_id=id,
        data=data,
        admin=current_admin,
        request=request,
    )
    return success(result.model_dump())


@router.delete("/{id}")
async def delete_announcement(
    id: uuid.UUID,
    request: Request,
    current_admin: AdminUser = Depends(require_admin_permission("announcements:delete")),
    session: AsyncSession = Depends(get_session),
) -> dict:
    result = await AdminAnnouncementService(session).delete_announcement(
        announcement_id=id,
        admin=current_admin,
        request=request,
    )
    return success(result.model_dump())


@router.post("/{id}/enable")
async def enable_announcement(
    id: uuid.UUID,
    request: Request,
    current_admin: AdminUser = Depends(require_admin_permission("announcements:update")),
    session: AsyncSession = Depends(get_session),
) -> dict:
    result = await AdminAnnouncementService(session).enable_announcement(
        announcement_id=id,
        admin=current_admin,
        request=request,
    )
    return success(result.model_dump())


@router.post("/{id}/disable")
async def disable_announcement(
    id: uuid.UUID,
    request: Request,
    current_admin: AdminUser = Depends(require_admin_permission("announcements:update")),
    session: AsyncSession = Depends(get_session),
) -> dict:
    result = await AdminAnnouncementService(session).disable_announcement(
        announcement_id=id,
        admin=current_admin,
        request=request,
    )
    return success(result.model_dump())