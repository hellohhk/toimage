import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_session
from app.core.responses import success
from app.modules.admin.dependencies import require_admin_permission
from app.modules.admin.models import AdminUser
from app.modules.admin.users.schemas import (
    AdminUserListFilter,
    UserAdjustCreditsRequest,
    UserBanRequest,
    UserUnbanRequest,
)
from app.modules.admin.users.service import AdminUserService

router = APIRouter(prefix="/users", tags=["admin-users"])


@router.get("")
async def list_users(
    keyword: str | None = Query(default=None),
    is_banned: bool | None = Query(default=None),
    has_subscription: bool | None = Query(default=None),
    created_at_start: datetime | None = Query(default=None),
    created_at_end: datetime | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    _current_admin: AdminUser = Depends(require_admin_permission("users:view")),
    session: AsyncSession = Depends(get_session),
) -> dict:
    filters = AdminUserListFilter(
        keyword=keyword,
        is_banned=is_banned,
        has_subscription=has_subscription,
        created_at_start=created_at_start,
        created_at_end=created_at_end,
        page=page,
        page_size=page_size,
    )
    result = await AdminUserService(session).list_users(filters)
    return success(result.model_dump())


@router.get("/{user_id}")
async def get_user_detail(
    user_id: uuid.UUID,
    _current_admin: AdminUser = Depends(require_admin_permission("users:view")),
    session: AsyncSession = Depends(get_session),
) -> dict:
    result = await AdminUserService(session).get_user_detail(user_id)
    return success(result.model_dump())


@router.post("/{user_id}/ban")
async def ban_user(
    user_id: uuid.UUID,
    payload: UserBanRequest,
    request: Request,
    current_admin: AdminUser = Depends(require_admin_permission("users:ban")),
    session: AsyncSession = Depends(get_session),
) -> dict:
    result = await AdminUserService(session).ban_user(
        user_id=user_id,
        admin=current_admin,
        reason=payload.reason,
        banned_until=payload.banned_until,
        request=request,
    )
    return success(result.model_dump())


@router.post("/{user_id}/unban")
async def unban_user(
    user_id: uuid.UUID,
    payload: UserUnbanRequest,
    request: Request,
    current_admin: AdminUser = Depends(require_admin_permission("users:unban")),
    session: AsyncSession = Depends(get_session),
) -> dict:
    result = await AdminUserService(session).unban_user(
        user_id=user_id,
        admin=current_admin,
        reason=payload.reason,
        request=request,
    )
    return success(result.model_dump())


@router.post("/{user_id}/adjust-credits")
async def adjust_user_credits(
    user_id: uuid.UUID,
    payload: UserAdjustCreditsRequest,
    request: Request,
    current_admin: AdminUser = Depends(require_admin_permission("credits:adjust")),
    session: AsyncSession = Depends(get_session),
) -> dict:
    result = await AdminUserService(session).adjust_credits(
        user_id=user_id,
        admin=current_admin,
        amount=payload.amount,
        reason=payload.reason,
        idempotency_key=payload.idempotency_key,
        request=request,
    )
    return success(result.model_dump())


@router.get("/{user_id}/jobs")
async def list_user_jobs(
    user_id: uuid.UUID,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    _current_admin: AdminUser = Depends(require_admin_permission("users:view")),
    session: AsyncSession = Depends(get_session),
) -> dict:
    result = await AdminUserService(session).list_user_jobs(
        user_id,
        page=page,
        page_size=page_size,
    )
    return success(result.model_dump())


@router.get("/{user_id}/transactions")
async def list_user_transactions(
    user_id: uuid.UUID,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    _current_admin: AdminUser = Depends(require_admin_permission("users:view")),
    session: AsyncSession = Depends(get_session),
) -> dict:
    result = await AdminUserService(session).list_user_transactions(
        user_id,
        page=page,
        page_size=page_size,
    )
    return success(result.model_dump())