"""FastAPI router for user-related endpoints."""

import uuid

from fastapi import APIRouter, Depends

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_session
from app.core.responses import success
from app.modules.auth.dependencies import get_current_user_id, require_active_user
from app.modules.jobs.models import Job
from app.modules.payments.models import Payment
from app.modules.users.models import User
from app.modules.users.schemas import UserResponse, EntitlementsResponse, SubscriptionEntitlement
from app.modules.users.service import UserService
from app.repositories.billing import BillingRepository

router = APIRouter(prefix="/v1/me", tags=["users"])


@router.get("")
async def get_me(
    current_user: User = Depends(require_active_user),
    session: AsyncSession = Depends(get_session),
) -> dict:
    """Return the authenticated user's profile and core entitlements."""
    billing = BillingRepository(session)
    wallet = await billing.create_wallet_if_not_exists(current_user.id)
    subscription = await billing.get_active_subscription(current_user.id)
    return success({
        "id": str(current_user.id),
        "email": current_user.email,
        "phone": current_user.phone,
        "nickname": current_user.nickname,
        "avatar_url": current_user.avatar_url,
        "status": current_user.status,
        "email_verified": current_user.email_verified,
        "phone_verified": current_user.phone_verified,
        "last_login_at": current_user.last_login_at.isoformat() if current_user.last_login_at else None,
        "created_at": current_user.created_at.isoformat(),
        "updated_at": current_user.updated_at.isoformat(),
        "credit_balance": wallet.balance,
        "subscription": {
            "active": subscription is not None,
            "product_id": subscription.product_id if subscription else None,
            "monthly_quota": subscription.monthly_quota if subscription else 0,
            "used_quota": subscription.used_quota if subscription else 0,
            "remaining_quota": subscription.remaining_quota if subscription else 0,
            "current_period_end": subscription.current_period_end.isoformat() if subscription else None,
        },
    })


@router.get("/entitlements")
async def get_entitlements(
    user_id: uuid.UUID = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_session),
) -> dict:
    """Return the user's credit balance and subscription status."""
    svc = UserService(session)
    entitlements = await svc.get_entitlements(user_id)
    return success({
        "credit_balance": entitlements.credit_balance,
        "subscription": {
            "active": entitlements.subscription.active,
            "product_id": entitlements.subscription.product_id,
            "monthly_quota": entitlements.subscription.monthly_quota,
            "used_quota": entitlements.subscription.used_quota,
            "remaining_quota": entitlements.subscription.remaining_quota,
            "current_period_end": entitlements.subscription.current_period_end,
        },
    })


async def _count_user_jobs(
    session: AsyncSession,
    user_id: uuid.UUID,
    *,
    status_filter: str | None = None,
) -> int:
    stmt = select(func.count()).select_from(Job).where(Job.user_id == user_id)
    if status_filter is not None:
        stmt = stmt.where(Job.status == status_filter)
    result = await session.execute(stmt)
    return int(result.scalar() or 0)


@router.get("/summary")
async def get_me_summary(
    user_id: uuid.UUID = Depends(get_current_user_id),
    session: AsyncSession = Depends(get_session),
) -> dict:
    """Return account summary for the mobile profile page."""
    svc = UserService(session)
    user_resp = await svc.get_user_response(user_id)
    billing = BillingRepository(session)
    wallet = await billing.create_wallet_if_not_exists(user_id)
    subscription = await billing.get_active_subscription(user_id)
    transactions = await billing.get_transaction_history(user_id, limit=5)

    payment_stmt = (
        select(Payment)
        .where(Payment.user_id == user_id)
        .order_by(Payment.created_at.desc())
        .limit(5)
    )
    payment_result = await session.execute(payment_stmt)
    payments = list(payment_result.scalars().all())

    return success({
        "profile": {
            "id": str(user_resp.id),
            "email": user_resp.email,
            "phone": user_resp.phone,
            "nickname": user_resp.nickname,
            "avatar_url": user_resp.avatar_url,
            "status": user_resp.status,
            "email_verified": user_resp.email_verified,
            "phone_verified": user_resp.phone_verified,
        },
        "credit_balance": wallet.balance,
        "subscription": {
            "active": subscription is not None,
            "product_id": subscription.product_id if subscription else None,
            "monthly_quota": subscription.monthly_quota if subscription else 0,
            "used_quota": subscription.used_quota if subscription else 0,
            "remaining_quota": subscription.remaining_quota if subscription else 0,
            "current_period_end": subscription.current_period_end.isoformat() if subscription else None,
        },
        "stats": {
            "total_jobs": await _count_user_jobs(session, user_id),
            "succeeded_jobs": await _count_user_jobs(session, user_id, status_filter="succeeded"),
            "processing_jobs": await _count_user_jobs(session, user_id, status_filter="processing"),
            "failed_jobs": await _count_user_jobs(session, user_id, status_filter="failed"),
        },
        "recent_transactions": [
            {
                "id": str(tx.id),
                "type": tx.type,
                "amount": tx.amount,
                "balance_after": tx.balance_after,
                "description": tx.description,
                "created_at": tx.created_at.isoformat(),
            }
            for tx in transactions
        ],
        "recent_payments": [
            {
                "id": str(payment.id),
                "platform": payment.platform,
                "product_id": payment.product_id,
                "amount_cents": payment.amount_cents,
                "currency": payment.currency,
                "verified": payment.verified,
                "created_at": payment.created_at.isoformat(),
            }
            for payment in payments
        ],
    })
