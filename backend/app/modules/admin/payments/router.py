import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_session
from app.core.responses import success
from app.modules.admin.dependencies import require_admin_permission
from app.modules.admin.models import AdminUser
from app.modules.admin.payments.schemas import AdminPaymentListFilter, PaymentPlatform
from app.modules.admin.payments.service import AdminPaymentService

router = APIRouter(prefix="/payments", tags=["admin-payments"])


@router.get("")
async def list_payments(
    platform: PaymentPlatform | None = Query(default=None),
    product_id: str | None = Query(default=None),
    user_id: uuid.UUID | None = Query(default=None),
    verified: bool | None = Query(default=None),
    transaction_id: str | None = Query(default=None),
    order_id: str | None = Query(default=None),
    created_at_start: datetime | None = Query(default=None),
    created_at_end: datetime | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    _current_admin: AdminUser = Depends(require_admin_permission("payments:view")),
    session: AsyncSession = Depends(get_session),
) -> dict:
    filters = AdminPaymentListFilter(
        platform=platform,
        product_id=product_id,
        user_id=user_id,
        verified=verified,
        transaction_id=transaction_id,
        order_id=order_id,
        created_at_start=created_at_start,
        created_at_end=created_at_end,
        page=page,
        page_size=page_size,
    )
    result = await AdminPaymentService(session).list_payments(filters)
    return success(result.model_dump())


@router.get("/{payment_id}")
async def get_payment_detail(
    payment_id: uuid.UUID,
    _current_admin: AdminUser = Depends(require_admin_permission("payments:view")),
    session: AsyncSession = Depends(get_session),
) -> dict:
    result = await AdminPaymentService(session).get_payment_detail(payment_id)
    return success(result.model_dump())


@router.post("/{payment_id}/recheck")
async def recheck_payment(
    payment_id: uuid.UUID,
    request: Request,
    current_admin: AdminUser = Depends(require_admin_permission("payments:recheck")),
    session: AsyncSession = Depends(get_session),
) -> dict:
    result = await AdminPaymentService(session).recheck_payment(
        payment_id=payment_id,
        admin=current_admin,
        request=request,
    )
    return success(result.model_dump())


@router.post("/{payment_id}/repair-grant")
async def repair_payment_grant(
    payment_id: uuid.UUID,
    request: Request,
    current_admin: AdminUser = Depends(require_admin_permission("payments:repair_grant")),
    session: AsyncSession = Depends(get_session),
) -> dict:
    result = await AdminPaymentService(session).repair_grant(
        payment_id=payment_id,
        admin=current_admin,
        request=request,
    )
    return success(result.model_dump())