import uuid
from math import ceil

from fastapi import status
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.exceptions import AppException
from app.modules.admin.subscriptions.schemas import (
    AdminSubscriptionDetailResponse,
    AdminSubscriptionListFilter,
    AdminSubscriptionListItem,
    AdminSubscriptionListResponse,
    AdminSubscriptionPaymentPayload,
    AdminSubscriptionPayload,
    AdminSubscriptionUserPayload,
    Pagination,
)
from app.modules.billing.models import Subscription
from app.modules.payments.models import Payment
from app.modules.users.models import User
from app.repositories.billing import BillingRepository

SUBSCRIPTION_NOT_FOUND = "SUBSCRIPTION_NOT_FOUND"


class AdminSubscriptionService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def list_subscriptions(self, filters: AdminSubscriptionListFilter) -> AdminSubscriptionListResponse:
        await BillingRepository(self.session).expire_due_subscriptions()
        base_stmt = select(Subscription, User.email.label("user_email")).outerjoin(User, User.id == Subscription.user_id)
        base_stmt = self._apply_filters(base_stmt, filters)

        total_stmt = select(func.count()).select_from(Subscription).outerjoin(User, User.id == Subscription.user_id)
        total_stmt = self._apply_filters(total_stmt, filters)
        total_result = await self.session.execute(total_stmt)
        total = int(total_result.scalar() or 0)

        stmt = (
            base_stmt.order_by(Subscription.created_at.desc())
            .offset((filters.page - 1) * filters.page_size)
            .limit(filters.page_size)
        )
        result = await self.session.execute(stmt)
        rows = result.all()
        return AdminSubscriptionListResponse(
            items=[self._list_item(subscription, user_email) for subscription, user_email in rows],
            pagination=self._pagination(filters.page, filters.page_size, total),
        )

    async def get_subscription_detail(self, subscription_id: uuid.UUID) -> AdminSubscriptionDetailResponse:
        await BillingRepository(self.session).expire_due_subscriptions()
        subscription = await self._get_subscription_or_404(subscription_id)
        payments = await self._list_related_payments(subscription)
        return AdminSubscriptionDetailResponse(
            subscription=self._subscription_payload(subscription),
            user=self._user_payload(subscription.user),
            payments=[self._payment_payload(payment) for payment in payments],
        )

    async def _get_subscription_or_404(self, subscription_id: uuid.UUID) -> Subscription:
        stmt = (
            select(Subscription)
            .where(Subscription.id == subscription_id)
            .options(selectinload(Subscription.user))
        )
        result = await self.session.execute(stmt)
        subscription = result.scalar_one_or_none()
        if subscription is None:
            raise AppException(SUBSCRIPTION_NOT_FOUND, "Subscription not found", status.HTTP_404_NOT_FOUND)
        return subscription

    async def _list_related_payments(self, subscription: Subscription) -> list[Payment]:
        ids = [value for value in (subscription.original_transaction_id, subscription.latest_transaction_id) if value]
        conditions = [
            Payment.user_id == subscription.user_id,
            Payment.platform == subscription.platform,
            Payment.product_id == subscription.product_id,
        ]
        if ids:
            conditions.append(or_(Payment.transaction_id.in_(ids), Payment.order_id.in_(ids)))
        stmt = select(Payment).where(*conditions).order_by(Payment.created_at.desc())
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    def _apply_filters(self, stmt, filters: AdminSubscriptionListFilter):
        if filters.platform:
            stmt = stmt.where(Subscription.platform == filters.platform)
        if filters.product_id:
            stmt = stmt.where(Subscription.product_id == filters.product_id)
        if filters.user_id is not None:
            stmt = stmt.where(Subscription.user_id == filters.user_id)
        if filters.status:
            stmt = stmt.where(Subscription.status == filters.status)
        if filters.created_at_start is not None:
            stmt = stmt.where(Subscription.created_at >= filters.created_at_start)
        if filters.created_at_end is not None:
            stmt = stmt.where(Subscription.created_at <= filters.created_at_end)
        return stmt

    @staticmethod
    def _pagination(page: int, page_size: int, total: int) -> Pagination:
        return Pagination(page=page, page_size=page_size, total=total, total_pages=ceil(total / page_size) if total else 0)

    @classmethod
    def _list_item(cls, subscription: Subscription, user_email: str | None) -> AdminSubscriptionListItem:
        payload = cls._subscription_payload(subscription).model_dump()
        return AdminSubscriptionListItem(**payload, user_email=user_email)

    @staticmethod
    def _subscription_payload(subscription: Subscription) -> AdminSubscriptionPayload:
        return AdminSubscriptionPayload(
            id=str(subscription.id),
            user_id=str(subscription.user_id),
            platform=subscription.platform,
            product_id=subscription.product_id,
            status=subscription.status,
            monthly_quota=subscription.monthly_quota,
            used_quota=subscription.used_quota,
            remaining_quota=subscription.remaining_quota,
            current_period_start=subscription.current_period_start.isoformat(),
            current_period_end=subscription.current_period_end.isoformat(),
            original_transaction_id=subscription.original_transaction_id,
            latest_transaction_id=subscription.latest_transaction_id,
            created_at=subscription.created_at.isoformat(),
            updated_at=subscription.updated_at.isoformat() if subscription.updated_at else None,
        )

    @staticmethod
    def _user_payload(user: User | None) -> AdminSubscriptionUserPayload | None:
        if user is None:
            return None
        return AdminSubscriptionUserPayload(
            id=str(user.id),
            email=user.email,
            nickname=user.nickname,
            avatar_url=user.avatar_url,
        )

    @staticmethod
    def _payment_payload(payment: Payment) -> AdminSubscriptionPaymentPayload:
        return AdminSubscriptionPaymentPayload(
            id=str(payment.id),
            platform=payment.platform,
            product_id=payment.product_id,
            order_id=payment.order_id,
            transaction_id=payment.transaction_id,
            amount_cents=payment.amount_cents,
            currency=payment.currency,
            verified=payment.verified,
            credits_granted=payment.credits_granted,
            subscription_granted=payment.subscription_granted,
            created_at=payment.created_at.isoformat(),
            verified_at=payment.verified_at.isoformat() if payment.verified_at else None,
        )
