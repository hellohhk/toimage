"""Billing repository — wallets, transactions, subscriptions, and payments."""

import uuid
from datetime import datetime, timezone

from sqlalchemy import select, and_, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.repositories.base import BaseRepository
from app.modules.billing.models import (
    CreditWallet,
    CreditTransaction,
    Subscription,
    Product,
)
from app.modules.payments.models import Payment


def _compatible_product_platforms(platform: str) -> list[str]:
    if platform == "zpay":
        return ["zpay", "web"]
    return [platform]


class BillingRepository:
    """All billing-related operations; not derived from BaseRepository since it
    manages multiple models in a cohesive unit."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    @property
    def session(self) -> AsyncSession:
        return self._session

    # ── Wallet ─────────────────────────────────────────────────────────────────

    async def get_wallet(self, user_id: uuid.UUID) -> CreditWallet | None:
        """Return the user's wallet, if it exists."""
        stmt = select(CreditWallet).where(CreditWallet.user_id == user_id)
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()

    async def create_wallet_if_not_exists(
        self, user_id: uuid.UUID
    ) -> CreditWallet:
        """Return existing wallet, or create a fresh one with zero balance."""
        existing = await self.get_wallet(user_id)
        if existing is not None:
            return existing
        wallet = CreditWallet(user_id=user_id, balance=0)
        self._session.add(wallet)
        await self._session.flush()
        await self._session.refresh(wallet)
        return wallet

    async def _record_transaction(
        self,
        user_id: uuid.UUID,
        wallet_id: uuid.UUID,
        tx_type: str,
        amount: int,
        balance_after: int,
        related_job_id: uuid.UUID | None = None,
        related_payment_id: uuid.UUID | None = None,
        related_redeem_code_id: uuid.UUID | None = None,
        feature_key: str | None = None,
        credit_cost: int | None = None,
        description: str | None = None,
        idempotency_key: str | None = None,
    ) -> CreditTransaction:
        """Append a ledger entry (called internally by consume/refund)."""
        tx = CreditTransaction(
            user_id=user_id,
            wallet_id=wallet_id,
            type=tx_type,
            amount=amount,
            balance_after=balance_after,
            related_job_id=related_job_id,
            related_payment_id=related_payment_id,
            related_redeem_code_id=related_redeem_code_id,
            feature_key=feature_key,
            credit_cost=credit_cost,
            description=description,
            idempotency_key=idempotency_key,
        )
        self._session.add(tx)
        await self._session.flush()
        return tx

    async def consume_credit(
        self,
        user_id: uuid.UUID,
        amount: int,
        job_id: uuid.UUID | None = None,
        description: str | None = None,
    ) -> CreditWallet | None:
        """Deduct credits from the wallet. Returns None if insufficient balance."""
        wallet = await self.get_wallet(user_id)
        if wallet is None or wallet.balance < amount:
            return None
        wallet.balance -= amount
        await self._record_transaction(
            user_id=user_id,
            wallet_id=wallet.id,
            tx_type="consume",
            amount=-amount,
            balance_after=wallet.balance,
            related_job_id=job_id,
            description=description or f"Consume {amount} credits",
        )
        await self._session.flush()
        await self._session.refresh(wallet)
        return wallet

    async def refund_credit(
        self,
        user_id: uuid.UUID,
        amount: int,
        job_id: uuid.UUID | None = None,
        payment_id: uuid.UUID | None = None,
        description: str | None = None,
        idempotency_key: str | None = None,
    ) -> CreditWallet | None:
        """Add credits back to the wallet (e.g. job failure or admin adjustment)."""
        wallet = await self.get_wallet(user_id)
        if wallet is None:
            return None
        wallet.balance += amount
        await self._record_transaction(
            user_id=user_id,
            wallet_id=wallet.id,
            tx_type="refund",
            amount=amount,
            balance_after=wallet.balance,
            related_job_id=job_id,
            related_payment_id=payment_id,
            description=description or f"Refund {amount} credits",
            idempotency_key=idempotency_key,
        )
        await self._session.flush()
        await self._session.refresh(wallet)
        return wallet

    async def grant_credits(
        self,
        user_id: uuid.UUID,
        amount: int,
        payment_id: uuid.UUID | None = None,
        description: str | None = None,
    ) -> CreditWallet:
        """Add credits to wallet (e.g. purchase or subscription grant)."""
        wallet = await self.create_wallet_if_not_exists(user_id)
        wallet.balance += amount
        await self._record_transaction(
            user_id=user_id,
            wallet_id=wallet.id,
            tx_type="recharge",
            amount=amount,
            balance_after=wallet.balance,
            related_payment_id=payment_id,
            description=description or f"Grant {amount} credits",
        )
        await self._session.flush()
        await self._session.refresh(wallet)
        return wallet

    async def get_transaction_history(
        self,
        user_id: uuid.UUID,
        *,
        tx_type: str | None = None,
        offset: int = 0,
        limit: int = 50,
    ) -> list[CreditTransaction]:
        """Paginated transaction ledger for a user."""
        stmt = select(CreditTransaction).where(
            CreditTransaction.user_id == user_id
        )
        if tx_type is not None:
            stmt = stmt.where(CreditTransaction.type == tx_type)
        stmt = (
            stmt.order_by(CreditTransaction.created_at.desc())
            .offset(offset)
            .limit(limit)
        )
        result = await self._session.execute(stmt)
        return list(result.scalars().all())

    # ── Subscription ───────────────────────────────────────────────────────────

    async def get_active_subscription(
        self, user_id: uuid.UUID
    ) -> Subscription | None:
        """Return the user's currently active subscription, if any."""
        now = datetime.now(timezone.utc)
        await self.expire_due_subscriptions(user_id=user_id, now=now)
        stmt = select(Subscription).where(
            and_(
                Subscription.user_id == user_id,
                Subscription.status.in_(["active", "grace_period"]),
                Subscription.current_period_end > now,
            )
        ).order_by(Subscription.current_period_end.desc()).limit(1)
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()

    async def expire_due_subscriptions(
        self,
        *,
        user_id: uuid.UUID | None = None,
        now: datetime | None = None,
    ) -> int:
        """Mark active/grace-period subscriptions whose period has ended as expired."""
        cutoff = now or datetime.now(timezone.utc)
        stmt = (
            update(Subscription)
            .where(
                Subscription.status.in_(["active", "grace_period"]),
                Subscription.current_period_end <= cutoff,
            )
            .values(status="expired")
        )
        if user_id is not None:
            stmt = stmt.where(Subscription.user_id == user_id)
        result = await self._session.execute(stmt)
        await self._session.flush()
        return int(result.rowcount or 0)

    async def list_user_subscriptions(
        self, user_id: uuid.UUID
    ) -> list[Subscription]:
        """All subscriptions for a user, newest first."""
        stmt = (
            select(Subscription)
            .where(Subscription.user_id == user_id)
            .order_by(Subscription.created_at.desc())
        )
        result = await self._session.execute(stmt)
        return list(result.scalars().all())

    async def create_subscription(
        self,
        user_id: uuid.UUID,
        platform: str,
        product_id: str,
        monthly_quota: int,
        current_period_start: datetime,
        current_period_end: datetime,
        original_transaction_id: str | None = None,
        latest_transaction_id: str | None = None,
    ) -> Subscription:
        """Create a new subscription record."""
        sub = Subscription(
            user_id=user_id,
            platform=platform,
            product_id=product_id,
            status="active",
            monthly_quota=monthly_quota,
            used_quota=0,
            current_period_start=current_period_start,
            current_period_end=current_period_end,
            original_transaction_id=original_transaction_id,
            latest_transaction_id=latest_transaction_id,
        )
        self._session.add(sub)
        await self._session.flush()
        await self._session.refresh(sub)
        return sub

    async def update_subscription_transaction(
        self,
        subscription_id: uuid.UUID,
        latest_transaction_id: str,
    ) -> Subscription | None:
        """Update the latest_transaction_id on an existing subscription."""
        stmt = select(Subscription).where(Subscription.id == subscription_id)
        result = await self._session.execute(stmt)
        sub = result.scalar_one_or_none()
        if sub is None:
            return None
        sub.latest_transaction_id = latest_transaction_id
        await self._session.flush()
        await self._session.refresh(sub)
        return sub

    async def expire_subscription(self, subscription_id: uuid.UUID) -> Subscription | None:
        """Mark a subscription as expired."""
        stmt = select(Subscription).where(Subscription.id == subscription_id)
        result = await self._session.execute(stmt)
        sub = result.scalar_one_or_none()
        if sub is None:
            return None
        sub.status = "expired"
        await self._session.flush()
        await self._session.refresh(sub)
        return sub

    async def consume_subscription_quota(
        self, user_id: uuid.UUID, amount: int
    ) -> tuple[Subscription, bool]:
        """Deduct quota from the active subscription.
        Returns (subscription, success). success=False if no active sub or insufficient quota.
        """
        sub = await self.get_active_subscription(user_id)
        if sub is None:
            return None, False
        if sub.remaining_quota < amount:
            return sub, False
        sub.used_quota += amount
        await self._session.flush()
        await self._session.refresh(sub)
        return sub, True

    # ── Product ────────────────────────────────────────────────────────────────

    async def get_product(
        self, platform: str, product_id: str
    ) -> Product | None:
        """Find an active product by platform and product_id."""
        platforms = _compatible_product_platforms(platform)
        stmt = select(Product).where(
            and_(
                Product.platform.in_(platforms),
                Product.product_id == product_id,
                Product.active == True,
            )
        )
        stmt = stmt.order_by(Product.platform == platform).order_by(Product.created_at.desc())
        result = await self._session.execute(stmt)
        return result.scalars().first()

    async def list_products(
        self, platform: str | None = None
    ) -> list[Product]:
        """List active products, optionally filtered by platform."""
        stmt = select(Product).where(Product.active == True)
        if platform is not None:
            stmt = stmt.where(Product.platform.in_(_compatible_product_platforms(platform)))
        stmt = stmt.order_by(Product.price_cents.asc().nulls_last())
        result = await self._session.execute(stmt)
        return list(result.scalars().all())

    # ── Payment (idempotency) ──────────────────────────────────────────────────

    async def get_payment_by_transaction_id(
        self, transaction_id: str
    ) -> Payment | None:
        """Return existing payment record for idempotency check."""
        stmt = select(Payment).where(
            Payment.transaction_id == transaction_id
        ).options(selectinload(Payment.user))
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_payment_by_purchase_token(
        self, purchase_token: str
    ) -> Payment | None:
        """Return existing payment record by purchase token."""
        stmt = select(Payment).where(
            Payment.purchase_token == purchase_token
        ).options(selectinload(Payment.user))
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_payment_by_id(
        self,
        payment_id: uuid.UUID,
        *,
        user_id: uuid.UUID | None = None,
    ) -> Payment | None:
        """Return payment by internal id, optionally scoped to a user."""
        stmt = select(Payment).where(Payment.id == payment_id)
        if user_id is not None:
            stmt = stmt.where(Payment.user_id == user_id)
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()

    async def get_payment_by_order_id(
        self,
        order_id: str,
        *,
        platform: str | None = None,
        for_update: bool = False,
    ) -> Payment | None:
        """Return payment by provider order id."""
        stmt = select(Payment).where(Payment.order_id == order_id)
        if platform is not None:
            stmt = stmt.where(Payment.platform == platform)
        if for_update:
            stmt = stmt.with_for_update()
        result = await self._session.execute(stmt)
        return result.scalar_one_or_none()

    async def create_payment(
        self,
        user_id: uuid.UUID,
        platform: str,
        product_id: str,
        transaction_id: str | None,
        purchase_token: str | None = None,
        order_id: str | None = None,
        amount_cents: int | None = None,
        currency: str | None = None,
        raw_receipt: dict | None = None,
    ) -> Payment:
        """Create an unverified payment record. Caller must flush/commit."""
        payment = Payment(
            user_id=user_id,
            platform=platform,
            product_id=product_id,
            transaction_id=transaction_id,
            purchase_token=purchase_token,
            order_id=order_id,
            amount_cents=amount_cents,
            currency=currency,
            credits_granted=0,
            subscription_granted=False,
            raw_receipt=raw_receipt,
            verified=False,
        )
        self._session.add(payment)
        await self._session.flush()
        await self._session.refresh(payment)
        return payment

    async def mark_payment_verified(
        self,
        payment_id: uuid.UUID,
        credits_granted: int = 0,
        subscription_granted: bool = False,
    ) -> Payment | None:
        """Mark payment as verified and record what was granted."""
        stmt = select(Payment).where(Payment.id == payment_id)
        result = await self._session.execute(stmt)
        payment = result.scalar_one_or_none()
        if payment is None:
            return None
        payment.verified = True
        payment.verified_at = datetime.now(timezone.utc)
        payment.credits_granted = credits_granted
        payment.subscription_granted = subscription_granted
        await self._session.flush()
        await self._session.refresh(payment)
        return payment
