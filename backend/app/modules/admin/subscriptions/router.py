import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_session
from app.core.responses import success
from app.modules.admin.dependencies import require_admin_permission
from app.modules.admin.models import AdminUser
from app.modules.admin.subscriptions.schemas import (
    AdminSubscriptionListFilter,
    SubscriptionPlatform,
    SubscriptionStatus,
)
from app.modules.admin.subscriptions.service import AdminSubscriptionService

router = APIRouter(prefix="/subscriptions", tags=["admin-subscriptions"])


@router.get("")
async def list_subscriptions(
    platform: SubscriptionPlatform | None = Query(default=None),
    product_id: str | None = Query(default=None),
    user_id: uuid.UUID | None = Query(default=None),
    status: SubscriptionStatus | None = Query(default=None),
    created_at_start: datetime | None = Query(default=None),
    created_at_end: datetime | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    _current_admin: AdminUser = Depends(require_admin_permission("subscriptions:view")),
    session: AsyncSession = Depends(get_session),
) -> dict:
    filters = AdminSubscriptionListFilter(
        platform=platform,
        product_id=product_id,
        user_id=user_id,
        status=status,
        created_at_start=created_at_start,
        created_at_end=created_at_end,
        page=page,
        page_size=page_size,
    )
    result = await AdminSubscriptionService(session).list_subscriptions(filters)
    return success(result.model_dump())


@router.get("/{subscription_id}")
async def get_subscription_detail(
    subscription_id: uuid.UUID,
    _current_admin: AdminUser = Depends(require_admin_permission("subscriptions:view")),
    session: AsyncSession = Depends(get_session),
) -> dict:
    result = await AdminSubscriptionService(session).get_subscription_detail(subscription_id)
    return success(result.model_dump())