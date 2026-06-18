import uuid
from datetime import datetime

from fastapi import APIRouter, Body, Depends, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_session
from app.core.responses import success
from app.modules.admin.assets.schemas import (
    AdminAssetDeleteRequest,
    AdminAssetListFilter,
    AdminAssetType,
)
from app.modules.admin.assets.service import AdminAssetService
from app.modules.admin.dependencies import require_admin_permission
from app.modules.admin.models import AdminUser

router = APIRouter(prefix="/assets", tags=["admin-assets"])


@router.get("")
async def list_assets(
    type: AdminAssetType | None = Query(default=None),
    user_id: uuid.UUID | None = Query(default=None),
    job_id: uuid.UUID | None = Query(default=None),
    mime_type: str | None = Query(default=None),
    created_at_start: datetime | None = Query(default=None),
    created_at_end: datetime | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    _current_admin: AdminUser = Depends(require_admin_permission("assets:view")),
    session: AsyncSession = Depends(get_session),
) -> dict:
    filters = AdminAssetListFilter(
        type=type,
        user_id=user_id,
        job_id=job_id,
        mime_type=mime_type,
        created_at_start=created_at_start,
        created_at_end=created_at_end,
        page=page,
        page_size=page_size,
    )
    result = await AdminAssetService(session).list_assets(filters)
    return success(result.model_dump())


@router.get("/{asset_id}")
async def get_asset_detail(
    asset_id: uuid.UUID,
    _current_admin: AdminUser = Depends(require_admin_permission("assets:view")),
    session: AsyncSession = Depends(get_session),
) -> dict:
    result = await AdminAssetService(session).get_asset_detail(asset_id)
    return success(result.model_dump())


@router.delete("/{asset_id}")
async def delete_asset(
    asset_id: uuid.UUID,
    request: Request,
    payload: AdminAssetDeleteRequest | None = Body(default=None),
    current_admin: AdminUser = Depends(require_admin_permission("assets:delete")),
    session: AsyncSession = Depends(get_session),
) -> dict:
    result = await AdminAssetService(session).delete_asset(
        asset_id=asset_id,
        admin=current_admin,
        reason=payload.reason if payload else None,
        request=request,
    )
    return success(result.model_dump())