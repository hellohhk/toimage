import uuid
from datetime import datetime, timedelta, timezone
from math import ceil
from typing import Any

from fastapi import Request, status
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.exceptions import AppException
from app.modules.admin.audit.service import AdminAuditService
from app.modules.admin.models import AdminUser
from app.modules.admin.payments.schemas import (
    AdminCreditTransactionPayload,
    AdminPaymentDetailResponse,
    AdminPaymentListFilter,
    AdminPaymentListItem,
    AdminPaymentListResponse,
    AdminPaymentPayload,
    AdminPaymentRepairGrantResponse,
    AdminPaymentRecheckResponse,
    AdminPaymentSubscriptionPayload,
    AdminPaymentUserPayload,
    Pagination,
)
from app.modules.billing.models import CreditTransaction, CreditWallet, Product, Subscription
from app.modules.payments.models import Payment
from app.modules.users.models import User
from app.repositories.billing import BillingRepository

PAYMENT_NOT_FOUND = "PAYMENT_NOT_FOUND"
PAYMENT_NOT_VERIFIED = "PAYMENT_NOT_VERIFIED"
PAYMENT_PRODUCT_NOT_FOUND = "PAYMENT_PRODUCT_NOT_FOUND"
PAYMENT_REPAIR_NOT_SUPPORTED = "PAYMENT_REPAIR_NOT_SUPPORTED"
PAYMENT_ALREADY_GRANTED_TO_OTHER_PAYMENT = "PAYMENT_ALREADY_GRANTED_TO_OTHER_PAYMENT"


class AdminPaymentService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.billing = BillingRepository(session)

    async def list_payments(self, filters: AdminPaymentListFilter) -> AdminPaymentListResponse:
        base_stmt = select(Payment, User.email.label("user_email")).outerjoin(User, User.id == Payment.user_id)
        base_stmt = self._apply_filters(base_stmt, filters)

        total_stmt = select(func.count()).select_from(Payment).outerjoin(User, User.id == Payment.user_id)
        total_stmt = self._apply_filters(total_stmt, filters)
        total_result = await self.session.execute(total_stmt)
        total = int(total_result.scalar() or 0)

        stmt = (
            base_stmt.order_by(Payment.created_at.desc())
            .offset((filters.page - 1) * filters.page_size)
            .limit(filters.page_size)
        )
        result = await self.session.execute(stmt)
        rows = result.all()

        return AdminPaymentListResponse(
            items=[self._list_item(payment, user_email) for payment, user_email in rows],
            pagination=self._pagination(filters.page, filters.page_size, total),
        )

    async def get_payment_detail(self, payment_id: uuid.UUID) -> AdminPaymentDetailResponse:
        payment = await self._get_payment_or_404(payment_id)
        transactions = await self._list_payment_transactions(payment.id)
        subscriptions = await self._list_payment_subscriptions(payment)
        return AdminPaymentDetailResponse(
            payment=self._payment_payload(payment),
            user=self._user_payload(payment.user),
            credit_transactions=[self._transaction_payload(item) for item in transactions],
            subscriptions=[self._subscription_payload(item) for item in subscriptions],
        )

    async def recheck_payment(
        self,
        *,
        payment_id: uuid.UUID,
        admin: AdminUser,
        request: Request | None = None,
    ) -> AdminPaymentRecheckResponse:
        payment = await self._get_payment_or_404(payment_id)
        await AdminAuditService(self.session).log_action(
            admin_user_id=admin.id,
            action="payment.recheck",
            target_type="payment",
            target_id=payment.id,
            before_data={"payment": self._payment_payload(payment).model_dump()},
            after_data={"status": "mock_pending"},
            metadata={"todo": "store verification integration pending"},
            request=request,
        )
        return AdminPaymentRecheckResponse(
            payment=self._payment_payload(payment),
            status="mock_pending",
            message="recheck 接口结构已就绪，第一版暂未接入商店侧复验",
            rechecked=False,
        )

    async def repair_grant(
        self,
        *,
        payment_id: uuid.UUID,
        admin: AdminUser,
        request: Request | None = None,
    ) -> AdminPaymentRepairGrantResponse:
        payment = await self._get_payment_or_404(payment_id, for_update=True)
        before = self._payment_payload(payment).model_dump()

        if not payment.verified:
            raise AppException(
                PAYMENT_NOT_VERIFIED,
                "Only verified payments can be repaired",
                status.HTTP_400_BAD_REQUEST,
            )

        await self._assert_no_other_grant(payment)

        existing_transaction = await self._get_payment_credit_transaction(payment.id)
        existing_subscription = await self._get_payment_subscription(payment)

        product = await self._get_product(payment.platform, payment.product_id)
        if product is None:
            raise AppException(
                PAYMENT_PRODUCT_NOT_FOUND,
                "Payment product not found or disabled",
                status.HTTP_400_BAD_REQUEST,
            )

        if product.product_type == "credit_pack" and existing_transaction is not None:
            if payment.credits_granted <= 0:
                payment.credits_granted = max(existing_transaction.amount, 0)
                payment.subscription_granted = False
                await self.session.flush()
            return await self._repair_noop(payment, admin, before, request, "credits already granted", existing_transaction, None)

        if product.product_type == "subscription" and existing_subscription is not None:
            if not payment.subscription_granted:
                payment.subscription_granted = True
                payment.credits_granted = 0
                await self.session.flush()
            return await self._repair_noop(payment, admin, before, request, "subscription already granted", None, existing_subscription)

        if product.product_type == "credit_pack":
            if payment.credits_granted > 0 and existing_transaction is None:
                amount = payment.credits_granted
            else:
                amount = product.credits
            transaction = await self._grant_missing_credits(payment, amount, product.name)
            payment.credits_granted = amount
            payment.subscription_granted = False
            await self.session.flush()
            await AdminAuditService(self.session).log_action(
                admin_user_id=admin.id,
                action="payment.repair_grant",
                target_type="payment",
                target_id=payment.id,
                before_data={"payment": before},
                after_data={
                    "payment": self._payment_payload(payment).model_dump(),
                    "credit_transaction_id": str(transaction.id),
                },
                metadata={"grant_type": "credits", "amount": amount},
                request=request,
            )
            return AdminPaymentRepairGrantResponse(
                payment=self._payment_payload(payment),
                repaired=True,
                already_granted=False,
                credit_transaction=self._transaction_payload(transaction),
                subscription=None,
                message="credits granted",
            )

        if product.product_type == "subscription":
            subscription = await self._grant_missing_subscription(payment, product)
            payment.credits_granted = 0
            payment.subscription_granted = True
            await self.session.flush()
            await AdminAuditService(self.session).log_action(
                admin_user_id=admin.id,
                action="payment.repair_grant",
                target_type="payment",
                target_id=payment.id,
                before_data={"payment": before},
                after_data={
                    "payment": self._payment_payload(payment).model_dump(),
                    "subscription_id": str(subscription.id),
                },
                metadata={"grant_type": "subscription"},
                request=request,
            )
            return AdminPaymentRepairGrantResponse(
                payment=self._payment_payload(payment),
                repaired=True,
                already_granted=False,
                credit_transaction=None,
                subscription=self._subscription_payload(subscription),
                message="subscription granted",
            )

        raise AppException(
            PAYMENT_REPAIR_NOT_SUPPORTED,
            f"Unsupported product type: {product.product_type}",
            status.HTTP_400_BAD_REQUEST,
        )

    async def _repair_noop(
        self,
        payment: Payment,
        admin: AdminUser,
        before: dict[str, Any],
        request: Request | None,
        message: str,
        transaction: CreditTransaction | None,
        subscription: Subscription | None,
    ) -> AdminPaymentRepairGrantResponse:
        await AdminAuditService(self.session).log_action(
            admin_user_id=admin.id,
            action="payment.repair_grant",
            target_type="payment",
            target_id=payment.id,
            before_data={"payment": before},
            after_data={"payment": self._payment_payload(payment).model_dump(), "noop": True},
            metadata={"already_granted": True, "message": message},
            request=request,
        )
        return AdminPaymentRepairGrantResponse(
            payment=self._payment_payload(payment),
            repaired=False,
            already_granted=True,
            credit_transaction=self._transaction_payload(transaction) if transaction else None,
            subscription=self._subscription_payload(subscription) if subscription else None,
            message=message,
        )

    async def _assert_no_other_grant(self, payment: Payment) -> None:
        conditions = []
        if payment.transaction_id:
            conditions.append(Payment.transaction_id == payment.transaction_id)
        if payment.purchase_token:
            conditions.append(Payment.purchase_token == payment.purchase_token)
        if not conditions:
            return

        stmt = select(Payment).where(
            Payment.id != payment.id,
            or_(*conditions),
        )
        result = await self.session.execute(stmt)
        duplicates = list(result.scalars().all())
        for duplicate in duplicates:
            if duplicate.credits_granted > 0 or duplicate.subscription_granted:
                raise AppException(
                    PAYMENT_ALREADY_GRANTED_TO_OTHER_PAYMENT,
                    "transaction_id or purchase_token has already been granted by another payment",
                    status.HTTP_409_CONFLICT,
                )
            if await self._get_payment_credit_transaction(duplicate.id) is not None:
                raise AppException(
                    PAYMENT_ALREADY_GRANTED_TO_OTHER_PAYMENT,
                    "transaction_id or purchase_token has already been granted by another payment",
                    status.HTTP_409_CONFLICT,
                )
            if await self._get_payment_subscription(duplicate) is not None:
                raise AppException(
                    PAYMENT_ALREADY_GRANTED_TO_OTHER_PAYMENT,
                    "transaction_id or purchase_token has already been granted by another payment",
                    status.HTTP_409_CONFLICT,
                )

    async def _grant_missing_credits(self, payment: Payment, amount: int, product_name: str) -> CreditTransaction:
        wallet = await self.billing.create_wallet_if_not_exists(payment.user_id)
        wallet.balance += amount
        transaction = CreditTransaction(
            user_id=payment.user_id,
            wallet_id=wallet.id,
            type="recharge",
            amount=amount,
            balance_after=wallet.balance,
            related_payment_id=payment.id,
            description=f"Admin repair grant: {product_name}",
            idempotency_key=f"payment_repair_grant:{payment.id}",
        )
        self.session.add(transaction)
        await self.session.flush()
        await self.session.refresh(transaction)
        return transaction

    async def _grant_missing_subscription(self, payment: Payment, product: Product) -> Subscription:
        now = datetime.now(timezone.utc)
        existing = await self.billing.list_user_subscriptions(payment.user_id)
        for subscription in existing:
            if subscription.status in ("active", "grace_period") and subscription.platform == payment.platform:
                await self.billing.expire_subscription(subscription.id)
        return await self.billing.create_subscription(
            user_id=payment.user_id,
            platform=payment.platform,
            product_id=payment.product_id,
            monthly_quota=product.monthly_quota,
            current_period_start=now,
            current_period_end=now + timedelta(days=30),
            original_transaction_id=payment.transaction_id,
            latest_transaction_id=payment.transaction_id,
        )

    async def _get_payment_or_404(self, payment_id: uuid.UUID, *, for_update: bool = False) -> Payment:
        stmt = (
            select(Payment)
            .where(Payment.id == payment_id)
            .options(selectinload(Payment.user))
        )
        if for_update:
            stmt = stmt.with_for_update()
        result = await self.session.execute(stmt)
        payment = result.scalar_one_or_none()
        if payment is None:
            raise AppException(PAYMENT_NOT_FOUND, "Payment not found", status.HTTP_404_NOT_FOUND)
        return payment

    async def _get_product(self, platform: str, product_id: str) -> Product | None:
        stmt = select(Product).where(Product.platform == platform, Product.product_id == product_id, Product.active.is_(True))
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def _list_payment_transactions(self, payment_id: uuid.UUID) -> list[CreditTransaction]:
        stmt = (
            select(CreditTransaction)
            .where(CreditTransaction.related_payment_id == payment_id)
            .order_by(CreditTransaction.created_at.desc())
        )
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def _get_payment_credit_transaction(self, payment_id: uuid.UUID) -> CreditTransaction | None:
        stmt = (
            select(CreditTransaction)
            .where(CreditTransaction.related_payment_id == payment_id)
            .order_by(CreditTransaction.created_at.desc())
            .limit(1)
        )
        result = await self.session.execute(stmt)
        return result.scalar_one_or_none()

    async def _list_payment_subscriptions(self, payment: Payment) -> list[Subscription]:
        conditions = [
            Subscription.user_id == payment.user_id,
            Subscription.product_id == payment.product_id,
            Subscription.platform == payment.platform,
        ]
        related_ids = [value for value in (payment.transaction_id, payment.order_id) if value]
        if related_ids:
            conditions.append(or_(
                Subscription.original_transaction_id.in_(related_ids),
                Subscription.latest_transaction_id.in_(related_ids),
            ))
        stmt = select(Subscription).where(*conditions).order_by(Subscription.created_at.desc())
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def _get_payment_subscription(self, payment: Payment) -> Subscription | None:
        subscriptions = await self._list_payment_subscriptions(payment)
        return subscriptions[0] if subscriptions else None

    def _apply_filters(self, stmt, filters: AdminPaymentListFilter):
        if filters.platform:
            stmt = stmt.where(Payment.platform == filters.platform)
        if filters.product_id:
            stmt = stmt.where(Payment.product_id == filters.product_id)
        if filters.user_id is not None:
            stmt = stmt.where(Payment.user_id == filters.user_id)
        if filters.verified is not None:
            stmt = stmt.where(Payment.verified.is_(filters.verified))
        if filters.transaction_id:
            stmt = stmt.where(Payment.transaction_id == filters.transaction_id)
        if filters.order_id:
            stmt = stmt.where(Payment.order_id == filters.order_id)
        if filters.created_at_start is not None:
            stmt = stmt.where(Payment.created_at >= filters.created_at_start)
        if filters.created_at_end is not None:
            stmt = stmt.where(Payment.created_at <= filters.created_at_end)
        return stmt

    @staticmethod
    def _pagination(page: int, page_size: int, total: int) -> Pagination:
        return Pagination(page=page, page_size=page_size, total=total, total_pages=ceil(total / page_size) if total else 0)

    @staticmethod
    def _list_item(payment: Payment, user_email: str | None) -> AdminPaymentListItem:
        return AdminPaymentListItem(
            id=str(payment.id),
            user_id=str(payment.user_id),
            user_email=user_email,
            platform=payment.platform,
            product_id=payment.product_id,
            order_id=payment.order_id,
            transaction_id=payment.transaction_id,
            amount_cents=payment.amount_cents,
            currency=payment.currency,
            credits_granted=payment.credits_granted,
            subscription_granted=payment.subscription_granted,
            verified=payment.verified,
            created_at=payment.created_at.isoformat(),
            verified_at=payment.verified_at.isoformat() if payment.verified_at else None,
        )

    @classmethod
    def _payment_payload(cls, payment: Payment) -> AdminPaymentPayload:
        return AdminPaymentPayload(
            id=str(payment.id),
            user_id=str(payment.user_id),
            platform=payment.platform,
            product_id=payment.product_id,
            order_id=payment.order_id,
            transaction_id=payment.transaction_id,
            purchase_token=cls._mask_secret(payment.purchase_token),
            amount_cents=payment.amount_cents,
            currency=payment.currency,
            credits_granted=payment.credits_granted,
            subscription_granted=payment.subscription_granted,
            verified=payment.verified,
            verified_at=payment.verified_at.isoformat() if payment.verified_at else None,
            created_at=payment.created_at.isoformat(),
            raw_receipt_summary=cls._raw_receipt_summary(payment.raw_receipt),
        )

    @staticmethod
    def _user_payload(user: User | None) -> AdminPaymentUserPayload | None:
        if user is None:
            return None
        return AdminPaymentUserPayload(
            id=str(user.id),
            email=user.email,
            nickname=user.nickname,
            avatar_url=user.avatar_url,
        )

    @staticmethod
    def _transaction_payload(transaction: CreditTransaction) -> AdminCreditTransactionPayload:
        return AdminCreditTransactionPayload(
            id=str(transaction.id),
            type=transaction.type,
            amount=transaction.amount,
            balance_after=transaction.balance_after,
            related_job_id=str(transaction.related_job_id) if transaction.related_job_id else None,
            related_payment_id=str(transaction.related_payment_id) if transaction.related_payment_id else None,
            feature_key=transaction.feature_key,
            credit_cost=transaction.credit_cost,
            description=transaction.description,
            created_at=transaction.created_at.isoformat(),
        )

    @staticmethod
    def _subscription_payload(subscription: Subscription) -> AdminPaymentSubscriptionPayload:
        return AdminPaymentSubscriptionPayload(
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
    def _raw_receipt_summary(raw_receipt: dict | None) -> dict[str, Any] | None:
        if raw_receipt is None:
            return None
        return {
            "keys": sorted(str(key) for key in raw_receipt.keys()),
            "has_receipt": bool(raw_receipt),
            "dev_mode": raw_receipt.get("dev_mode") if isinstance(raw_receipt, dict) else None,
            "store": raw_receipt.get("store") if isinstance(raw_receipt, dict) else None,
        }

    @staticmethod
    def _mask_secret(value: str | None) -> str | None:
        if not value:
            return value
        if len(value) <= 8:
            return "***"
        return f"{value[:4]}***{value[-4:]}"
