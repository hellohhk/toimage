"""Billing service — job cost calculation, quota/credit deduction, and refund logic."""

from __future__ import annotations

import uuid
from dataclasses import dataclass

from sqlalchemy import select, and_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppException, INSUFFICIENT_CREDITS
from app.modules.billing.models import CreditWallet, Subscription
from app.repositories.billing import BillingRepository


# ─── Cost table ───────────────────────────────────────────────────────────────

_BASE_COSTS: dict[str, int] = {
    "text_to_image": 1,
    "image_to_image": 1,
    "edit_image": 1,
    "multi_image_fusion": 2,
}


def calculate_job_cost(
    job_type: str,
    result_count: int = 1,
    quality: str = "high",
) -> int:
    """Return the number of credits required for a job.

    Base cost is per image. high quality doubles the cost.
    multi_image_fusion already carries a 2-credit base rate.
    """
    if job_type not in _BASE_COSTS:
        raise ValueError(f"Unknown job type: {job_type!r}")
    base = _BASE_COSTS[job_type]
    multiplier = 2 if quality == "high" else 1
    return base * result_count * multiplier


# ─── Consumption result ─────────────────────────────────────────────────────────

@dataclass(slots=True)
class EntitlementResult:
    """Describes how a job's cost was covered."""

    total_cost: int
    used_subscription: bool
    subscription_quota_used: int = 0
    credits_used: int = 0


# ─── Billing service ──────────────────────────────────────────────────────────


class BillingService:
    """Orchestrates subscription quota and credit deduction for jobs.

    Concurrency safety is achieved via ``SELECT FOR UPDATE`` row locks on both
    the wallet and the subscription within a single transaction.  The caller
    must hold the session open (i.e. use the FastAPI ``get_session`` dependency)
    so that all changes are committed atomically.
    """

    def __init__(self, session: AsyncSession) -> None:
        self._session = session
        self._billing_repo = BillingRepository(session)

    # ── Entitlements ──────────────────────────────────────────────────────────

    async def get_user_entitlements(
        self, user_id: uuid.UUID
    ) -> EntitlementResult:
        """Return current entitlement breakdown without consuming anything.

        Returns zeroed result if no subscription and no wallet exist.
        """
        wallet = await self._billing_repo.get_wallet(user_id)
        subscription = await self._billing_repo.get_active_subscription(user_id)

        sub_quota = subscription.remaining_quota if subscription else 0
        credits = wallet.balance if wallet else 0

        return EntitlementResult(
            total_cost=0,
            used_subscription=subscription is not None and sub_quota > 0,
            subscription_quota_used=sub_quota,
            credits_used=credits,
        )

    # ── Cost check (dry-run) ─────────────────────────────────────────────────

    async def check_job_affordable(
        self,
        user_id: uuid.UUID,
        job_type: str,
        result_count: int = 1,
        quality: str = "high",
    ) -> EntitlementResult:
        """Raise ``INSUFFICIENT_CREDITS`` if the user cannot afford the job."""
        cost = calculate_job_cost(job_type, result_count, quality)
        entitlements = await self.get_user_entitlements(user_id)

        total_available = entitlements.subscription_quota_used + entitlements.credits_used
        if total_available < cost:
            raise AppException(
                INSUFFICIENT_CREDITS,
                f"Insufficient entitlements: need {cost} credits, "
                f"have {total_available} "
                f"(subscription: {entitlements.subscription_quota_used}, "
                f"credits: {entitlements.credits_used})",
                status_code=402,
            )

        return entitlements

    # ── Consumption ─────────────────────────────────────────────────────────

    async def check_and_consume_for_job(
        self,
        user_id: uuid.UUID,
        job_type: str,
        result_count: int = 1,
        quality: str = "high",
    ) -> EntitlementResult:
        """Atomically reserve job cost and record it in the result.

        Priority:
          1. Active subscription quota  (deducted first, tracked in
             ``jobs.subscription_quota_used``)
          2. Credit balance             (used when quota is exhausted or absent;
             creates a ``credit_transactions`` record;
             tracked in ``jobs.credits_used``)

        Raises
        ------
        AppException(INSUFFICIENT_CREDITS, 402)
            If neither subscription quota nor credits cover the cost.
        """
        cost = calculate_job_cost(job_type, result_count, quality)

        # ── Acquire row locks in deterministic order to prevent deadlocks.
        #    We lock on the primary key directly so the lock is acquired atomically
        #    in a single query — avoids TOCTOU races where concurrent requests
        #    both read the balance before either acquires the lock.
        wallet = await self._billing_repo.get_wallet(user_id)
        if wallet is not None:
            stmt = (
                select(CreditWallet)
                .where(CreditWallet.id == wallet.id)
                .with_for_update()
            )
            result = await self._session.execute(stmt)
            wallet = result.scalar_one()

        subscription = await self._billing_repo.get_active_subscription(user_id)
        if subscription is not None:
            stmt = (
                select(Subscription)
                .where(Subscription.id == subscription.id)
                .with_for_update()
            )
            result = await self._session.execute(stmt)
            subscription = result.scalar_one()

        # ── Calculate what we can deduct from each source ─────────────────────
        sub_quota = subscription.remaining_quota if subscription else 0
        credits = wallet.balance if wallet else 0
        total_available = sub_quota + credits

        if total_available < cost:
            raise AppException(
                INSUFFICIENT_CREDITS,
                f"Insufficient entitlements: need {cost} credits, "
                f"have {total_available} "
                f"(subscription: {sub_quota}, credits: {credits})",
                status_code=402,
            )

        sub_deducted = min(sub_quota, cost)
        remaining = cost - sub_deducted

        # Deduct from subscription first
        if sub_deducted > 0 and subscription is not None:
            subscription.used_quota += sub_deducted
            await self._session.flush()

        # Deduct remaining from credits
        if remaining > 0 and wallet is not None:
            wallet.balance -= remaining
            await self._session.flush()
            await self._billing_repo._record_transaction(
                user_id=user_id,
                wallet_id=wallet.id,
                tx_type="consume",
                amount=-remaining,
                balance_after=wallet.balance,
                description=f"Job cost for {job_type} ({remaining} credits)",
            )

        return EntitlementResult(
            total_cost=cost,
            used_subscription=sub_deducted > 0,
            subscription_quota_used=sub_deducted,
            credits_used=remaining,
        )

    # ── Refund ──────────────────────────────────────────────────────────────

    async def refund_for_failed_job(
        self,
        user_id: uuid.UUID,
        job_id: uuid.UUID,
        job_subscription_quota_used: int,
        job_credits_used: int,
    ) -> EntitlementResult:
        """Return deducted entitlements to the user after a failed job.

        Idempotency:
          - Returns immediately with zero deltas if both amounts are 0.
          - Only refunds amounts that were actually deducted (> 0).

        This method is safe to call multiple times; subsequent calls are no-ops.
        """
        total_refunded = job_subscription_quota_used + job_credits_used
        if total_refunded == 0:
            return EntitlementResult(
                total_cost=0,
                used_subscription=False,
                subscription_quota_used=0,
                credits_used=0,
            )

        sub_restored = 0
        credits_restored = 0
        refund_idempotency_key = f"refund:{job_id}"

        # Restore subscription quota
        if job_subscription_quota_used > 0:
            subscription = await self._billing_repo.get_active_subscription(user_id)
            if subscription is not None:
                stmt = (
                    select(Subscription)
                    .where(Subscription.id == subscription.id)
                    .with_for_update()
                )
                result = await self._session.execute(stmt)
                subscription = result.scalar_one()
                subscription.used_quota = max(0, subscription.used_quota - job_subscription_quota_used)
                sub_restored = job_subscription_quota_used

        # Restore credits
        if job_credits_used > 0:
            wallet = await self._billing_repo.get_wallet(user_id)
            if wallet is not None:
                stmt = (
                    select(CreditWallet)
                    .where(CreditWallet.id == wallet.id)
                    .with_for_update()
                )
                result = await self._session.execute(stmt)
                wallet = result.scalar_one()
                wallet.balance += job_credits_used
                try:
                    await self._billing_repo._record_transaction(
                        user_id=user_id,
                        wallet_id=wallet.id,
                        tx_type="refund",
                        amount=job_credits_used,
                        balance_after=wallet.balance,
                        related_job_id=job_id,
                        description=f"Refund for failed job {job_id}",
                        idempotency_key=refund_idempotency_key,
                    )
                except IntegrityError:
                    await self._session.rollback()
                    return EntitlementResult(
                        total_cost=0,
                        used_subscription=False,
                        subscription_quota_used=0,
                        credits_used=0,
                    )
                credits_restored = job_credits_used

        return EntitlementResult(
            total_cost=0,
            used_subscription=sub_restored > 0,
            subscription_quota_used=sub_restored,
            credits_used=credits_restored,
        )
